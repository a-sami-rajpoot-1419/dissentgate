"""Is it the models or the consensus? Splits the cost of our decisions between the two.

The same consensus rule is judged twice on each period: with weights learned from earlier periods,
as in real use, and with weights learned from other cases of the same period. The difference is
what better weighting could still save. What remains is out of reach for these scores, so only
better models or better evidence can remove it. Period 4 and the test periods are never used.
"""

from __future__ import annotations

from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
from numpy.typing import NDArray
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold
from threadpoolctl import threadpool_limits

from dissentgate import cards, last_round, rolling, stage3
from dissentgate.baf import DataError
from dissentgate.cards_report import card_ids
from dissentgate.consensus import Method, Month, case_costs, chance_of_fraud, decide
from dissentgate.datasets import CARDS, Dataset
from dissentgate.health import LIMIT, familiarity
from dissentgate.models import (
    MODEL_NAMES,
    Preparation,
    TrainingConfig,
    fit_linear,
    net_epochs,
)
from dissentgate.policy import Action, Costs
from dissentgate.recorder import Registry, file_hash

Floats = NDArray[np.float64]
Ints = NDArray[np.int64]
Marks = NDArray[np.bool_]
Entry = dict[str, Any]
Data = dict[tuple[int, int], tuple[list[Month], Month]]

REPAIR_STAGE, SPLIT_STAGE = "health-repaired-scores", "health-cost-split"
PERIODS = stage3.CHOICE_MONTHS
CONSENSUS = ("average", "stacking", "daunt", "ours")
LEARNED = ("stacking", "ours")  # the rules whose weights can be learned again
# Every form of the trees that a consensus must beat to count as helped.
PLAIN, STRONGEST, ALONE = "trees as they are", "strongest trees", "trees without helpers"
TREES = (PLAIN, MODEL_NAMES[0], STRONGEST, ALONE)
FOLDS = 5
# Sending 5% of cases to a person costs this much per 1,000 even if every decision is right.
FLOOR = 1000 * stage3.CAPACITY * Costs().review


def same_period(method: Method, now: Month, seed: int) -> Ints:
    """Decisions with weights learned from other cases of the same period. Never a forecast."""
    chance = np.empty(len(now.labels))
    folds = StratifiedKFold(FOLDS, shuffle=True, random_state=seed)
    for inside, outside in folds.split(now.scores, now.labels):
        known, asked = (
            Month(now.scores[rows], now.labels[rows], now.context[rows])
            for rows in (inside, outside)
        )
        chance[outside] = chance_of_fraud(method, [known], asked)
    # "daunt" decides from the chance it is given, so the review rule stays the same.
    given = Method("daunt", disagreement=method.disagreement)
    return decide(given, [], replace(now, daunt=chance), stage3.CAPACITY)


def split(best: float, reachable: float) -> dict[str, float]:
    """The cost above the unavoidable part, divided between consensus and models."""
    avoidable = best - FLOOR
    return {
        "consensus": (best - reachable) / avoidable,
        "models": (reachable - FLOOR) / avoidable,
    }


def loss_prevented(labels: Ints, actions: Ints, inside: Marks) -> float | None:
    """Share of the cost of approving everything that the decisions save. None without fraud."""
    nothing = Costs().missed_fraud * int(labels[inside].sum())
    if not nothing:
        return None
    return float(1 - case_costs(labels[inside], actions[inside]).sum() / nothing)


def fates(labels: Ints, together: Ints, alone: dict[str, Ints]) -> dict[str, float]:
    """What happened to each fraud: stopped, or approved although some model alone stopped it."""
    fraud = labels == 1
    stopped = together[fraud] != Action.APPROVE
    any_model = np.any([a[fraud] != Action.APPROVE for a in alone.values()], axis=0)
    trees = alone[MODEL_NAMES[0]][fraud] != Action.APPROVE
    return {
        "stopped": float(stopped.mean()),
        "approved, but some model stopped it": float((~stopped & any_model).mean()),
        "approved by every model": float((~stopped & ~any_model).mean()),
        "stopped, although the trees approved it": float((stopped & ~trees).mean()),
        "approved, although the trees stopped it": float((~stopped & trees).mean()),
    }


def _path(folder: Path, seed: int, period: int) -> Path:
    return folder / f"seed{seed}-repaired{period}.npz"


def repair(
    registry: Registry,
    parts: dict[str, pa.Table],
    tuned: TrainingConfig,
    folder: Path,
    source: Dataset = CARDS,
) -> None:
    """Make the scores of the two weaker models again, with a limit on extreme inputs.

    The trees do not use rescaled inputs, so their saved scores stay exactly as they are.
    """
    entries = registry.log.verify()
    data = last_round.load_unseen(entries, parts, folder, source)
    tables = rolling.by_month(parts, source)
    for period in PERIODS:
        train = pa.concat_tables([tables[p] for p in range(period)])
        encoder = source.encode(train)
        x, later = encoder.transform(train), encoder.transform(tables[period])
        y = source.labels(train)
        for seed in stage3.SEEDS:
            past, now = data[seed, period]
            config = replace(tuned, seed=seed, input_limit=LIMIT)
            plan = stage3._plan(
                entries,
                REPAIR_STAGE,
                "Input for the cost split: the same scores, with extreme inputs capped for the "
                "logistic regression and the network. The trees are unchanged.",
                {**asdict(config), "month": period},
                source,
            )
            with registry.run(replace(plan, seed=seed)) as outcome:
                unseen = np.concatenate([m.scores for m in past])
                folds = StratifiedKFold(rolling.FOLDS, shuffle=True, random_state=seed)
                for inside, outside in folds.split(x, y):
                    unseen[outside, 1:] = _weaker(x[inside], y[inside], x[outside], config)
                scores = now.scores.copy()
                scores[:, 1:] = _weaker(x, y, later, config)
                daunt = LogisticRegression().fit(unseen, y).predict_proba(scores)[:, 1]
                path = _path(folder, seed, period)
                np.savez(path, scores=scores, unseen=unseen, labels=now.labels, daunt=daunt)
                outcome.metrics = {"file_sha256": file_hash(path)}
                outcome.finding, outcome.decision = "Scores saved.", "keep"
            print(f"seed {seed} {source.unit} {period}: repaired", flush=True)


def _weaker(x: Floats, y: Ints, later: Floats, config: TrainingConfig) -> Floats:
    """Scores of the logistic regression and the network for later rows."""
    preparation = Preparation.fit(x, config.input_limit)
    prepared, asked = preparation.apply(x), preparation.apply(later)
    linear = fit_linear(prepared, y, config).predict_proba(asked)[:, 1]
    *_, net = net_epochs(prepared, y, config)
    return np.column_stack([linear, net.predict_proba(asked.astype(np.float32))[:, 1]])


def load_repaired(
    entries: list[Entry], parts: dict[str, pa.Table], folder: Path, source: Dataset = CARDS
) -> Data:
    hashes = {
        (e["seed"], e["config"]["month"]): e["metrics"]["file_sha256"]
        for e in source.runs(entries)
        if e["stage"] == REPAIR_STAGE and e["status"] == "completed"
    }
    result = {}
    for (seed, period), (past, now) in last_round.load_unseen(
        entries, parts, folder, source
    ).items():
        path = _path(folder, seed, period)
        if not path.exists() or file_hash(path) != hashes.get((seed, period)):
            raise DataError(f"{path} is missing or differs from the record")
        with np.load(path, allow_pickle=False) as stored:
            if not np.array_equal(stored["labels"], now.labels):
                raise DataError(f"{path}: scores and data are not in the same order")
            ends = np.cumsum([len(m.labels) for m in past])[:-1]
            before = np.split(stored["unseen"], ends)
            result[seed, period] = (
                [replace(m, scores=s) for m, s in zip(past, before, strict=True)],
                replace(now, scores=stored["scores"], daunt=stored["daunt"]),
            )
    return result


def cost_split(
    registry: Registry,
    parts: dict[str, pa.Table],
    folder: Path,
    source: Dataset = CARDS,
    repaired: bool = False,
) -> None:
    """Every method with its recorded settings: real use against weights from the same period."""
    entries = registry.log.verify()
    if source.name == CARDS.name:
        recorded = last_round.best_costs(entries, source)
        methods = {k: Method(**e["config"]["method"]) for k, e in recorded.items()}
        data = (load_repaired if repaired else last_round.load_unseen)(
            entries, parts, folder, source
        )
    else:
        methods = stage3.winners(entries, source)
        months = stage3.load_months(entries, parts, folder, last=max(PERIODS), source=source)
        data = {(s, p): (m[: p - 1], m[p - 1]) for s, m in months.items() for p in PERIODS}
    # The corrected trees that cost least in the recorded search. They may let the other models
    # choose part of the reviews, so they are also judged without that help.
    strongest = methods["trees" if source.name == CARDS.name else "single"]
    if strongest.model != MODEL_NAMES[0]:
        raise RuntimeError("the strongest single model is not the trees")
    methods = {k: methods[k] for k in CONSENSUS}
    methods |= {PLAIN: Method("raw", model=MODEL_NAMES[0]), STRONGEST: strongest}
    methods |= {ALONE: replace(strongest, disagreement=0.0)}
    methods |= {m: Method("single", model=m) for m in MODEL_NAMES}
    groups = _groups(parts, source)
    plan = stage3._plan(
        entries,
        SPLIT_STAGE,
        "Most of the cost above the unavoidable part remains even when the consensus learns its "
        "weights from the same period, so the models are the bottleneck, not the consensus.",
        {
            "methods": {k: asdict(m) for k, m in methods.items()},
            "repaired": repaired,
            "sees_the_answers": "only in the part named same_period",
        },
        source,
    )
    earlier = [
        e["run_id"]
        for e in source.runs(entries)
        if e["stage"] == SPLIT_STAGE and e["config"]["repaired"] == repaired
    ]
    plan = replace(plan, corrects=earlier[-1] if earlier else None)
    with registry.run(plan) as outcome, threadpool_limits(stage3.THREADS):
        costs: dict[str, dict[str, list[float]]] = {}
        reach: dict[str, dict[str, list[float]]] = {}
        fate: list[dict[str, Any]] = []
        prevented: list[dict[str, Any]] = []
        for (seed, period), (past, now) in data.items():
            taken = {k: decide(m, past, now, stage3.CAPACITY) for k, m in methods.items()}
            for name, actions in taken.items():
                row = costs.setdefault(name, {str(p): [] for p in PERIODS})
                row[str(period)].append(_cost(now.labels, actions))
            for name in (*LEARNED, MODEL_NAMES[0]):
                row = reach.setdefault(name, {str(p): [] for p in PERIODS})
                actions = same_period(methods[name], now, seed)
                row[str(period)].append(_cost(now.labels, actions))
            alone = {m: taken[m] for m in MODEL_NAMES}
            for name in CONSENSUS:
                fate.append(
                    {
                        "method": name,
                        "period": period,
                        "seed": seed,
                        **fates(now.labels, taken[name], alone),
                    }
                )
            for group, inside in groups[period].items():
                prevented.append(
                    {
                        "group": group,
                        "period": period,
                        "seed": seed,
                        "fraud_rate": float(now.labels[inside].mean()),
                        **{
                            k: loss_prevented(now.labels, a, inside)
                            for k, a in taken.items()
                            if k in ("ours", PLAIN)
                        },
                    }
                )
        best = min(CONSENSUS, key=lambda k: _mean(costs[k]))
        reachable = min(_mean(costs[best]), *(_mean(reach[k]) for k in LEARNED))
        shares = split(_mean(costs[best]), reachable)
        outcome.metrics = {
            "cost_per_1000": costs,
            "same_period": reach,
            "best_consensus": best,
            "floor": FLOOR,
            "share_of_avoidable_cost": shares,
            "fates": fate,
            "loss_prevented": prevented,
        }
        larger = max(shares, key=lambda k: shares[k])
        outcome.finding = f"The larger part of the avoidable cost lies with the {larger}."
        for label, table in (("real use", costs), ("same period", reach)):
            for k, v in table.items():
                print(label, k, {p: round(float(np.mean(c)), 1) for p, c in v.items()}, flush=True)
        print(best, shares, outcome.finding, flush=True)


def _cost(labels: Ints, actions: Ints) -> float:
    return float(1000 * case_costs(labels, actions).mean())


def _mean(costs: dict[str, list[float]]) -> float:
    return float(np.mean([np.mean(v) for v in costs.values()]))


def _groups(parts: dict[str, pa.Table], source: Dataset) -> dict[int, dict[str, Marks]]:
    """Rows of each period by week and, on cards, by product and by what was known of the card."""
    tables = rolling.by_month(parts, source)
    if source.name != CARDS.name:
        return {p: {} for p in PERIODS}
    whole = pa.concat_tables([tables[p] for p in range(max(PERIODS) + 1)])
    ids, y, period = card_ids(whole), source.labels(whole), whole[cards.TIME].to_numpy()
    result = {}
    for p in PERIODS:
        days = (tables[p][cards.SECONDS].to_numpy() - cards.DAY) // cards.DAY
        week = np.minimum((days - days.min()) // 7, 3)
        product = np.asarray(tables[p]["ProductCD"].fill_null("?").to_pylist())
        early = period <= p
        found = {f"week {w + 1}": week == w for w in np.unique(week)}
        found |= {f"product {v}": product == v for v in np.unique(product)}
        found |= familiarity(ids[early], y[early], period[early], p)
        result[p] = {name: inside for name, inside in found.items() if inside.any()}
    return result
