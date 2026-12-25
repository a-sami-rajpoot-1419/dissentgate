"""Reviewers who make mistakes, two review limits, and one model that attends to first frauds.

The model is the best trees with one change: the k-th fraud on a card counts 1/k in training, so a
card with many frauds no longer speaks for all fraud. Reviewer mistakes are an assumption, as the
data has no reviewers. Rules were written before the run. Period 4 is never used.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, replace
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
from numpy.typing import NDArray
from threadpoolctl import threadpool_limits

from dissentgate import card_memory, cards, stage3, witness_gate, witnesses
from dissentgate.baf import DataError
from dissentgate.card_memory import FOLDS, _path, _saved, _tables, _trees
from dissentgate.cards_report import card_ids
from dissentgate.datasets import CARDS
from dissentgate.models import MODEL_NAMES, TrainingConfig
from dissentgate.policy import Action, Costs
from dissentgate.recorder import Registry, file_hash
from dissentgate.witnesses import BEST, MODELS, PERIODS

Floats = NDArray[np.float64]
Ints = NDArray[np.int64]
Marks = NDArray[np.bool_]

SCORES_STAGE, COMPARE_STAGE = "attention-scores", "attention-compare"
ATTENTIVE = "trees that attend to first frauds"
VERSIONS = (BEST, ATTENTIVE)
CAPACITIES = (0.05, 0.10)
RIGHT = (1.0, 0.95, 0.9, 0.8, 0.7)  # how often a reviewer decides correctly, fraud or not
REAL = 0.9  # the assumption used for the verdicts
SETTINGS = tuple((c, r) for c in CAPACITIES for r in (1.0, REAL))


def turn(card: Ints, y: Ints) -> Ints:
    """1 for the first fraud on a card, 2 for the second and so on; 0 if honest. In time order."""
    result, seen = np.zeros(len(y), dtype=np.int64), dict[int, int]()
    for i in np.flatnonzero(y == 1):
        key = int(card[i])
        result[i] = seen[key] = seen.get(key, 0) + 1
    return result


def attention(card: Ints, y: Ints) -> Floats:
    return np.asarray(1 / np.maximum(turn(card, y), 1), dtype=np.float64)


def after_review(right: float) -> tuple[float, float]:
    """Expected cost of sending a fraud, and an honest payment, to a person."""
    costs = Costs()
    return (
        costs.review + (1 - right) * costs.missed_fraud,
        costs.review + (1 - right) * costs.wrong_block,
    )


def act(p: Floats, capacity: float, right: float) -> Ints:
    """The cheapest action, with reviews where they save most. A review that saves nothing is
    not used, so with weak reviewers fewer than the limit may be sent."""
    costs = Costs()
    if_approved, if_blocked = costs.missed_fraud * p, costs.wrong_block * (1 - p)
    fraud, honest = after_review(right)
    saves = np.minimum(if_approved, if_blocked) - (p * fraud + (1 - p) * honest)
    actions = np.where(if_blocked < if_approved, Action.BLOCK, Action.APPROVE).astype(np.int64)
    best = np.argsort(-saves, kind="stable")[: round(capacity * len(p))]
    actions[best[saves[best] > 0]] = Action.REVIEW
    return actions


def expected_costs(y: Ints, actions: Ints, right: float) -> Floats:
    costs, (fraud, honest) = Costs(), after_review(right)
    return np.select(
        [
            (actions == Action.REVIEW) & (y == 1),
            actions == Action.REVIEW,
            (actions == Action.APPROVE) & (y == 1),
            (actions == Action.BLOCK) & (y == 0),
        ],
        [fraud, honest, costs.missed_fraud, costs.wrong_block],
        default=0.0,
    ).astype(np.float64)


def lost(actions: Ints, inside: Marks, wrong: Action, right: float) -> float | None:
    """Share of these payments that ends with the wrong answer, reviewers' mistakes included."""
    chosen = actions[inside]
    if not len(chosen):
        return None
    return float((chosen == wrong).mean() + (1 - right) * (chosen == Action.REVIEW).mean())


def make_scores(
    registry: Registry, parts: dict[str, pa.Table], tuned: TrainingConfig, folder: Path
) -> None:
    """The same facts, settings, seeds and folds as the best trees. Only the weights differ."""
    entries = registry.log.verify()
    for period in PERIODS:
        whole, train = _tables(parts, period)
        rows, y, labels = witnesses.Rows.of(whole, train), CARDS.labels(train), CARDS.labels(whole)
        n, weights = len(y), attention(rows.card[: len(y)], y)
        for seed in witnesses.SEEDS:
            config = replace(tuned, seed=seed)
            suspicion = _saved(
                entries,
                card_memory.CAUSE_STAGE,
                _path(folder, seed, period, "kept-out"),
                seed=seed,
                month=period,
            )["scores"]
            plan = stage3._plan(
                entries,
                SCORES_STAGE,
                "The best trees, trained again with the k-th fraud on a card counting 1/k.",
                {**asdict(config), "month": period, "weights": "1/k for the k-th fraud on a card"},
                CARDS,
            )
            with registry.run(replace(plan, seed=seed, model=MODEL_NAMES[0])) as outcome:
                x = rows.facts(labels, suspicion)[BEST]
                rng, group = np.random.default_rng(seed), rows.group
                fold = (rng.permutation(int(group.max()) + 1) % FOLDS)[group[:n]]
                unseen = np.empty(n)
                for k in range(FOLDS):
                    inside = np.flatnonzero(fold != k)
                    unseen[fold == k] = _trees(
                        x[inside], y[inside], x[:n][fold == k], config, weights[inside]
                    )
                path = _path(folder, seed, period, "attention")
                np.savez(
                    path,
                    scores=_trees(x[:n], y, x[n:], config, weights),
                    unseen=unseen,
                    labels=labels[n:],
                )
                outcome.metrics = {"file_sha256": file_hash(path)}
                outcome.finding = "Scores saved."
            print(f"seed {seed} period {period}: done", flush=True)


def goes_on(
    zone: str, ranges: Sequence[Sequence[float]], elsewhere: Sequence[Sequence[float]]
) -> bool:
    """The written rule. `elsewhere` holds the savings of both periods in the other settings."""
    real = zone == "clear yes" or (zone == "leans yes" and min(r[0] for r in ranges) > 0)
    return real and all(float(np.mean(s)) >= 0 for s in elsewhere)


def _name(capacity: float, right: float) -> str:
    return f"{capacity:.0%} reviewed, reviewers {right:.0%} right"


def compare(registry: Registry, parts: dict[str, pa.Table], folder: Path) -> None:
    entries = registry.log.verify()
    plan = stage3._plan(
        entries,
        COMPARE_STAGE,
        "Reviewing 10% instead of 5% still pays when reviewers make mistakes, and trees that "
        "attend to first frauds cost less than the best trees. Read with DECISIONS.md.",
        {"versions": list(VERSIONS), "capacities": list(CAPACITIES), "right": list(RIGHT)},
        CARDS,
    )
    plan.config["seeds"] = list(witnesses.SEEDS)
    with registry.run(plan) as outcome, threadpool_limits(stage3.THREADS):
        rows: list[dict[str, Any]] = []
        model: dict[str, dict[str, Any]] = {_name(*s): {} for s in SETTINGS}
        limit: dict[str, dict[str, Any]] = {f"{r:.0%}": {} for r in RIGHT}
        for period in PERIODS:
            whole, train = _tables(parts, period)
            n, labels, card = len(train), CARDS.labels(whole), card_memory.finer_cards(whole)
            when, group = whole[cards.TIME].to_numpy(), card_ids(whole)[n:]
            y, now, nobody = labels[:n], labels[n:], np.zeros(len(labels), dtype=bool)
            first, repeat = (m[n:] for m in card_memory.first_or_repeat(card, labels))
            totals = {
                (v, c, r): np.zeros(len(now)) for v in VERSIONS for c in CAPACITIES for r in RIGHT
            }
            for seed in witnesses.SEEDS:
                old = _saved(
                    entries,
                    witnesses.SCORES_STAGE,
                    witnesses._score_path(folder, seed, period),
                    seed=seed,
                    month=period,
                    arm="all",
                )
                path = _path(folder, seed, period, "attention")
                new = _saved(entries, SCORES_STAGE, path, seed=seed, month=period)
                if not all(np.array_equal(s["labels"], now) for s in (old, new)):
                    raise DataError(f"period {period}: scores and data are not in the same order")
                column = MODELS.index(BEST)
                scores = {
                    BEST: (old["unseen"][:, column], old["scores"][:, column]),
                    ATTENTIVE: (new["unseen"], new["scores"]),
                }
                for version, (unseen, later) in scores.items():
                    # The recorded correction for the best trees, learned the same way for both.
                    seen, asked = (np.repeat(s[:, None], len(MODELS), 1) for s in (unseen, later))
                    p = witness_gate.chances(seen, y, when[:n], nobody[:n], asked, nobody[n:])[BEST]
                    for capacity in CAPACITIES:
                        for right in RIGHT:
                            actions = act(p, capacity, right)
                            each = expected_costs(now, actions, right)
                            totals[version, capacity, right] += each
                            rows.append(
                                {
                                    "version": version,
                                    "period": period,
                                    "seed": seed,
                                    "capacity": capacity,
                                    "right": right,
                                    "cost_per_1000": float(1000 * each.mean()),
                                    "reviewed": float((actions == Action.REVIEW).mean()),
                                    "missed": {
                                        k: lost(actions, m, Action.APPROVE, right)
                                        for k, m in (
                                            ("fraud", now == 1),
                                            ("first", first),
                                            ("repeat", repeat),
                                        )
                                    },
                                    "honest_blocked": lost(actions, now == 0, Action.BLOCK, right),
                                }
                            )

            def saved(before: Floats, after: Floats, group: Ints = group) -> dict[str, Any]:
                return {
                    "saving": float(1 - after.sum() / before.sum()),
                    "range": card_memory.saving_range(before, after, group),
                }

            for c, r in SETTINGS:
                model[_name(c, r)][str(period)] = saved(totals[BEST, c, r], totals[ATTENTIVE, c, r])
            [(few, many)] = pairwise(CAPACITIES)
            for r in RIGHT:
                limit[f"{r:.0%}"][str(period)] = saved(totals[BEST, few, r], totals[BEST, many, r])

        def zone(found: dict[str, Any]) -> str:
            both = [found[str(p)] for p in PERIODS]
            return witnesses.zone([b["saving"] for b in both], [b["range"] for b in both])

        main, *others = model.values()
        outcome.metrics = {
            "rows": rows,
            "model": model,
            "model_zones": {k: zone(v) for k, v in model.items()},
            "limit": limit,
            "limit_zones": {k: zone(v) for k, v in limit.items()},
            "goes_on": goes_on(
                zone(main),
                [main[str(p)]["range"] for p in PERIODS],
                [[o[str(p)]["saving"] for p in PERIODS] for o in others],
            ),
        }
        outcome.finding = (
            f"10% instead of 5%, reviewers {REAL:.0%} right: "
            f"{outcome.metrics['limit_zones'][f'{REAL:.0%}']}. Attention to first frauds: "
            f"{outcome.metrics['model_zones'][_name(*SETTINGS[0])]}."
        )
    print(outcome.finding, flush=True)
