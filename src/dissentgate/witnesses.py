"""Three witnesses with different evidence, against one model that sees all of it.

The payment witness sees this payment only. The card witness sees the card's own past and how
unusual this payment is for it. The crowd witness sees what happens on other cards. Several ways
of combining them are compared with one model that has every fact. The rules, with zones instead of
one line between pass and fail, were written before the first run. Period 4 is never used.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
from numpy.typing import NDArray
from threadpoolctl import threadpool_limits

from dissentgate import card_memory, cards, stage3
from dissentgate.baf import DataError
from dissentgate.card_memory import _path, _saved, _tables, _trees
from dissentgate.cards_report import card_ids
from dissentgate.consensus import _fit, case_costs, log_odds
from dissentgate.datasets import CARDS
from dissentgate.health import CHANCE, quality
from dissentgate.models import MODEL_NAMES, TrainingConfig
from dissentgate.policy import Action, Costs
from dissentgate.recorder import Registry, file_hash

Floats = NDArray[np.float64]
Ints = NDArray[np.int64]
Marks = NDArray[np.bool_]
Entry = dict[str, Any]

SCORES_STAGE, COMPARE_STAGE = "witness-scores", "witness-compare"
PERIODS = card_memory.PERIODS
# Drawing other cards moves the cost far more than another seed does, so three seeds are enough.
SEEDS = range(3)
FOLDS = card_memory.FOLDS
SHUFFLED = card_memory.SHUFFLED

# Zones, written before any run. Savings are shares of the cost of the version compared with.
CLEAR, SMALL = 0.03, 0.01
RECENT = 0.5  # weight of a period against the one after it, as in the recorded trees
HALF_LIFE = 26  # days after which a hit or a mistake counts half for reputation

WITNESSES = ("payment", "card", "crowd")
BEST, ONE = "best trees so far", "one model with all evidence"
MODELS = (BEST, ONE, *WITNESSES)  # the order of the saved columns
VOTE, EQUAL, REPUTATION = "majority vote", "equal say", "confidence and reputation"
TRUST, BOTH = "learned trust", "one model and witnesses"
APPROACHES = (BEST, ONE, *(f"{w} witness alone" for w in WITNESSES))
COMBINED = (VOTE, EQUAL, REPUTATION, TRUST, BOTH)

UNUSUAL = (
    "amount against the card's average",
    "the same, measured in the card's usual spread",
    "share of past payments with the same amount",
    "share of past payments with the same product",
    "share of past payments with the same email provider",
    "share of past payments from the same device",
    "share of past payments in the same quarter of the day",
    "waiting time against the card's usual waiting time",
)
CROWDS: dict[str, tuple[str, ...]] = {
    "device": ("DeviceInfo", "id_31", "id_33"),
    "email provider and product": ("P_emaildomain", "ProductCD"),
    "amount and product": ("TransactionAmt", "ProductCD"),
    "area": ("addr1", "addr2"),
    "card number range": ("card1",),
}
SEEN = ("payments in the last day", "average suspicion in the last 7 days", "fraud last period")


def codes(table: pa.Table, names: Sequence[str]) -> tuple[Ints, Marks]:
    """A number per combination of values, and which rows have any value at all."""
    columns = [pc.cast(table[n], pa.string()).combine_chunks() for n in names]
    known = np.any([pc.is_valid(c).to_numpy(zero_copy_only=False) for c in columns], axis=0)
    joined = pc.binary_join_element_wise(*(pc.fill_null(c, "?") for c in columns), "|")
    return np.asarray(joined.dictionary_encode().indices.to_numpy(), dtype=np.int64), known


def pair(a: Ints, b: Ints) -> Ints:
    return np.asarray(a * (int(b.max()) + 1) + b, dtype=np.int64)


def before(key: Ints, seconds: Ints, values: Floats, days: float) -> Floats:
    """Sum over earlier rows with the same key, at most `days` old. Rows must be in time order."""
    _, key = np.unique(key, return_inverse=True)
    step = 4 * (int(seconds.max()) + int(days * cards.DAY) + 1)
    order = np.argsort(key, kind="stable")
    place = key[order] * step + seconds[order]
    total = np.append(0.0, np.cumsum(values[order]))
    start = np.searchsorted(place, place - int(days * cards.DAY), side="left")
    result = np.empty(len(key))
    result[order] = total[np.arange(len(key))] - total[start]
    # Long running sums leave tiny errors that depend on other rows, and trees could split on them.
    return np.asarray(np.round(result, 6), dtype=np.float64)


def _part(top: Floats, bottom: Floats) -> Floats:
    """A share or an average, empty where there is nothing to divide by."""
    result = np.full(len(top), np.nan)
    np.divide(top, bottom, out=result, where=bottom > 0)
    return result


def unusual(table: pa.Table, card: Ints) -> Floats:
    """How different a payment is from the card's own last 26 days."""
    seconds = table[cards.SECONDS].to_numpy()
    amount, one = np.log1p(cards.numbers(table, "TransactionAmt")), np.ones(len(card))

    def past(key: Ints, values: Floats = one) -> Floats:
        return before(key, seconds, values, cards.PERIOD_DAYS)

    count = past(card)
    mean = _part(past(card, amount), count)
    spread = np.sqrt(np.maximum(np.round(_part(past(card, amount**2), count) - mean**2, 4), 0))
    same = [
        _part(past(pair(card, key)), count)
        for key in (
            *(
                codes(table, names)[0]
                for names in (["TransactionAmt"], ["ProductCD"], ["P_emaildomain"])
            ),
            codes(table, CROWDS["device"])[0],
            (seconds % cards.DAY) // (cards.DAY // 4),
        )
    ]
    # Waiting time since the last payment, and the average of the card's earlier waiting times.
    order = np.argsort(card, kind="stable")
    wait = np.zeros(len(card))
    follows = np.append(False, card[order][1:] == card[order][:-1])
    wait[order] = np.where(follows, np.append(0, np.diff(seconds[order])), 0)
    waited = np.zeros(len(card))
    waited[order] = follows
    usual = _part(past(card, wait), past(card, waited))
    rhythm = np.where(waited > 0, np.log1p(wait) - np.log1p(usual), np.nan)
    # Rounded for the same reason as the sums.
    return np.column_stack(
        [np.round(amount - mean, 4), np.round((amount - mean) / (spread + 0.1), 3), *same, rhythm]
    )


def crowd(table: pa.Table, card: Ints, period: Ints, suspicion: Floats, y: Ints) -> Floats:
    """What happened on other cards that share something with this payment.

    The fraud rate uses only the period before, because later answers are not known yet.
    """
    seconds, one = table[cards.SECONDS].to_numpy(), np.ones(len(card))
    columns = []
    for names in CROWDS.values():
        key, known = codes(table, names)
        own = pair(key, card)

        def others(
            values: Floats, days: float, key: Ints = key, own: Ints = own, known: Marks = known
        ) -> Floats:
            found = before(key, seconds, values, days) - before(own, seconds, values, days)
            return np.where(known, found, np.nan)

        columns.append(others(one, 1))
        columns.append(_part(others(suspicion, 7), others(one, 7)))
        columns.append(np.where(known, _rates(key, card, period, y), np.nan))
    return np.column_stack(columns)


def _rates(key: Ints, card: Ints, period: Ints, y: Ints) -> Floats:
    """Fraud rate of the key on other cards in the period before, near average for rare keys."""
    result = np.full(len(key), np.nan)
    _, own = np.unique(pair(key, card), return_inverse=True)
    for p in range(int(period.min()) + 1, int(period.max()) + 1):
        now, old = period == p, period == p - 1
        if not old.any():
            continue
        frauds, rows = np.zeros(int(now.sum())), np.zeros(int(now.sum()))
        for group, sign in ((key, 1), (own, -1)):
            size = int(group.max()) + 1
            rows += sign * np.bincount(group[old], minlength=size)[group[now]]
            frauds += sign * np.bincount(group[old], y[old], minlength=size)[group[now]]
        result[now] = (frauds + 20 * y[old].mean()) / (rows + 20)
    return result


def evidence(names: list[str]) -> dict[str, Marks]:
    """Which encoded columns each witness may see. Columns that name a card go to nobody.

    By the data owner's description, C counts things linked to the card, D holds days since
    earlier events of the card, and V holds ranks and counts across linked payments.
    """
    kinds = [re.fullmatch(r"([CDV])\d+( missing)?", n) for n in names]
    allowed = card_memory.clean_columns(names)
    letter = np.array([k.group(1) if k else "" for k in kinds])
    return {
        "payment": allowed & (letter == ""),
        "card": allowed & np.isin(letter, ["C", "D"]),
        "crowd": allowed & (letter == "V"),
    }


@dataclass(frozen=True)
class Rows:
    """Payments in time order, with everything that does not depend on answers or on a seed."""

    table: pa.Table
    x: Floats
    names: list[str]
    group: Ints
    card: Ints
    strange: Floats

    @classmethod
    def of(cls, whole: pa.Table, train: pa.Table) -> Rows:
        encoder, card = CARDS.encode(train), card_memory.finer_cards(whole)
        return cls(
            whole,
            encoder.transform(whole),
            encoder.names,
            card_ids(whole),
            card,
            unusual(whole, card),
        )

    def facts(self, known: Ints, suspicion: Floats) -> dict[str, Floats]:
        """What each model sees. `known` holds the answers; only those of past periods are used."""
        period, seconds = (self.table[c].to_numpy() for c in (cards.TIME, cards.SECONDS))
        old = [card_memory.confirmed(k, period, known) for k in (self.card, self.group)]
        recent = card_memory.remember(self.card, seconds, suspicion)
        memory = np.column_stack([recent, *old])
        around = crowd(self.table, self.card, period, suspicion, known)
        clean, sees = self.x[:, card_memory.clean_columns(self.names)], evidence(self.names)
        return {
            BEST: np.column_stack([clean, memory]),
            ONE: np.column_stack([clean, memory, self.strange, around]),
            "payment": self.x[:, sees["payment"]],
            "card": np.column_stack([self.x[:, sees["card"]], memory, self.strange]),
            "crowd": np.column_stack([self.x[:, sees["crowd"]], around]),
        }


def _score_path(folder: Path, seed: int, period: int) -> Path:
    return folder / f"seed{seed}-witnesses{period}.npz"


def make_scores(
    registry: Registry, parts: dict[str, pa.Table], tuned: TrainingConfig, folder: Path
) -> None:
    """Train one model on all evidence and one per witness, always with the same settings.

    Trust is learned from training rows scored by models that never saw the card. Otherwise a
    model that recognises cards would earn trust it loses on new ones.
    """
    entries = registry.log.verify()
    for period in PERIODS:
        whole, train = _tables(parts, period)
        rows, y = Rows.of(whole, train), CARDS.labels(train)
        labels, group = CARDS.labels(whole), rows.group
        answers = labels[len(y) :]
        for seed in SEEDS:
            config = replace(tuned, seed=seed)
            suspicion = _saved(
                entries,
                card_memory.CAUSE_STAGE,
                _path(folder, seed, period, "kept-out"),
                seed=seed,
                month=period,
            )["scores"]

            for arm in ("all", SHUFFLED) if seed == 0 and period == max(PERIODS) else ("all",):
                plan = stage3._plan(
                    entries,
                    SCORES_STAGE,
                    "Scores of one model with all evidence and of three witnesses with separate "
                    "evidence. With shuffled answers the model learns nothing.",
                    {
                        **asdict(config),
                        "month": period,
                        "arm": arm,
                        "unusual": list(UNUSUAL),
                        "crowds": list(CROWDS),
                    },
                    CARDS,
                )
                with registry.run(replace(plan, seed=seed, model=MODEL_NAMES[0])) as outcome:
                    if arm == SHUFFLED:
                        told = labels.copy()
                        told[: len(y)] = np.random.default_rng(seed).permutation(y)
                        used = rows.facts(told, suspicion)[ONE]
                        scores = _trees(used[: len(y)], told[: len(y)], used[len(y) :], config)
                        found = quality(answers, scores)
                        outcome.metrics = {**found, "fraud_rate": float(answers.mean())}
                        learns = found["pr_auc"] >= CHANCE * answers.mean()
                        outcome.finding = "It learned something!" if learns else "At chance level."
                        print(f"{SHUFFLED}: {found['pr_auc']:.4f}", flush=True)
                        continue
                    used_by = rows.facts(labels, suspicion)
                    rng = np.random.default_rng(seed)
                    fold = (rng.permutation(int(group.max()) + 1) % FOLDS)[group[: len(y)]]
                    unseen = np.empty((len(y), len(MODELS)))
                    later = np.empty((len(answers), len(MODELS)))
                    for i, name in enumerate(MODELS):
                        seen, new = used_by[name][: len(y)], used_by[name][len(y) :]
                        if name == BEST:  # already trained and recorded
                            arm_path = _path(folder, seed, period, card_memory.MAIN)
                            wanted = {"seed": seed, "month": period, "arm": card_memory.MAIN}
                            stage = card_memory.MEMORY_STAGE
                            later[:, i] = _saved(entries, stage, arm_path, **wanted)["scores"]
                        else:
                            later[:, i] = _trees(seen, y, new, config)
                        for k in range(FOLDS):
                            unseen[fold == k, i] = _trees(
                                seen[fold != k], y[fold != k], seen[fold == k], config
                            )
                    path = _score_path(folder, seed, period)
                    np.savez(path, scores=later, unseen=unseen, labels=answers)
                    outcome.metrics = {
                        "quality": {m: quality(answers, later[:, i]) for i, m in enumerate(MODELS)},
                        "columns": {m: used_by[m].shape[1] for m in MODELS},
                        "file_sha256": file_hash(path),
                    }
                    outcome.finding = "Scores saved."
                    shown = {
                        m: round(v["pr_auc"], 3) for m, v in outcome.metrics["quality"].items()
                    }
                    print(f"seed {seed} period {period}: {shown}", flush=True)


def reputation(p: Floats, y: Ints, age: Floats) -> Floats:
    """Points per witness: stopping fraud earns, missing it or blocking an honest payment costs.

    Every hit or mistake counts half as much after 26 more days. No points below zero.
    """
    costs = Costs()
    blocks = p >= costs.wrong_block / (costs.wrong_block + costs.missed_fraud)
    fraud = (y == 1)[:, None]
    points = np.where(
        fraud,
        np.where(blocks, costs.missed_fraud, -costs.missed_fraud),
        np.where(blocks, -costs.wrong_block, 0.0),
    )
    earned = np.maximum((points * 0.5 ** (age / HALF_LIFE)[:, None]).sum(axis=0), 0)
    return np.asarray(
        earned / earned.sum() if earned.sum() else np.full(p.shape[1], 1 / p.shape[1])
    )


def act(p: Floats, block: Marks | None = None, capacity: float = stage3.CAPACITY) -> Ints:
    """The same rule for everyone: the cheapest action, and the most costly doubts reviewed."""
    costs = Costs()
    if_approved, if_blocked = costs.missed_fraud * p, costs.wrong_block * (1 - p)
    block = if_blocked < if_approved if block is None else block
    actions = np.where(block, Action.BLOCK, Action.APPROVE).astype(np.int64)
    urgent = np.argsort(-np.minimum(if_approved, if_blocked), kind="stable")
    actions[urgent[: round(capacity * len(p))]] = Action.REVIEW
    return actions


def approaches(
    unseen: Floats, y: Ints, period: Ints, age: Floats, past: Marks, now: Floats, past_now: Marks
) -> tuple[dict[str, Ints], dict[str, list[float]]]:
    """Decisions of every approach, and the reputations. Learns from training rows only.

    `past` tells whether the card has earlier payments: trust may differ between the two.
    """
    weights = RECENT ** (period.max() - period).astype(np.float64)
    seen, asked = log_odds(unseen), log_odds(now)

    def correct(old: Floats, new: Floats) -> Floats:
        return _fit(old, y, weights, new, 1.0)

    def trusted(columns: list[int]) -> Floats:
        def widen(x: Floats, known: Marks) -> Floats:
            return np.column_stack([x, known, x * known[:, None]])

        return correct(widen(seen[:, columns], past), widen(asked[:, columns], past_now))

    alone = {m: correct(seen[:, [i]], asked[:, [i]]) for i, m in enumerate(MODELS)}
    alone_seen = np.column_stack([correct(seen[:, [i]], seen[:, [i]]) for i in range(len(MODELS))])
    result = {BEST: act(alone[BEST]), ONE: act(alone[ONE])}
    result |= {f"{w} witness alone": act(alone[w]) for w in WITNESSES}

    three = [MODELS.index(w) for w in WITNESSES]
    each, each_seen = np.column_stack([alone[w] for w in WITNESSES]), alone_seen[:, three]
    votes = each >= Costs().wrong_block / (Costs().wrong_block + Costs().missed_fraud)
    result[VOTE] = act(each.mean(axis=1), votes.sum(axis=1) >= 2)

    sure, sure_seen = log_odds(each), log_odds(each_seen)
    result[EQUAL] = act(
        correct(sure_seen.mean(axis=1, keepdims=True), sure.mean(axis=1, keepdims=True))
    )
    share = {
        name: reputation(each_seen[rows], y[rows], age[rows])
        for name, rows in (("card with a past", past), ("card without a past", ~past))
    }
    say, no_say = share.values()
    joined_seen = np.where(past, sure_seen @ say, sure_seen @ no_say)
    joined = np.where(past_now, sure @ say, sure @ no_say)
    result[REPUTATION] = act(correct(joined_seen[:, None], joined[:, None]))
    result[TRUST] = act(trusted(three))
    result[BOTH] = act(trusted([MODELS.index(ONE), *three]))
    return result, {k: [float(v) for v in s] for k, s in share.items()}


def zone(savings: Sequence[float], ranges: Sequence[Sequence[float]]) -> str:
    """What two periods say together. The words and lines were fixed before the first run."""
    if min(savings) >= CLEAR and min(r[0] for r in ranges) > 0:
        return "clear yes"
    if max(savings) <= -CLEAR and max(r[1] for r in ranges) < 0:
        return "clear no"
    if max(abs(s) for s in savings) <= SMALL:
        return "no real difference"
    if np.mean(savings) >= SMALL and min(savings) >= -SMALL:
        return "leans yes"
    if np.mean(savings) <= -SMALL and max(savings) <= SMALL:
        return "leans no"
    return "mixed"


def outcomes(actions: Ints, inside: Marks) -> dict[str, float]:
    """Shares approved, blocked and reviewed of the marked payments."""
    chosen = actions[inside]
    return {a.name.lower(): float((chosen == a).mean()) for a in Action} if len(chosen) else {}


def rescue(actions: dict[str, Ints], y: Ints) -> dict[str, float | None]:
    """Do the witnesses stop fraud that the one model approves, and how often are they right?"""
    missed = actions[ONE] == Action.APPROVE
    stops = np.sum([actions[f"{w} witness alone"] != Action.APPROVE for w in WITNESSES], axis=0)
    result: dict[str, float | None] = {}
    for name, needed in (("any witness", 1), ("two witnesses", 2)):
        flags = missed & (stops >= needed)
        frauds = missed & (y == 1)
        result[f"missed frauds stopped by {name}"] = (
            float((stops[frauds] >= needed).mean()) if frauds.any() else None
        )
        result[f"flags by {name} that are fraud"] = float(y[flags].mean()) if flags.any() else None
    return result


def compare(registry: Registry, parts: dict[str, pa.Table], folder: Path) -> None:
    """Every approach on the same payments, with the same reviews and prices."""
    entries = registry.log.verify()
    plan = stage3._plan(
        entries,
        COMPARE_STAGE,
        "Witnesses with different evidence, trusted by their record, cost less than one model "
        "that sees all of it. Read with the zones in DECISIONS.md.",
        {"approaches": [*APPROACHES, *COMBINED], "capacity": stage3.CAPACITY},
        CARDS,
    )
    plan.config["seeds"] = list(SEEDS)
    pairs = [(ONE, BEST), *((name, ONE) for name in COMBINED)]
    with registry.run(plan) as outcome, threadpool_limits(stage3.THREADS):
        rows: list[dict[str, Any]] = []
        savings: dict[str, dict[str, Any]] = {f"{a} / {b}": {} for a, b in pairs}
        for period in PERIODS:
            whole, train = _tables(parts, period)
            n, labels, card = len(train), CARDS.labels(whole), card_memory.finer_cards(whole)
            when, seconds = whole[cards.TIME].to_numpy(), whole[cards.SECONDS].to_numpy()
            past = before(card, seconds, np.ones(len(card)), cards.PERIOD_DAYS * len(cards.PERIODS))
            known, y, now = past > 0, labels[:n], labels[n:]
            age = (seconds[n] - seconds[:n]) / cards.DAY
            first, repeat = (m[n:] for m in card_memory.first_or_repeat(card, labels))
            groups = {
                "fraud": now == 1,
                "first fraud on a card": first,
                "repeat fraud on a card": repeat,
                "fraud on a card without a past": (now == 1) & ~known[n:],
                "honest": now == 0,
            }
            totals = {name: np.zeros(len(now)) for name in (*APPROACHES, *COMBINED)}
            for seed in SEEDS:
                path = _score_path(folder, seed, period)
                saved = _saved(entries, SCORES_STAGE, path, seed=seed, month=period, arm="all")
                if not np.array_equal(saved["labels"], now):
                    raise DataError(f"period {period}: scores and data are not in the same order")
                actions, share = approaches(
                    saved["unseen"], y, when[:n], age, known[:n], saved["scores"], known[n:]
                )
                for name, chosen in actions.items():
                    each = case_costs(now, chosen)
                    totals[name] += each
                    rows.append(
                        {
                            "approach": name,
                            "period": period,
                            "seed": seed,
                            "cost_per_1000": float(1000 * each.mean()),
                            "outcomes": {g: outcomes(chosen, m) for g, m in groups.items()},
                        }
                    )
                rows.append(
                    {
                        "approach": "context",
                        "period": period,
                        "seed": seed,
                        "reputation": share,
                        "rescue": rescue(actions, now),
                    }
                )
            for a, b in pairs:
                savings[f"{a} / {b}"][str(period)] = {
                    "saving": float(1 - totals[a].sum() / totals[b].sum()),
                    "range": card_memory.saving_range(totals[b], totals[a], card_ids(whole)[n:]),
                }
        zones = {
            k: zone([v[str(p)]["saving"] for p in PERIODS], [v[str(p)]["range"] for p in PERIODS])
            for k, v in savings.items()
        }
        outcome.metrics = {"rows": rows, "savings": savings, "zones": zones}
        outcome.finding = "; ".join(f"{k}: {v}" for k, v in zones.items())
    for name in (*APPROACHES, *COMBINED):
        shown = [
            round(
                float(
                    np.mean(
                        [
                            r["cost_per_1000"]
                            for r in rows
                            if r["approach"] == name and r["period"] == p
                        ]
                    )
                ),
                1,
            )
            for p in PERIODS
        ]
        print(name, shown)
    for k, v in savings.items():
        print(k, {p: (round(s["saving"], 3), np.round(s["range"], 3)) for p, s in v.items()})
    print(outcome.finding, flush=True)
