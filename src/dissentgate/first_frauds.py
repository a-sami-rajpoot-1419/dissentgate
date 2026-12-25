"""Why do the best trees miss the first fraud on a card? A study, not a new method.

Three things are asked. Would a model that studies only first frauds, or one with fresh answers,
catch more of them? Do missed ones come in groups across cards? Would more reviews pay off? The
meaning of every answer was written before the run. Period 4 is never used.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
from numpy.typing import NDArray
from threadpoolctl import threadpool_limits

from dissentgate import card_memory, cards, stage3, witness_gate, witnesses
from dissentgate.card_memory import _path, _saved, _tables, _trees
from dissentgate.cards_report import card_ids
from dissentgate.consensus import case_costs
from dissentgate.datasets import CARDS
from dissentgate.models import MODEL_NAMES, TrainingConfig
from dissentgate.policy import Action, Costs
from dissentgate.recorder import Registry, file_hash
from dissentgate.witnesses import BEST, CROWDS, MODELS, PERIODS

Floats = NDArray[np.float64]
Ints = NDArray[np.int64]
Marks = NDArray[np.bool_]

SCORES_STAGE, STUDY_STAGE = "first-fraud-scores", "first-fraud-study"
SPECIALIST, FRESH = "studies first frauds only", "also knows answers of the same weeks"
ARMS = (SPECIALIST, FRESH)
CAPACITIES = (0.05, 0.10, 0.15, 0.20)
BANDS = (0.0, 0.01, 0.02, 10 / 110, 1.0)  # fraud chance; 2% pays a review, 9.1% pays a block

# Meaning of the answers, written before the run. Points are first frauds caught, of 100.
MANY, SOME = 10, 3
GROUPED, LIFT = 0.20, 3


def fresh_scores(
    x: Floats, y: Ints, later: Marks, group: Ints, seed: int, config: TrainingConfig
) -> Floats:
    """Scores of the later rows by trees that also know the same weeks of other cards.

    This uses answers nobody has at that moment. It shows what is there to find, not a method.
    """
    fold = (np.random.default_rng(seed).permutation(int(group.max()) + 1) % 3)[group]
    result = np.empty(len(y))
    for k in range(3):
        asked = later & (fold == k)
        known = ~later | (fold != k)  # past payments of the card stay, as for the best trees
        result[asked] = _trees(x[known], y[known], x[asked], config)
    return result[later]


def make_scores(
    registry: Registry, parts: dict[str, pa.Table], tuned: TrainingConfig, folder: Path
) -> None:
    """Both study models see exactly the facts of the best trees, with the same settings."""
    entries = registry.log.verify()
    for period in PERIODS:
        whole, train = _tables(parts, period)
        rows, n, labels = witnesses.Rows.of(whole, train), len(train), CARDS.labels(whole)
        _, repeat = card_memory.first_or_repeat(rows.card, labels)
        later = np.arange(len(labels)) >= n
        for seed in witnesses.SEEDS:
            config = replace(tuned, seed=seed)
            path = _path(folder, seed, period, "kept-out")
            stage = card_memory.CAUSE_STAGE
            suspicion = _saved(entries, stage, path, seed=seed, month=period)["scores"]
            plan = stage3._plan(
                entries,
                SCORES_STAGE,
                "Scores for a study of missed first frauds: one model that studies only first "
                "frauds and one that also knows answers of the same weeks.",
                {**asdict(config), "month": period, "arms": list(ARMS)},
                CARDS,
            )
            with registry.run(replace(plan, seed=seed, model=MODEL_NAMES[0])) as outcome:
                x = rows.facts(labels, suspicion)[BEST]
                kept = ~later & ~repeat
                scores = {
                    "specialist": _trees(x[kept], labels[kept], x[n:], config),
                    "fresh": fresh_scores(x, labels, later, rows.group, seed, config),
                }
                path = _path(folder, seed, period, "first-frauds")
                np.savez(path, labels=labels[n:], **scores)  # type: ignore[arg-type]
                outcome.metrics = {"file_sha256": file_hash(path)}
                outcome.finding = "Scores saved."
            print(f"seed {seed} period {period}: done", flush=True)


def caught(score: Floats, first: Marks, honest: Marks, alarms: int) -> Marks:
    """First frauds above the score at which `alarms` honest payments are flagged."""
    line = np.sort(score[honest])[-alarms]
    return np.asarray(score[first] >= line)


def verdict(gain: Sequence[float], low: Sequence[float]) -> str:
    """Gain in first frauds caught of 100, on both periods, and the low ends of the ranges."""
    if min(gain) >= MANY and min(low) > 0:
        return "much"
    if min(gain) >= SOME and min(low) > 0:
        return "some"
    return "little or nothing" if max(gain) < SOME else "unclear"


def shared(table: pa.Table, card: Ints, marks: Floats) -> dict[str, Marks]:
    """Was a marked payment seen on another card with the same value in the 24 hours before?"""
    seconds = table[cards.SECONDS].to_numpy()
    result = {}
    for name, names in CROWDS.items():
        key, known = witnesses.codes(table, names)
        own = witnesses.pair(key, card)
        others = witnesses.before(key, seconds, marks, 1) - witnesses.before(own, seconds, marks, 1)
        result[name] = known & (others > 0.5)
    return result


def followed(card: Ints, seconds: Ints, y: Ints, days: float) -> Marks:
    """Payments with a later fraud on the same card within `days`."""
    back = slice(None, None, -1)
    flipped = (seconds.max() - seconds)[back]
    marks = witnesses.before(card[back], flipped, y[back].astype(np.float64), days)
    return np.asarray(marks[back] > 0.5)


def study(registry: Registry, parts: dict[str, pa.Table], folder: Path) -> None:
    entries = registry.log.verify()
    plan = stage3._plan(
        entries,
        STUDY_STAGE,
        "Missed first frauds are explained by one of three things: old answers, a model that "
        "studies the wrong frauds, or facts that do not show them. Read with DECISIONS.md.",
        {"capacities": list(CAPACITIES), "bands": list(BANDS)},
        CARDS,
    )
    plan.config["seeds"] = list(witnesses.SEEDS)
    costs = Costs()
    pays = costs.wrong_block / (costs.wrong_block + costs.missed_fraud)
    result: dict[str, Any] = {}
    with registry.run(plan) as outcome, threadpool_limits(stage3.THREADS):
        for period in PERIODS:
            whole, train = _tables(parts, period)
            n, labels, card = len(train), CARDS.labels(whole), card_memory.finer_cards(whole)
            when, seconds = whole[cards.TIME].to_numpy(), whole[cards.SECONDS].to_numpy()
            y, now, group = labels[:n], labels[n:], card_ids(whole)[n:]
            first = card_memory.first_or_repeat(card, labels)[0][n:]
            honest, nobody = now == 0, np.zeros(len(labels), dtype=bool)
            true_groups = shared(whole, card, labels.astype(np.float64))
            next_week = followed(card, seconds, labels, 7)[n:]
            found: dict[str, list[Any]] = {
                k: [] for k in ("alarms", "bands", "groups", "reviews", "followed", "missed")
            }
            hits: dict[str, Floats] = {a: np.zeros(int(first.sum())) for a in (BEST, *ARMS)}
            for seed in witnesses.SEEDS:
                saved = _saved(
                    entries,
                    witnesses.SCORES_STAGE,
                    witnesses._score_path(folder, seed, period),
                    seed=seed,
                    month=period,
                    arm="all",
                )
                path = _path(folder, seed, period, "first-frauds")
                extra = _saved(entries, SCORES_STAGE, path, seed=seed, month=period)
                p = witness_gate.chances(
                    saved["unseen"], y, when[:n], nobody[:n], saved["scores"], nobody[n:]
                )[BEST]
                chosen = witnesses.act(p)
                alarms = int((honest & (chosen != Action.APPROVE)).sum())
                scores = {
                    BEST: saved["scores"][:, MODELS.index(BEST)],
                    SPECIALIST: extra["specialist"],
                    FRESH: extra["fresh"],
                }
                for name, score in scores.items():
                    hits[name] += caught(score, first, honest, alarms) / len(witnesses.SEEDS)

                approved = chosen == Action.APPROVE
                missed, fine = first & approved, honest & approved
                # What a live system could see: payments that looked suspicious, not true frauds.
                suspicion = _saved(
                    entries,
                    card_memory.CAUSE_STAGE,
                    _path(folder, seed, period, "kept-out"),
                    seed=seed,
                    month=period,
                )["scores"]
                visible = shared(whole, card, (suspicion >= pays).astype(np.float64))
                found["alarms"].append(alarms / int(honest.sum()))
                found["missed"].append(int(missed.sum()))
                found["followed"].append(float(next_week[missed].mean()))
                found["bands"].append(
                    {
                        kind: (np.histogram(p[who], BANDS)[0] / who.sum()).tolist()
                        for kind, who in (("missed first frauds", missed), ("honest", fine))
                    }
                )
                found["groups"].append(
                    {
                        how: {k: [float(m[n:][w].mean()) for w in (missed, fine)] for k, m in s}
                        for how, s in (
                            ("true frauds", true_groups.items()),
                            ("suspicious payments", visible.items()),
                        )
                    }
                )
                for capacity in CAPACITIES:
                    actions = witnesses.act(p, capacity=capacity)
                    found["reviews"].append(
                        {
                            "capacity": capacity,
                            "cost_per_1000": float(1000 * case_costs(now, actions).mean()),
                            "first_missed": float((actions[first] == Action.APPROVE).mean()),
                            "honest_blocked": float((actions[honest] == Action.BLOCK).mean()),
                        }
                    )
            result[str(period)] = {
                **found,
                "first_frauds": int(first.sum()),
                "caught": {k: float(100 * v.mean()) for k, v in hits.items()},
                # Share of the misses that goes away, drawing whole card groups again and again.
                "fewer_misses": {
                    a: card_memory.saving_range(1 - hits[BEST], 1 - hits[a], group[first])
                    for a in ARMS
                },
            }
        words = {
            a: verdict(
                [result[str(q)]["caught"][a] - result[str(q)]["caught"][BEST] for q in PERIODS],
                [result[str(q)]["fewer_misses"][a][0] for q in PERIODS],
            )
            for a in ARMS
        }
        outcome.metrics = {"periods": result, "gain": words}
        outcome.finding = "; ".join(f"{k}: {v}" for k, v in words.items())
    print(outcome.finding, flush=True)
