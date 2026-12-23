"""Stage 3: compare ways of combining the models, choose on months 2 and 3, confirm on month 4.

On the card data a "month" is a period of 26 days.
"""

from __future__ import annotations

from dataclasses import asdict, replace
from itertools import product
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
from numpy.typing import NDArray
from threadpoolctl import threadpool_limits

from dissentgate import baf, rolling
from dissentgate.consensus import (
    Method,
    Month,
    automatic_errors,
    case_costs,
    chance_of_fraud,
    decide,
    rescale_with_answers,
    review_needed,
)
from dissentgate.datasets import BAF, Dataset
from dissentgate.metrics import mistakes_fixed_and_added
from dissentgate.models import MODEL_NAMES
from dissentgate.policy import Action
from dissentgate.recorder import RecordError, Registry, RunPlan
from dissentgate.stage2 import AGES, RESAMPLES

Floats = NDArray[np.float64]
Ints = NDArray[np.int64]
Entry = dict[str, Any]

SEARCH_STAGE, CONFIRM_STAGE, CEILING_STAGE = "3-search", "3-confirm", "3-ceiling"
SCALING_STAGE = "3-scaling"
CHOICE_MONTHS, CONFIRM_MONTH = (2, 3), 4
SEEDS = range(5)
CAPACITY = 0.05
CAPACITIES = (0.01, 0.05, 0.10)
TARGETS = (0.005, 0.0075, 0.01)
SHARES = tuple(round(0.01 * i, 2) for i in range(1, 51))
BASELINES = ("single", "average", "stacking", "daunt")
FAMILIES = (*BASELINES, "ours")
THREADS = 6


def candidates(family: str, stacking: Method | None = None) -> list[Method]:
    """Twelve tries per method, except DAUNT, which has two published rules and no settings."""
    if family == "single":
        return [
            Method("single", model=m, memory=k, disagreement=d)
            for m, k, d in product(MODEL_NAMES, (1.0, 0.5), (0.0, 0.25))
        ]
    if family in ("average", "stacking"):
        return [
            Method(family, memory=k, strictness=s, disagreement=d)  # type: ignore[arg-type]
            for k, s, d in product((1.0, 0.5, 0.25), (1.0, 100.0), (0.0, 0.25))
        ]
    if family == "daunt":
        return [Method("daunt", disagreement=1.0), Method("daunt")]
    if stacking is None:
        raise ValueError("our method starts from the best stacking settings")
    return [
        replace(stacking, kind="ours", situations=n, spread=s, disagreement=d)
        for n, s, d in product((0, 4, 8), (False, True), (0.0, 0.25))
    ]


def load_months(
    entries: list[Entry],
    parts: dict[str, pa.Table],
    folder: Path,
    last: int,
    source: Dataset = BAF,
) -> dict[int, list[Month]]:
    """Saved forecasts per seed, up to month `last`, checked against the record."""
    tables = rolling.by_month(parts, source)
    # Learned from month 0 only, which no method is judged on.
    encoder = source.encode(tables[0])
    hashes = {
        (e["seed"], e["config"]["month"]): e["metrics"]["file_sha256"]
        for e in source.runs(entries)
        if e["stage"] == rolling.STAGE and e["status"] == "completed"
    }
    result: dict[int, list[Month]] = {}
    context = {m: encoder.transform(tables[m]) for m in rolling.MONTHS if m <= last}
    for seed in SEEDS:
        result[seed] = []
        for month, columns in context.items():
            saved = rolling.load_scores(folder, seed, month, hashes[seed, month])
            if not np.array_equal(saved["labels"], source.labels(tables[month])):
                raise baf.DataError(f"month {month}: scores and data are not in the same order")
            result[seed].append(
                Month(
                    saved["scores"], saved["labels"].astype(np.int64), columns, saved.get("daunt")
                )
            )
    return result


def _plan(
    entries: list[Entry], stage: str, hypothesis: str, config: dict[str, Any], source: Dataset
) -> RunPlan:
    entries = source.runs(entries)
    base = [e["run_id"] for e in entries if e["stage"] == rolling.STAGE]
    return RunPlan(
        stage=stage,
        hypothesis=hypothesis,
        dataset=source.name,
        dataset_hash=source.sha256,
        split_id=source.rolling_id,
        rows=sum(
            e["rows"] for e in entries if e["stage"] == rolling.STAGE and e["seed"] == SEEDS[0]
        ),
        is_sample=False,
        simulated=[
            f"answers known at the start of the next {source.unit}",
            "reviewers who are always right",
        ],
        model="consensus",
        config={**config, "seeds": list(SEEDS), "base_runs": base},
        seed=SEEDS[0],
        threads=THREADS,
    )


def _cost(method: Method, months: list[Month], month: int, capacity: float) -> float:
    past, now = months[: month - 1], months[month - 1]
    return float(1000 * case_costs(now.labels, decide(method, past, now, capacity)).mean())


def search(
    registry: Registry, parts: dict[str, pa.Table], folder: Path, source: Dataset = BAF
) -> None:
    """Try every candidate on months 2 and 3. Month 4 is not even loaded."""
    entries = registry.log.verify()
    data = load_months(entries, parts, folder, last=max(CHOICE_MONTHS), source=source)
    chosen: dict[str, Method] = {}
    for family in FAMILIES:
        tries = candidates(family, chosen.get("stacking"))
        best = np.inf
        for number, method in enumerate(tries, 1):
            plan = _plan(
                entries,
                SEARCH_STAGE,
                f"{family}, setting {number} of {len(tries)}. Lowest average cost on "
                f"{source.unit}s 2 and 3 with 5% reviewed wins.",
                {"family": family, "method": asdict(method), "capacity": CAPACITY},
                source,
            )
            with registry.run(plan) as outcome, threadpool_limits(THREADS):
                costs = {
                    str(m): [_cost(method, data[seed], m, CAPACITY) for seed in SEEDS]
                    for m in CHOICE_MONTHS
                }
                average = float(np.mean(list(costs.values())))
                outcome.metrics = {"cost_per_1000": costs, "average": average}
                outcome.decision = "keep" if average < best else "reject"
                outcome.finding = "Best so far." if average < best else "Not better."
            if average < best:
                best, chosen[family] = average, method
            shown = {m: round(float(np.mean(c)), 1) for m, c in costs.items()}
            print(f"{family} {number}/{len(tries)}: {average:.1f} {shown}", flush=True)


def ceiling(
    registry: Registry, parts: dict[str, pa.Table], folder: Path, source: Dataset = BAF
) -> None:
    """How much could any weighting of the scores save? Measured by letting it see the answers.

    These numbers are not results: each method learns from the very month it is judged on. They
    are an optimistic limit that shows whether the weighting or the models hold us back.
    """
    entries = registry.log.verify()
    data = load_months(entries, parts, folder, last=max(CHOICE_MONTHS), source=source)
    trees = Method("single", model=MODEL_NAMES[0])
    cheating = {
        "trees alone": trees,
        "stacking": Method("stacking"),
        "ours, 8 situations": Method("ours", situations=8, spread=True, hold_back=1.0),
        "ours, 32 situations": Method("ours", situations=32, spread=True, hold_back=1.0),
    }
    plan = _plan(
        entries,
        CEILING_STAGE,
        "The three models make too similar mistakes: even weights fitted on the answers save less "
        "than 5% against the trees alone.",
        {"methods": {k: asdict(m) for k, m in cheating.items()}, "sees_the_answers": True},
        source,
    )
    with registry.run(plan) as outcome, threadpool_limits(THREADS):
        saved: dict[str, list[float]] = {name: [] for name in cheating}
        alike: list[list[float]] = []
        for months in data.values():
            for month in CHOICE_MONTHS:
                now = months[month - 1]
                honest = _cost(trees, months, month, CAPACITY)
                for name, method in cheating.items():
                    actions = decide(method, [now], now, CAPACITY)
                    cost = 1000 * case_costs(now.labels, actions).mean()
                    saved[name].append(float(100 * (1 - cost / honest)))
                ranks = np.argsort(np.argsort(now.scores[now.labels == 1], axis=0), axis=0)
                alike.append(np.corrcoef(ranks.T)[np.triu_indices(len(MODEL_NAMES), 1)].tolist())
        outcome.metrics = {
            "saving_percent": {k: float(np.mean(v)) for k, v in saved.items()},
            "rank_correlation_on_fraud": np.mean(alike, axis=0).tolist(),
        }
        most = max(outcome.metrics["saving_percent"].values())
        outcome.finding = f"Even seeing the answers, the most saved is {most:.1f}%."
        outcome.decision = "investigate"
        print(outcome.metrics, outcome.finding, flush=True)


def scaling(
    registry: Registry, parts: dict[str, pa.Table], folder: Path, source: Dataset = BAF
) -> None:
    """Is a saving real, or is the baseline only badly scaled?

    Corrections are learned from forecasts of a model trained on less data, so they can fit the
    next model badly. Here the trees are also judged on their own scores, without any correction.
    The second number per method uses the answers to rescale it and is not a result: it compares
    how well methods order cases, with scaling out of the way.
    """
    entries = registry.log.verify()
    chosen = winners(entries, source)
    alone = [
        e
        for e in source.runs(entries)
        if e["stage"] == SEARCH_STAGE and e["config"]["method"]["model"] == MODEL_NAMES[0]
    ]
    trees = min(alone, key=lambda e: e["metrics"]["average"])["config"]["method"]
    methods = {
        "trees, corrected": Method(**trees),
        "trees, as they are": Method("raw", model=MODEL_NAMES[0]),
        **{family: chosen[family] for family in FAMILIES if family != "single"},
    }
    data = load_months(entries, parts, folder, last=max(CHOICE_MONTHS), source=source)
    plan = _plan(
        entries,
        SCALING_STAGE,
        "Stacking and our method still cost less than the trees when the trees keep their own "
        f"scores, on both {source.unit}s 2 and 3. If not, the saving came from bad scaling.",
        {"methods": {k: asdict(m) for k, m in methods.items()}, "capacity": CAPACITY},
        source,
    )
    with registry.run(plan) as outcome, threadpool_limits(THREADS):
        found: dict[str, Any] = {}
        for name, method in methods.items():
            rows: dict[str, dict[str, list[float]]] = {
                k: {str(m): [] for m in CHOICE_MONTHS}
                for k in ("cost_per_1000", "with_answers", "predicted_over_actual")
            }
            for months, m in product(data.values(), CHOICE_MONTHS):
                past, now = months[: m - 1], months[m - 1]
                p = chance_of_fraud(method, past, now)
                scaled = replace(now, daunt=rescale_with_answers(p, now.labels))
                rows["cost_per_1000"][str(m)].append(_cost(method, months, m, CAPACITY))
                # "daunt" without disagreement decides from the score it is given.
                actions = decide(Method("daunt"), past, scaled, CAPACITY)
                rows["with_answers"][str(m)].append(
                    float(1000 * case_costs(now.labels, actions).mean())
                )
                rows["predicted_over_actual"][str(m)].append(float(p.mean() / now.labels.mean()))
            found[name] = rows
            shown = {k: [round(float(np.mean(c)), 2) for c in v.values()] for k, v in rows.items()}
            print(name, shown, flush=True)
        raw = found["trees, as they are"]["cost_per_1000"]
        held = [
            f
            for f in ("stacking", "ours")
            if all(np.mean(found[f]["cost_per_1000"][m]) < np.mean(raw[m]) for m in raw)
        ]
        outcome.metrics = {"methods": found, "still_cheaper": held}
        outcome.decision = "keep" if held else "reject"
        outcome.finding = f"Still cheaper than uncorrected trees on both: {held or 'none'}."
        print(outcome.finding, flush=True)


def winners(entries: list[Entry], source: Dataset = BAF) -> dict[str, Method]:
    """The best recorded settings of each family. Raises if the search is incomplete."""
    entries = source.runs(entries)
    result: dict[str, Method] = {}
    for family in FAMILIES:
        done = [
            e
            for e in entries
            if e["stage"] == SEARCH_STAGE
            and e["config"]["family"] == family
            and e["status"] == "completed"
        ]
        expected = len(candidates(family, result.get("stacking")))
        if len(done) != expected:
            raise RuntimeError(f"{family}: expected {expected} finished tries, found {len(done)}")
        best = min(done, key=lambda e: e["metrics"]["average"])
        result[family] = Method(**best["config"]["method"])
    return result


def compare(costs: Floats, baseline: Floats) -> dict[str, Any]:
    """Saving against a baseline in percent, with a 95% range from resampling cases."""
    rng = np.random.default_rng(0)
    drawn = []
    for _ in range(RESAMPLES):
        rows = rng.integers(0, len(costs), len(costs))
        drawn.append(100 * (1 - costs[rows].mean() / baseline[rows].mean()))
    low, high = np.quantile(drawn, [0.025, 0.975])
    return {
        "saving_percent": float(100 * (1 - costs.mean() / baseline.mean())),
        "range": [float(low), float(high)],
    }


def _blocked_by_age(actions: Ints, labels: Ints, age: Floats) -> dict[str, float]:
    return {
        name: float((actions[(age >= low) & (age < high) & (labels == 0)] == Action.BLOCK).mean())
        for name, (low, high) in AGES.items()
    }


def _describe(
    method: Method, data: dict[int, list[Month]], age: Floats | None, single: dict[int, Ints] | None
) -> tuple[dict[str, Any], Floats, dict[int, Ints]]:
    """Measures averaged over seeds, the average cost of each case, and the actions."""
    rows, costs, taken = [], [], {}
    for seed, months in data.items():
        past, now = months[:-1], months[-1]
        actions = taken[seed] = decide(method, past, now, CAPACITY)
        costs.append(case_costs(now.labels, actions))
        errors, automatic = automatic_errors(now.labels, actions)
        reviewed = actions == Action.REVIEW
        row = {
            **{f"cost_at_{c:.0%}": _cost(method, months, CONFIRM_MONTH, c) for c in CAPACITIES},
            "automatic_error_rate": errors / automatic,
            "fraud_per_100_reviews": float(100 * now.labels[reviewed].mean()),
            **{
                f"honest_blocked, {k}": v
                for k, v in (
                    {} if age is None else _blocked_by_age(actions, now.labels, age)
                ).items()
            },
        }
        if single is not None:
            # A case sent to a person counts as decided correctly.
            change = mistakes_fixed_and_added(
                now.labels,
                np.where(single[seed] == Action.REVIEW, now.labels, single[seed]),
                np.where(reviewed, now.labels, actions),
            )
            row |= {"mistakes_fixed": change.fixed, "mistakes_added": change.added}
        rows.append(row)
    return (
        {
            name: {
                "mean": float(np.mean([r[name] for r in rows])),
                "low": float(min(r[name] for r in rows)),
                "high": float(max(r[name] for r in rows)),
            }
            for name in rows[0]
        },
        np.mean(costs, axis=0),
        taken,
    )


def _limits(method: Method, data: dict[int, list[Month]]) -> dict[str, Any]:
    """For each error target: the review share chosen beforehand, and whether the target held."""
    result: dict[str, Any] = {}
    for target in TARGETS:
        rows = []
        for months in data.values():
            for month in (3, 4):
                past, now = months[: month - 1], months[month - 1]
                share = review_needed(method, past, target, SHARES)
                rate = None
                if share is not None:
                    errors, automatic = automatic_errors(
                        now.labels, decide(method, past, now, share)
                    )
                    rate = errors / automatic
                rows.append({"month": month, "share": share, "error_rate": rate})
        result[str(target)] = rows
    return result


def confirm(
    registry: Registry, parts: dict[str, pa.Table], folder: Path, source: Dataset = BAF
) -> None:
    """Judge the chosen settings on month 4. Allowed once, so month 4 cannot become a guide."""
    entries = registry.log.verify()
    if any(
        e["stage"] == CONFIRM_STAGE and e["status"] == "completed" for e in source.runs(entries)
    ):
        raise RecordError(f"{source.unit} 4 was already used to confirm stage 3")
    chosen = winners(entries, source)
    methods: dict[str, Method] = {**chosen}
    ours = chosen["ours"]
    methods["ours with random checks"] = replace(ours, audit=0.1)
    if ours.situations:
        methods["ours without situations"] = replace(ours, situations=0)
    if ours.spread:
        methods["ours without spread"] = replace(ours, spread=False)
    if ours.disagreement:
        methods["ours without disagreement"] = replace(ours, disagreement=0.0)
    if ours.memory < 1:
        methods["ours without memory"] = replace(ours, memory=1.0)
    plan = _plan(
        entries,
        CONFIRM_STAGE,
        f"Our method costs less than the strongest baseline on {source.unit} 4, with a 95% range "
        f"above zero. Settings come from {source.unit}s 2 and 3.",
        {"methods": {k: asdict(m) for k, m in methods.items()}, "capacity": CAPACITY},
        source,
    )
    data = load_months(entries, parts, folder, last=CONFIRM_MONTH, source=source)
    last = parts["calibrate"]
    # Only BAF says how old people are.
    age = last["customer_age"].to_numpy() if "customer_age" in last.column_names else None
    with registry.run(plan) as outcome, threadpool_limits(THREADS):
        costs: dict[str, Floats] = {}
        single: dict[int, Ints] | None = None
        outcome.metrics["methods"] = {}
        for name, method in methods.items():
            found, costs[name], actions = _describe(method, data, age, single)
            if name == "single":
                single = actions
            outcome.metrics["methods"][name] = found
            print(name, {k: round(v["mean"], 4) for k, v in found.items()}, flush=True)
        strongest = min(BASELINES, key=lambda b: float(costs[b].mean()))
        outcome.metrics["strongest_baseline"] = strongest
        outcome.metrics["savings"] = {
            name: {b: compare(costs[name], costs[b]) for b in BASELINES if b != name}
            for name in methods
        }
        outcome.metrics["error_limits"] = _limits(ours, data)
        against = outcome.metrics["savings"]["ours"][strongest]
        held = against["range"][0] > 0
        outcome.finding = f"Saving against {strongest}: {against}. Expectation held: {held}."
        outcome.decision = "keep" if held else "investigate"
        print(outcome.finding, flush=True)
