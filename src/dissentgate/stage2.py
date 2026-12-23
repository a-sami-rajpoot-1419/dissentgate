"""Stage 2: tune the three models on either dataset, and measure them in detail on BAF.

Train on months 0 to 2, choose settings on month 3, judge on month 4. Month 4 takes part in no
stage 2 choice. Test months are never read. Every fit is one line in experiments/registry.jsonl.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, replace
from functools import partial
from itertools import product
from typing import Any

import numpy as np
import pyarrow as pa
from numpy.typing import NDArray
from sklearn.metrics import average_precision_score

from dissentgate import baf
from dissentgate.datasets import BAF, Dataset
from dissentgate.metrics import actions_with_review, describe_decisions, describe_scores
from dissentgate.models import (
    MODEL_NAMES,
    ModelBundle,
    Preparation,
    TrainingConfig,
    adjust_scores,
    fit_linear,
    fit_models,
    fit_trees,
    net_epochs,
)
from dissentgate.policy import Action, Costs, Policy
from dissentgate.recorder import Registry, RunPlan

Floats = NDArray[np.float64]
Ints = NDArray[np.int64]

TUNE_STAGE, TRAIN_STAGE = "2-tuning", "2-models"
ROUNDS_STAGE, MORE_ROUNDS = "2-tuning-rounds", 1200
TRIES = 12  # the same for every model
SEEDS = range(5)
CAPACITIES = (0.0, 0.01, 0.05, 0.10)
FLAGGED = 0.05
RESAMPLES = 300
DRIFTING = ("velocity_6h", "velocity_24h", "velocity_4w")
AGES = {"under 30": (0, 30), "30 to 49": (30, 50), "50 and over": (50, 200)}
SIMULATED = ["reviewers who are always right"]

BASE = TrainingConfig(trees=500, epochs=15, net_batch=512)
GRIDS: dict[str, dict[str, Sequence[float]]] = {
    "boosted_trees": {
        "leaves": (7, 15, 31, 63),
        "learning_rate": (0.03, 0.06, 0.1),
        "min_leaf": (20, 100, 300),
        "tree_l2": (0.0, 1.0, 10.0),
    },
    "logistic": {"logistic_alpha": tuple(float(a) for a in np.logspace(-2, 4, TRIES))},
    "neural_network": {
        "hidden": (16, 32, 64),
        "net_alpha": (1e-5, 1e-3, 1e-1),
        "net_rate": (3e-4, 1e-3, 3e-3),
    },
}


@dataclass(frozen=True)
class Variant:
    hypothesis: str
    leave_out: tuple[str, ...] = baf.SENSITIVE
    seeds: Sequence[int] = SEEDS


VARIANTS = {
    "main": Variant(
        "Boosted trees have the best PR-AUC on month 4, and each other model still catches some "
        "fraud that the trees miss when each flags 5% of cases."
    ),
    "with_sensitive": Variant(
        "Comparison only. Adding age, income and employment status catches more fraud, and blocks "
        "more honest people aged 50 and over.",
        leave_out=(),
    ),
    "without_velocity": Variant(
        "Dropping the three columns that drift most does not lower PR-AUC on month 3 for any "
        "model. If so, they are dropped; month 4 does not decide.",
        leave_out=(*baf.SENSITIVE, *DRIFTING),
    ),
    "repeat": Variant("Repeating seed 0 of the main version gives the same numbers.", seeds=[0]),
}


def candidates(model: str, source: Dataset = BAF) -> list[dict[str, float]]:
    """The settings to try: a fixed random pick from the grid, or all of it if small."""
    grid = GRIDS[model]
    if model == "boosted_trees":
        grid = {**grid, "leaves": source.leaves}
    every = [dict(zip(grid, values, strict=True)) for values in product(*grid.values())]
    chosen = np.random.default_rng(0).permutation(len(every))[:TRIES]
    return [every[i] for i in sorted(chosen)]


def _plan(
    parts: dict[str, pa.Table],
    config: TrainingConfig,
    *,
    stage: str,
    hypothesis: str,
    model: str,
    change_from: str | None = None,
    extra: dict[str, Any] | None = None,
    source: Dataset = BAF,
) -> RunPlan:
    return RunPlan(
        stage=stage,
        hypothesis=hypothesis,
        dataset=source.name,
        dataset_hash=source.sha256,
        split_id=source.split_id,
        rows=sum(part.num_rows for part in parts.values()),
        is_sample=False,
        simulated=SIMULATED,
        model=model,
        config={**asdict(config), **(extra or {})},
        seed=config.seed,
        threads=config.threads,
        change_from=change_from,
    )


def _best_length(
    model: str, x: dict[str, Floats], y: dict[str, Ints], config: TrainingConfig
) -> tuple[float, dict[str, int]]:
    """PR-AUC on month 3, and the number of trees or passes that reached it."""
    if model == "boosted_trees":
        stages = fit_trees(x["train"], y["train"], config).staged_decision_function(x["tune"])
        scored = {
            n: average_precision_score(y["tune"], s.ravel())
            for n, s in enumerate(stages, 1)
            if n % 25 == 0 or n == config.trees
        }
        name = "trees"
    else:
        preparation = Preparation.fit(x["train"])
        train, tune = preparation.apply(x["train"]), preparation.apply(x["tune"])
        if model == "logistic":
            fitted = fit_linear(train, y["train"], config)
            return float(average_precision_score(y["tune"], fitted.decision_function(tune))), {}
        nets = net_epochs(train, y["train"], config)
        small = tune.astype(np.float32)
        scored = {
            n: average_precision_score(y["tune"], net.predict_proba(small)[:, 1])
            for n, net in enumerate(nets, 1)
        }
        name = "epochs"
    best = max(scored, key=lambda n: scored[n])
    return float(scored[best]), {name: best}


def base_config(source: Dataset) -> TrainingConfig:
    return replace(BASE, trees=source.trees)


def tune(
    registry: Registry,
    parts: dict[str, pa.Table],
    base: TrainingConfig | None = None,
    source: Dataset = BAF,
) -> None:
    """Try the same number of settings for each model. Month 4 is not used."""
    base = base or base_config(source)
    used = {name: parts[name] for name in ("train", "tune")}
    encoder = source.encode(used["train"])
    x = {name: encoder.transform(part) for name, part in used.items()}
    y = {name: source.labels(part) for name, part in used.items()}
    for model in MODEL_NAMES:
        best = -1.0
        for number, settings in enumerate(candidates(model, source), 1):
            config = replace(base, **settings)  # type: ignore[arg-type]
            plan = _plan(
                used,
                config,
                stage=TUNE_STAGE,
                hypothesis=f"Setting {number} of {TRIES} for this model. "
                f"Best {source.unit} 3 PR-AUC wins.",
                model=model,
                source=source,
            )
            with registry.run(plan) as outcome:
                score, length = _best_length(model, x, y, config)
                outcome.metrics = {"tune": {"pr_auc": score}, "chosen": {**settings, **length}}
                outcome.decision = "keep" if score > best else "reject"
                outcome.finding = "Best so far." if score > best else "Not better."
            best = max(best, score)
            print(f"{model} {number}/{TRIES}: {score:.4f} {length}", flush=True)


def _tries(entries: list[dict[str, Any]], model: str) -> list[dict[str, Any]]:
    done = [
        e
        for e in entries
        if e["stage"] == TUNE_STAGE and e["model"] == model and e["status"] == "completed"
    ]
    if len(done) != TRIES:
        raise RuntimeError(f"{model}: expected {TRIES} finished tuning runs, found {len(done)}")
    return done


def tuned_config(
    entries: list[dict[str, Any]], base: TrainingConfig | None = None, source: Dataset = BAF
) -> TrainingConfig:
    """The best recorded settings of each model. Raises if tuning is incomplete."""
    config, entries = base or base_config(source), source.runs(entries)
    for model in MODEL_NAMES:
        longer = [
            e
            for e in entries
            if e["stage"] == ROUNDS_STAGE and e["model"] == model and e["status"] == "completed"
        ]
        best = max(_tries(entries, model) + longer, key=lambda e: e["metrics"]["tune"]["pr_auc"])
        config = replace(config, **best["metrics"]["chosen"])
    return config


def more_rounds(
    registry: Registry,
    parts: dict[str, pa.Table],
    source: Dataset = BAF,
    limit: int | None = None,
    rounds: int = MORE_ROUNDS,
) -> None:
    """Continue the best tree setting that was still improving when it reached the limit."""
    limit = limit or source.trees
    tries = _tries(source.runs(registry.log.verify()), MODEL_NAMES[0])
    stopped = [e for e in tries if e["metrics"]["chosen"]["trees"] == limit]
    if not stopped:
        raise RuntimeError("no tree setting stopped at the limit, so none needs more rounds")
    before = max(stopped, key=lambda e: e["metrics"]["tune"]["pr_auc"])
    settings = {k: v for k, v in before["metrics"]["chosen"].items() if k != "trees"}
    config = replace(base_config(source), **settings, trees=rounds)
    used = {name: parts[name] for name in ("train", "tune")}
    plan = _plan(
        used,
        config,
        stage=ROUNDS_STAGE,
        hypothesis=f"This setting stopped at the limit of {limit} rounds, so more rounds raise "
        f"its {source.unit} 3 PR-AUC. The best tree setting overall is used from here on.",
        model=MODEL_NAMES[0],
        change_from=before["run_id"],
        source=source,
    )
    with registry.run(plan) as outcome:
        encoder = source.encode(used["train"])
        x = {name: encoder.transform(part) for name, part in used.items()}
        y = {name: source.labels(part) for name, part in used.items()}
        score, length = _best_length(MODEL_NAMES[0], x, y, config)
        best = max(e["metrics"]["tune"]["pr_auc"] for e in tries)
        outcome.metrics = {"tune": {"pr_auc": score}, "chosen": {**settings, **length}}
        outcome.decision = "keep" if score > best else "reject"
        outcome.finding = (
            f"Best at {length['trees']} rounds. Best tree setting overall: {score > best}."
        )
    print(f"boosted_trees, up to {rounds} rounds: {score:.4f} {length}", flush=True)


def flagged(scores: Floats, share: float) -> NDArray[np.bool_]:
    """The highest scoring `share` of cases."""
    marks = np.zeros(len(scores), dtype=bool)
    marks[np.argsort(-scores, kind="stable")[: round(share * len(scores))]] = True
    return marks


def fraud_overlap(y: Ints, scores: Floats) -> dict[str, float]:
    """Of all fraud, the share caught by each exact group of models at the same flag rate."""
    marks = np.column_stack([flagged(column, FLAGGED) for column in scores.T])[y == 1]
    result = {}
    for group in product((True, False), repeat=len(MODEL_NAMES)):
        names = [name for name, inside in zip(MODEL_NAMES, group, strict=True) if inside]
        result["+".join(names) or "none"] = float((marks == np.array(group)).all(axis=1).mean())
    return result


def by_group(y: Ints, scores: Floats, groups: dict[str, NDArray[np.bool_]]) -> dict[str, Any]:
    """Automatic decisions without review, per group of people."""
    actions = actions_with_review(scores, 0.0, Costs())
    return {
        name: {
            "rows": int(inside.sum()),
            "fraud": int(y[inside].sum()),
            "honest_blocked": float((actions[inside & (y == 0)] == Action.BLOCK).mean()),
            "fraud_blocked": float((actions[inside & (y == 1)] == Action.BLOCK).mean()),
        }
        for name, inside in groups.items()
    }


def _cost(y: Ints, scores: Floats, capacity: float) -> float:
    actions = actions_with_review(scores, capacity, Costs())
    return describe_decisions(y, actions, Costs())["cost_per_1000"]


def intervals(y: Ints, scores: Floats) -> dict[str, Any]:
    """95% ranges from resampling cases, for each model and for its gap to the trees."""
    measures: dict[str, Callable[[Ints, Floats], float]] = {
        "pr_auc": lambda labels, p: float(average_precision_score(labels, p)),
        "cost_at_5pct_review": partial(_cost, capacity=0.05),
    }
    rng = np.random.default_rng(0)
    drawn: dict[str, list[list[float]]] = {name: [] for name in measures}
    for _ in range(RESAMPLES):
        rows = rng.integers(0, len(y), len(y))
        for name, measure in measures.items():
            drawn[name].append([measure(y[rows], column) for column in scores[rows].T])
    result = {}
    for name, values in drawn.items():
        table = np.array(values)
        for column, model in enumerate(MODEL_NAMES):
            low, high = np.quantile(table[:, column], [0.025, 0.975])
            gap = np.quantile(table[:, column] - table[:, 0], [0.025, 0.975])
            result[f"{model}/{name}"] = {
                "range": [float(low), float(high)],
                "minus_trees": [float(gap[0]), float(gap[1])],
            }
    return result


def measure(
    parts: dict[str, pa.Table], leave_out: Sequence[str], config: TrainingConfig, ranges: bool
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Fit once and measure every development period."""
    encoder = baf.Encoder.fit(parts["train"], leave_out)
    x = {name: encoder.transform(part) for name, part in parts.items()}
    y = {name: baf.labels(part) for name, part in parts.items()}
    draft = ModelBundle(fit_models(x["train"], y["train"], config), Policy(1.0, 0.0))
    # Scores are adjusted on month 3, so how honest they are is judged on month 4.
    bundle = adjust_scores(draft, x["tune"], y["tune"])
    scores = {name: bundle.scores(values) for name, values in x.items()}

    metrics: dict[str, Any] = {"features": encoder.names}
    for period, p in scores.items():
        metrics[period] = {
            model: {
                **describe_scores(y[period], p[:, i]),
                "cost_per_1000": {str(c): _cost(y[period], p[:, i], c) for c in CAPACITIES},
            }
            for i, model in enumerate(MODEL_NAMES)
        }
        metrics[period]["approve_everything_cost"] = float(100_000 * y[period].mean())
    months = np.concatenate([part[baf.TIME].to_numpy() for part in parts.values()])
    all_y, all_p = np.concatenate(list(y.values())), np.concatenate(list(scores.values()))
    per_period = [
        {
            "month": int(m),
            **{
                model: float(average_precision_score(all_y[months == m], all_p[months == m, i]))
                for i, model in enumerate(MODEL_NAMES)
            },
        }
        for m in np.unique(months)
    ]

    last, y4, p4 = parts["calibrate"], y["calibrate"], scores["calibrate"]
    age = last["customer_age"].to_numpy()
    no_address = np.isnan(baf.numbers(last, "prev_address_months_count"))
    groups = {name: (age >= low) & (age < high) for name, (low, high) in AGES.items()}
    groups |= {"no previous address": no_address, "previous address known": ~no_address}
    metrics["month_4_detail"] = {
        "fraud_overlap": fraud_overlap(y4, p4),
        "score_correlation": np.corrcoef(p4.T).tolist(),
        "groups": {m: by_group(y4, p4[:, i], groups) for i, m in enumerate(MODEL_NAMES)},
    }
    if ranges:
        metrics["month_4_detail"]["intervals"] = intervals(y4, p4)
    return metrics, per_period


def train(registry: Registry, parts: dict[str, pa.Table], variant: str) -> None:
    """Run one version of the models once per seed."""
    entries = registry.log.verify()
    tuned, version = tuned_config(entries), VARIANTS[variant]
    main = {
        e["seed"]: e["run_id"]
        for e in entries
        if e["stage"] == TRAIN_STAGE
        and e["config"]["variant"] == "main"
        and e["status"] == "completed"
    }
    for seed in version.seeds:
        config = replace(tuned, seed=seed)
        plan = _plan(
            parts,
            config,
            stage=TRAIN_STAGE,
            hypothesis=version.hypothesis,
            model="+".join(MODEL_NAMES),
            change_from=None if variant == "main" else main[seed],
            extra={"variant": variant, "leave_out": list(version.leave_out)},
        )
        with registry.run(plan) as outcome:
            ranges = variant == "main" and seed == 0
            outcome.metrics, outcome.per_period = measure(parts, version.leave_out, config, ranges)
            outcome.finding = "Measured. Compared across versions in docs/results/stage-2.md."
        shown = {m: round(outcome.metrics["calibrate"][m]["pr_auc"], 4) for m in MODEL_NAMES}
        print(f"{variant} seed {seed}: month 4 PR-AUC {shown}", flush=True)
