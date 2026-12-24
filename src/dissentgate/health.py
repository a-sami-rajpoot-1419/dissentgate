"""Health check: are the models overfitted, does their error drift, and would more data help?

Models are trained on periods 0 to 2 and judged on period 3, as in tuning. Period 4 and the test
periods are never used. Nothing here chooses a setting. The rules that turn numbers into verdicts
were written before the first run.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
from numpy.typing import NDArray
from sklearn.metrics import average_precision_score, roc_auc_score
from threadpoolctl import threadpool_limits

from dissentgate import cards, last_round, rolling, stage3
from dissentgate.baf import DataError
from dissentgate.cards_report import card_ids
from dissentgate.datasets import CARDS, Dataset
from dissentgate.models import (
    MODEL_NAMES,
    Preparation,
    TrainingConfig,
    fit_linear,
    fit_trees,
    net_epochs,
)
from dissentgate.recorder import Registry, RunPlan
from dissentgate.stage2 import flagged

Floats = NDArray[np.float64]
Ints = NDArray[np.int64]
Entry = dict[str, Any]

FIT_STAGE, ROUNDS_STAGE = "health-fits", "health-rounds"
SAVED_STAGE, LIMIT_STAGE = "health-saved-scores", "health-input-limit"
TARGET = 3  # the period every fit is judged on
FLAGGED = 0.05
WINDOW = 7  # days, for both moving averages

# Rules, written before any run.
ROWS_HELP = 0.03  # going from half to all rows must raise PR-AUC by this share, in every seed
LIMIT = 10.0  # chosen before the runs; a rescaled input is normally between -3 and 3
LIMIT_FIXES = 0.45  # the network must reach this PR-AUC on period 3 in every seed
LIMIT_COSTS = 0.005  # and may not lose more than this on period 2
CHANCE = 1.5  # with shuffled answers, PR-AUC must stay below this many times the fraud rate

ROUND_STEPS = (0.125, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0)  # shares of the chosen number of trees


@dataclass(frozen=True)
class Variant:
    periods: tuple[int, ...]
    seeds: Sequence[int]
    hypothesis: str
    share: float = 1.0
    shuffled: bool = False


ALL = (0, 1, 2)
MORE = (
    "If rows are what the models lack, going from half to all rows raises period 3 PR-AUC by at "
    "least 3% in every seed."
)
AGE = "If fraud changes quickly, the latest period alone beats the oldest period alone."
VARIANTS = {
    "all rows": Variant(
        ALL, range(5), "The models score much better on rows they trained on than on period 3."
    ),
    "half of the rows": Variant(ALL, range(3), MORE, share=0.5),
    "a quarter": Variant(ALL, range(3), MORE, share=0.25),
    "an eighth": Variant(ALL, range(3), MORE, share=0.125),
    "oldest period only": Variant((0,), range(3), AGE),
    "latest period only": Variant((2,), range(3), AGE),
    "two latest periods": Variant((1, 2), range(3), AGE),
    "shuffled answers": Variant(
        ALL, range(1), "With meaningless answers no model beats chance on period 3.", shuffled=True
    ),
}


def quality(y: Ints, scores: Floats) -> dict[str, float]:
    return {
        "pr_auc": float(average_precision_score(y, scores)),
        "roc_auc": float(roc_auc_score(y, scores)),
    }


def _plan(
    source: Dataset, config: TrainingConfig, stage: str, hypothesis: str, rows: int, **extra: Any
) -> RunPlan:
    return RunPlan(
        stage=stage,
        hypothesis=hypothesis,
        dataset=source.name,
        dataset_hash=source.sha256,
        split_id=source.rolling_id,
        rows=rows,
        is_sample=False,
        simulated=[f"answers known at the start of the next {source.unit}"],
        model="+".join(MODEL_NAMES),
        config={**asdict(config), **extra},
        seed=config.seed,
        threads=config.threads,
    )


def fits(
    registry: Registry,
    parts: dict[str, pa.Table],
    tuned: TrainingConfig,
    folder: Path,
    source: Dataset = CARDS,
) -> None:
    """Fit the three models on different training rows and judge them all on period 3."""
    entries = registry.log.verify()
    hashes = {
        e["seed"]: e["metrics"]["file_sha256"]
        for e in source.runs(entries)
        if e["stage"] == rolling.STAGE and e["config"]["month"] == TARGET
    }
    tables = rolling.by_month(parts, source)
    later, answers = tables[TARGET], source.labels(tables[TARGET])
    for name, variant in VARIANTS.items():
        for seed in variant.seeds:
            config = replace(tuned, seed=seed)
            train = pa.concat_tables([tables[p] for p in variant.periods])
            rng = np.random.default_rng(seed)
            if variant.share < 1:
                chosen = rng.permutation(len(train))[: round(variant.share * len(train))]
                train = train.take(pa.array(np.sort(chosen)))
            y = source.labels(train)
            if variant.shuffled:
                y = rng.permutation(y)
            plan = _plan(
                source,
                config,
                FIT_STAGE,
                variant.hypothesis,
                len(train) + len(later),
                variant=name,
                periods=list(variant.periods),
                share=variant.share,
            )
            with registry.run(plan) as outcome:
                encoder = source.encode(train)
                x = encoder.transform(train)
                both = np.concatenate([x, encoder.transform(later)])
                scores = rolling.base_scores(x, y, both, config)
                now = scores[len(y) :]
                if name == "all rows":
                    saved = rolling.load_scores(folder, seed, TARGET, hashes[seed])["scores"]
                    gap = float(np.abs(saved - now).max())
                    if gap > 1e-6:
                        raise DataError(f"earlier scores were not repeated: off by {gap:.2g}")
                outcome.metrics = {
                    "rows": len(y),
                    "fraud": int(y.sum()),
                    "fraud_rate_judged": float(answers.mean()),
                    "trained_on": {
                        m: quality(y, scores[: len(y), i]) for i, m in enumerate(MODEL_NAMES)
                    },
                    "judged_on": {
                        m: quality(answers, now[:, i]) for i, m in enumerate(MODEL_NAMES)
                    },
                }
                outcome.finding = "Measured. Compared in docs/results/health-check.md."
            shown = {m: round(v["pr_auc"], 4) for m, v in outcome.metrics["judged_on"].items()}
            print(f"{source.name} {name} seed {seed}: {shown}", flush=True)


def rounds(
    registry: Registry, parts: dict[str, pa.Table], tuned: TrainingConfig, source: Dataset = CARDS
) -> None:
    """How the trees do on seen and later rows as more trees are added, up to twice the choice."""
    tables = rolling.by_month(parts, source)
    train = pa.concat_tables([tables[p] for p in ALL])
    encoder = source.encode(train)
    x, y = encoder.transform(train), source.labels(train)
    later, answers = encoder.transform(tables[TARGET]), source.labels(tables[TARGET])
    steps = {max(1, round(share * tuned.trees)): share for share in ROUND_STEPS}
    for seed in range(3):
        config = replace(tuned, seed=seed, trees=max(steps))
        plan = _plan(
            source,
            config,
            ROUNDS_STAGE,
            "The overfitting is harmful if half as many trees do at least as well on period 3.",
            len(x) + len(later),
            chosen_trees=tuned.trees,
        )
        with registry.run(plan) as outcome:
            model = fit_trees(x, y, config)
            result: dict[str, Any] = {}
            with threadpool_limits(config.threads):
                pairs = zip(
                    model.staged_decision_function(x),
                    model.staged_decision_function(later),
                    strict=True,
                )
                for number, (seen, new) in enumerate(pairs, 1):
                    if number in steps:
                        result[str(steps[number])] = {
                            "trees": number,
                            "trained_on": quality(y, seen.ravel()),
                            "judged_on": quality(answers, new.ravel()),
                        }
            outcome.metrics = {"steps": result}
            outcome.finding = "Measured. Compared in docs/results/health-check.md."
        shown = {k: round(v["judged_on"]["pr_auc"], 4) for k, v in result.items()}
        print(f"{source.name} rounds seed {seed}: {shown}", flush=True)


def input_limit(
    registry: Registry,
    parts: dict[str, pa.Table],
    tuned: TrainingConfig,
    folder: Path,
    source: Dataset = CARDS,
) -> None:
    """The two models that need rescaled inputs, with and without a limit on extreme inputs."""
    entries = registry.log.verify()
    hashes = {
        (e["seed"], e["config"]["month"]): e["metrics"]["file_sha256"]
        for e in source.runs(entries)
        if e["stage"] == rolling.STAGE
    }
    tables = rolling.by_month(parts, source)
    for target in (2, TARGET):
        train = pa.concat_tables([tables[p] for p in range(target)])
        encoder = source.encode(train)
        x, y = encoder.transform(train), source.labels(train)
        preparation = Preparation.fit(x, LIMIT)
        prepared = preparation.apply(x)
        later = encoder.transform(tables[target])
        answers = source.labels(tables[target])
        free = replace(preparation, limit=0.0).apply(later)
        extreme = float((np.abs(free) > LIMIT).any(axis=1).mean())
        largest = int(np.abs(free).max(axis=0).argmax())
        now = preparation.apply(later)
        for seed in stage3.SEEDS:
            config = replace(tuned, seed=seed, input_limit=LIMIT)
            plan = _plan(
                source,
                config,
                LIMIT_STAGE,
                "The network fails on period 3 because rare yes/no columns become huge inputs. A "
                f"limit of {LIMIT:.0f} lifts it to at least {LIMIT_FIXES} there in every seed, "
                f"and costs at most {LIMIT_COSTS} on period 2.",
                len(x) + len(later),
                month=target,
            )
            with registry.run(plan) as outcome:
                saved = rolling.load_scores(folder, seed, target, hashes[seed, target])["scores"]
                *_, net = net_epochs(prepared, y, config)
                linear = fit_linear(prepared, y, config)
                scores = {
                    "logistic": linear.decision_function(now),
                    "neural_network": net.predict_proba(now.astype(np.float32))[:, 1],
                }
                outcome.metrics = {
                    "with_limit": {m: quality(answers, p) for m, p in scores.items()},
                    "without": {
                        m: quality(answers, saved[:, MODEL_NAMES.index(m)]) for m in scores
                    },
                    "largest_input": float(np.abs(free).max()),
                    "largest_input_column": encoder.names[largest],
                    "share_of_payments_over_limit": extreme,
                }
                outcome.finding = "Measured. Compared in docs/results/health-check.md."
            shown = {
                k: {m: round(v["pr_auc"], 4) for m, v in outcome.metrics[k].items()}
                for k in ("without", "with_limit")
            }
            print(f"{source.name} limit, {source.unit} {target} seed {seed}: {shown}", flush=True)


def missed(y: Ints, scores: Floats, inside: NDArray[np.bool_] | None = None) -> float:
    """Share of fraud missed when the riskiest 5% of all these rows are flagged."""
    caught = flagged(scores, FLAGGED)
    group = (y == 1) if inside is None else (y == 1) & inside
    return float(1 - caught[group].mean())


def familiarity(ids: Ints, y: Ints, period: Ints, target: int) -> dict[str, NDArray[np.bool_]]:
    """Rows of `target` by what the training periods held about the same guessed card."""
    now, before = ids[period == target], period < target
    known = np.isin(now, ids[before])
    bad = np.isin(now, ids[before & (y == 1)])
    return {
        "card had fraud before": bad,
        "card seen, no fraud before": known & ~bad,
        "card never seen": ~known,
    }


def saved_scores(
    registry: Registry, parts: dict[str, pa.Table], folder: Path, tuned: TrainingConfig
) -> None:
    """Read the saved card forecasts again: error per day, and error per kind of payment."""
    entries = registry.log.verify()
    months = stage3.load_months(entries, parts, folder, last=TARGET, source=CARDS)
    unseen = last_round.load_unseen(entries, parts, folder)
    tables = rolling.by_month(parts, CARDS)
    whole = pa.concat_tables([tables[p] for p in range(TARGET + 1)])
    period, y, ids = whole[cards.TIME].to_numpy(), CARDS.labels(whole), card_ids(whole)
    plan = _plan(
        CARDS,
        tuned,
        SAVED_STAGE,
        "If the models learned particular cards, they miss more fraud on cards they never saw. If "
        "they age quickly, they miss more in the last week of a period than in the first.",
        len(whole),
        seeds=list(stage3.SEEDS),
    )
    with registry.run(plan) as outcome:
        daily, groups = [], []
        for p in range(1, TARGET + 1):
            table, answers = tables[p], CARDS.labels(tables[p])
            days = (table[cards.SECONDS].to_numpy() - cards.DAY) // cards.DAY
            for day in np.unique(days):
                rows = days == day
                if not answers[rows].any():
                    continue
                daily.append(
                    {
                        "period": p,
                        "day": int(day),
                        "fraud": int(answers[rows].sum()),
                        "missed": {
                            m: float(
                                np.mean(
                                    [
                                        missed(answers[rows], months[s][p - 1].scores[rows, i])
                                        for s in stage3.SEEDS
                                    ]
                                )
                            )
                            for i, m in enumerate(MODEL_NAMES)
                        },
                    }
                )
        product, amount = (
            tables[TARGET]["ProductCD"],
            cards.numbers(tables[TARGET], "TransactionAmt"),
        )
        answers = CARDS.labels(tables[TARGET])
        names = np.asarray(product.fill_null("?").to_pylist())
        kinds = {
            **familiarity(ids, y, period, TARGET),
            **{f"product {v}": names == v for v in np.unique(names)},
            "amount under 50": amount < 50,
            "amount 50 to 200": (amount >= 50) & (amount < 200),
            "amount 200 and over": amount >= 200,
        }
        for name, inside in kinds.items():
            fraud = int(answers[inside].sum())
            row: dict[str, Any] = {"group": name, "payments": int(inside.sum()), "fraud": fraud}
            if fraud:
                row["missed"] = {
                    m: [
                        missed(answers, months[s][TARGET - 1].scores[:, i], inside)
                        for s in stage3.SEEDS
                    ]
                    for i, m in enumerate(MODEL_NAMES)
                }
            groups.append(row)
        same_time: dict[str, list[dict[str, float]]] = {m: [] for m in MODEL_NAMES}
        for s in stage3.SEEDS:
            past = unseen[s, TARGET][0]
            scores = np.concatenate([m.scores for m in past])
            labels = np.concatenate([m.labels for m in past])
            for i, m in enumerate(MODEL_NAMES):
                same_time[m].append(quality(labels, scores[:, i]))
        outcome.metrics = {"daily": daily, "groups": groups, "same_time_unseen": same_time}
        outcome.finding = "Measured. Compared in docs/results/health-check.md."
    print(f"{len(daily)} days and {len(groups)} groups measured", flush=True)


def moving_average(values: Sequence[float], window: int = WINDOW) -> list[float]:
    """Plain average of the latest `window` values, or of fewer at the start."""
    return [float(np.mean(values[max(0, i + 1 - window) : i + 1])) for i in range(len(values))]


def exponential_average(values: Sequence[float], window: int = WINDOW) -> list[float]:
    """Average that gives newer values more weight, so it reacts sooner."""
    weight, result = 2 / (window + 1), [float(values[0])]
    for value in values[1:]:
        result.append(float(weight * value + (1 - weight) * result[-1]))
    return result


def rows_help(all_rows: Sequence[float], half: Sequence[float]) -> bool:
    """The rule for "more rows would help": a gain of at least 3% on average, in every seed."""
    pairs = list(zip(all_rows, half, strict=False))
    return all(a > b for a, b in pairs) and bool(
        np.mean([a for a, _ in pairs]) >= (1 + ROWS_HELP) * np.mean([b for _, b in pairs])
    )


def overfitting_harms(full: Sequence[float], half: Sequence[float]) -> bool:
    """The rule for harmful overfitting: half as many trees do at least as well later."""
    return bool(np.mean(half) >= np.mean(full))
