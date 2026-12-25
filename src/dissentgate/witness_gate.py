"""Last round of the witnesses: the card witness speaks only on cards with confirmed fraud.

The best trees decide every other payment. Nothing is trained here except two small corrections,
from scores already in the record. Rules were written before the run. Period 4 is never used.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
from numpy.typing import NDArray
from threadpoolctl import threadpool_limits

from dissentgate import card_memory, cards, stage3, witnesses
from dissentgate.baf import DataError
from dissentgate.card_memory import _saved, _tables
from dissentgate.cards_report import card_ids
from dissentgate.consensus import _fit, case_costs, log_odds
from dissentgate.datasets import CARDS
from dissentgate.recorder import Registry
from dissentgate.witnesses import BEST, MODELS, PERIODS, RECENT

Floats = NDArray[np.float64]
Ints = NDArray[np.int64]
Marks = NDArray[np.bool_]

STAGE = "witness-gate"
MAIN = "card witness on cards with confirmed fraud"
# Same cards, same extra correction, but no second model. It only explains and cannot pass.
CONTROL = "best trees with their own correction on those cards"
NAMES = (BEST, MAIN, CONTROL)


def known_fraud(card: Ints, period: Ints, y: Ints) -> Marks:
    """Cards with a fraud in any earlier period. Answers of the same period are not known yet."""
    result = np.zeros(len(card), dtype=bool)
    for p in np.unique(period):
        now = period == p
        result[now] = np.isin(card[now], card[(period < p) & (y == 1)])
    return result


def chances(
    unseen: Floats, y: Ints, period: Ints, gate: Marks, now: Floats, gate_now: Marks
) -> dict[str, Floats]:
    """Fraud chance per version. Outside the gate all three are the same number."""
    weights = RECENT ** (period.max() - period).astype(np.float64)
    seen, asked = log_odds(unseen), log_odds(now)
    best, card = MODELS.index(BEST), MODELS.index("card")
    base = _fit(seen[:, [best]], y, weights, asked[:, [best]], 1.0)
    result = {BEST: base}
    for name, columns in ((MAIN, [best, card]), (CONTROL, [best])):
        changed = base.copy()
        if gate_now.any() and len(np.unique(y[gate])) == 2:
            changed[gate_now] = _fit(
                seen[gate][:, columns], y[gate], weights[gate], asked[gate_now][:, columns], 1.0
            )
        result[name] = changed
    return result


def goes_on(zone: str, ranges: list[list[float]], against_control: list[float]) -> bool:
    """The written rule: a real saving on both periods, and the second model must be its cause."""
    real = zone == "clear yes" or (zone == "leans yes" and min(r[0] for r in ranges) > 0)
    return real and min(against_control) > 0


def compare(registry: Registry, parts: dict[str, pa.Table], folder: Path) -> None:
    entries = registry.log.verify()
    plan = stage3._plan(
        entries,
        STAGE,
        "The best trees, joined by the card witness only on cards with confirmed fraud, cost "
        "less than the best trees alone. Read with the zones in DECISIONS.md.",
        {"versions": list(NAMES), "capacity": stage3.CAPACITY},
        CARDS,
    )
    plan.config["seeds"] = list(witnesses.SEEDS)
    with registry.run(plan) as outcome, threadpool_limits(stage3.THREADS):
        rows: list[dict[str, Any]] = []
        savings: dict[str, dict[str, Any]] = {f"{MAIN} / {b}": {} for b in (BEST, CONTROL)}
        gates = {}
        for period in PERIODS:
            whole, train = _tables(parts, period)
            n, labels, card = len(train), CARDS.labels(whole), card_memory.finer_cards(whole)
            when = whole[cards.TIME].to_numpy()
            gate = known_fraud(card, when, labels)
            y, now, inside = labels[:n], labels[n:], gate[n:]
            first, repeat = (m[n:] for m in card_memory.first_or_repeat(card, labels))
            groups = {
                "fraud": now == 1,
                "first fraud on a card": first,
                "repeat fraud on a card": repeat,
                "fraud on a card with confirmed fraud": (now == 1) & inside,
                "honest": now == 0,
                "honest on a card with confirmed fraud": (now == 0) & inside,
            }
            gates[str(period)] = {
                "learned_from": int(gate[:n].sum()),
                "learned_from_frauds": int(y[gate[:n]].sum()),
                "share_of_payments": float(inside.mean()),
                "share_of_frauds": float(inside[now == 1].mean()),
            }
            totals = {name: np.zeros(len(now)) for name in NAMES}
            for seed in witnesses.SEEDS:
                saved = _saved(
                    entries,
                    witnesses.SCORES_STAGE,
                    witnesses._score_path(folder, seed, period),
                    seed=seed,
                    month=period,
                    arm="all",
                )
                if not np.array_equal(saved["labels"], now):
                    raise DataError(f"period {period}: scores and data are not in the same order")
                found = chances(saved["unseen"], y, when[:n], gate[:n], saved["scores"], inside)
                for name, p in found.items():
                    chosen = witnesses.act(p)
                    each = case_costs(now, chosen)
                    totals[name] += each
                    rows.append(
                        {
                            "approach": name,
                            "period": period,
                            "seed": seed,
                            "cost_per_1000": float(1000 * each.mean()),
                            "cost_in_gate": float(1000 * each[inside].sum() / len(each)),
                            "outcomes": {
                                g: witnesses.outcomes(chosen, m) for g, m in groups.items()
                            },
                        }
                    )
            for other in (BEST, CONTROL):
                savings[f"{MAIN} / {other}"][str(period)] = {
                    "saving": float(1 - totals[MAIN].sum() / totals[other].sum()),
                    "range": card_memory.saving_range(
                        totals[other], totals[MAIN], card_ids(whole)[n:]
                    ),
                }
        main, control = (
            [savings[f"{MAIN} / {b}"][str(p)] for p in PERIODS] for b in (BEST, CONTROL)
        )
        ranges = [s["range"] for s in main]
        zone = witnesses.zone([s["saving"] for s in main], ranges)
        go = goes_on(zone, ranges, [s["saving"] for s in control])
        outcome.metrics = {
            "rows": rows,
            "savings": savings,
            "gates": gates,
            "zone": zone,
            "goes_on": go,
        }
        outcome.finding = f"{zone}; {'ask for period 4' if go else 'combining ends on this data'}"
    print(outcome.finding, savings, gates, flush=True)
