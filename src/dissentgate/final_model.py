# ruff: noqa: E501 - the page is one text, and its lines are its paragraphs
"""The final model: boosted trees with card memory, saved so that one payment can be judged alone.

Three first trees give each payment a suspicion. Five second trees see the payment, the card's past
and the suspicion of its earlier payments. A person's cards are always asked with the first trees
that never saw that person. The test runs joined the five by place in a queue, which a single
payment does not have, so here their log-odds are averaged. The rules are in docs/DECISIONS.md.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
from threadpoolctl import threadpool_limits

from dissentgate import history, ideas, signal_check
from dissentgate.baf import DataError
from dissentgate.history import Floats, Ints, Payments, Small, minutes
from dissentgate.models import (
    Arrays,
    BundleError,
    _sigmoid,
    check_trees,
    flatten_trees,
    tree_totals,
)
from dissentgate.policy import Costs
from dissentgate.recorder import Registry, file_hash
from dissentgate.signal_check import SEEDS, caught, draws, interval, spread

STAGE = "final-model"
FILES = ("trees.npz", "about.json")
ENDS = {  # step: end of the training answers, start and end of the payments it is checked on
    "rehearse": ("2016-12-01", "2017-01-01", "2018-01-01"),
    "train": ("2018-06-01", "2018-06-01", "2018-07-01"),
}
QUEUE = 0.8904  # share caught by the same trees joined in a queue, from the final try
MARGIN = 0.01  # the final recipe may catch at most this much less
CHECKED = 20_000  # payments on which the saved file is compared with the training library
LIVE = 400  # payments that are judged one at a time


def block_line() -> float:
    """Blocking is cheaper than approving once fraud is at least this likely."""
    cost = Costs()
    return cost.wrong_block / (cost.wrong_block + cost.missed_fraud)


@dataclass(frozen=True)
class CardModel:
    first: list[Arrays]
    second: list[Arrays]
    fold: Ints  # for each known person, the first trees that never saw them
    names: list[str]
    trades: list[int]  # the shop-type code behind each number the trees know

    def suspicion(self, x: Small, person: Ints) -> Floats:
        """First look. A new person was seen by none of the trees, so any of them will do."""
        known = person < len(self.fold)
        fold = np.where(known, self.fold[np.where(known, person, 0)], person % ideas.FOLDS)
        result = np.empty(len(x))
        for k, trees in enumerate(self.first):
            asked = fold == k
            result[asked] = _sigmoid(tree_totals(trees, x[asked]))
        return result

    def chance(self, full: Small) -> Floats:
        """Chance of fraud, from facts and memory."""
        return _sigmoid(np.stack([tree_totals(trees, full) for trees in self.second]).mean(axis=0))

    def judge(self, card: Payments, shop: Small, earlier: Floats) -> tuple[float, float]:
        """Judge the last payment of one card. Returns the chance of fraud and its suspicion.

        `card` holds the card's payments up to now, `shop` the three facts about the shop's last
        day, and `earlier` the suspicion of every payment before this one.
        """
        x, names = history.facts(card)
        if names != self.names:
            raise BundleError("the facts are not the ones the model was trained on")
        now = x[-1:].copy()
        now[0, -len(history.SHOP) :] = shop
        past = history.memory(card, np.r_[earlier, np.nan])[-1:]
        chance = self.chance(np.column_stack([now, past]))
        return float(chance[0]), float(self.suspicion(now, card.person[-1:])[0])

    def save(self, folder: Path) -> str:
        """Write plain numbers and return the fingerprint needed to load them."""
        folder.mkdir(parents=True, exist_ok=True)
        arrays = {
            f"{part}{i}/{name}": value
            for part, models in (("first", self.first), ("second", self.second))
            for i, model in enumerate(models)
            for name, value in model.items()
        }
        np.savez_compressed(folder / FILES[0], fold=self.fold, **arrays)  # type: ignore[arg-type]
        about = {"names": self.names, "trades": self.trades}
        (folder / FILES[1]).write_text(json.dumps(about, indent=1))
        return fingerprint(folder)

    @classmethod
    def load(cls, folder: Path, expected: str) -> CardModel:
        """Load the files only if they are exactly the recorded ones."""
        if fingerprint(folder) != expected:
            raise BundleError(f"{folder}: files do not match the recorded fingerprint")
        about = json.loads((folder / FILES[1]).read_text())
        with np.load(folder / FILES[0], allow_pickle=False) as stored:
            arrays = {name: stored[name] for name in stored.files}
        width = {"first": len(about["names"]), "second": len(about["names"]) + 3}
        parts: dict[str, list[Arrays]] = {}
        for part, count in (("first", ideas.FOLDS), ("second", len(SEEDS))):
            parts[part] = []
            for i in range(count):
                start = f"{part}{i}/"
                model = {k.removeprefix(start): v for k, v in arrays.items() if k.startswith(start)}
                check_trees({**model, "fill": np.zeros(width[part])})
                parts[part].append(model)
        return cls(parts["first"], parts["second"], arrays["fold"], **about)


def fingerprint(folder: Path) -> str:
    missing = [name for name in FILES if not (folder / name).is_file()]
    if missing:
        raise BundleError(f"{folder}: missing {', '.join(missing)}")
    return hashlib.sha256("".join(file_hash(folder / name) for name in FILES).encode()).hexdigest()


def trade_codes(raw: Path, pay: Payments) -> list[int]:
    """The real shop-type codes behind the numbers in the prepared file, checked by counting.

    The sealed test period is left out while reading, exactly as when the file was prepared.
    """
    codes = pq.read_table(
        [raw / f"part-{i:02d}.parquet" for i in range(len(history.PARTS))],
        columns=["mcc"],
        filters=(pc.field("split") != "test")
        & (pc.field("timestamp") >= pa.scalar(history.START.astype("datetime64[us]")))
        & (pc.field("timestamp") < pa.scalar(history.SEAL.astype("datetime64[us]"))),
    )["mcc"].to_numpy()
    values, count = np.unique(codes.astype(np.int64), return_counts=True)
    if not np.array_equal(count, np.bincount(pay.trade)):
        raise DataError("the shop types of the raw and the prepared file do not match")
    return [int(v) for v in values]


def decisions(p: Floats, y: Ints) -> dict[str, float]:
    """What the agreed prices would do with these chances, if nobody is ever asked."""
    block, cost = p >= block_line(), Costs()
    return {
        "blocked": float(block.mean()),
        "caught": float(block[y == 1].mean()),
        "false alarms per catch": float(
            (block & (y == 0)).sum() / max((block & (y == 1)).sum(), 1)
        ),
        "worth asking": float(
            (np.minimum(p * cost.missed_fraud, (1 - p) * cost.wrong_block) > cost.review).mean()
        ),
        "average chance": float(p.mean()),
        "real share of fraud": float(y.mean()),
    }


def one_at_a_time(
    model: CardModel, pay: Payments, x: Small, rows: Ints, batch: Floats
) -> dict[str, float]:
    """Judge payments as a live system would, and compare with the scores made all at once."""
    apart, spent = [], []
    for row, wanted in zip(rows.tolist(), batch.tolist(), strict=True):
        first = int(np.searchsorted(pay.card, pay.card[row]))
        card = pay.take(np.arange(first, row + 1))
        # Fraud answers younger than 30 days are not known yet, and this payment's never is.
        card = replace(
            card, fraud=np.where(card.minute[-1] - card.minute < history.LATE, 0, card.fraud)
        )
        earlier = np.full(row - first, np.nan)
        near = np.arange(max(first, row - 20), row)
        earlier[near - first] = model.suspicion(x[near], pay.person[near])
        began = time.perf_counter()
        chance, _ = model.judge(card, x[row, -len(history.SHOP) :], earlier)
        spent.append(1000 * (time.perf_counter() - began))
        apart.append(abs(chance - wanted))
    return {
        "payments": len(rows),
        "largest difference": float(max(apart)),
        "typical ms": float(np.median(spent)),
        "slow ms (95 of 100 are faster)": float(np.percentile(spent, 95)),
    }


def run(registry: Registry, prepared: Path, raw: Path, folder: Path, step: str) -> None:
    end, start, stop = ENDS[step]
    pay, _ = history.load(prepared)
    codes = trade_codes(raw, pay)
    pay = pay.take(pay.minute < minutes(stop))
    judge = pay.minute >= minutes(start)
    plan = signal_check.make_plan(
        STAGE,
        "Averaging the log-odds of the five trees is as good as joining them in a queue, and the "
        "saved file gives the same answers one payment at a time.",
        prepared,
        int(judge.sum()),
        {"step": step, "train": ["2014-01-01", end], "judge": [start, stop], "margin": MARGIN},
    )
    with registry.run(plan) as outcome:
        fitted: list[Any] = []
        case, full = signal_check.whole_case(pay, judge, end, fitted)
        told, answers = full[case.train], pay.fraud[case.train]
        second = [ideas.trees(told, answers, case.weight[case.train], seed) for seed in SEEDS]
        made = CardModel(
            [flatten_trees(m) for m in fitted],
            [flatten_trees(m) for m in second],
            case.fold_of_person,
            case.names,
            codes,
        )
        mark = made.save(folder / step)
        saved = CardModel.load(folder / step, mark)
        judged = judge & signal_check.counted(pay)
        asked, y = full[judged], pay.fraud[judged]
        with threadpool_limits(ideas.THREADS):
            chance = _sigmoid(np.mean([m.decision_function(asked) for m in second], axis=0))
        rng, rows = np.random.default_rng(0), np.flatnonzero(judged)
        frauds, honest = np.flatnonzero(y == 1), np.flatnonzero(y == 0)
        some = np.r_[
            rng.permutation(frauds)[: CHECKED // 2], rng.permutation(honest)[: CHECKED // 2]
        ]
        few = np.r_[rng.permutation(frauds)[: LIVE // 2], rng.permutation(honest)[: LIVE // 2]]
        band = interval(spread([chance], y, pay.person[judged], draws(pay.person[judged])))
        outcome.metrics = {
            "step": step,
            "fingerprint": mark,
            "megabytes": sum((folder / step / f).stat().st_size for f in FILES) / 1e6,
            "training rows": int(case.train.sum()),
            "training frauds": int(answers.sum()),
            "judged frauds": int(y.sum()),
            "caught": caught(chance, y)[0],
            "range": band,
            "at our prices": decisions(chance, y),
            "file against library": float(np.abs(saved.chance(asked[some]) - chance[some]).max()),
            "live": one_at_a_time(saved, pay, case.x, rows[few], chance[few]),
        }
        outcome.metrics["sound"] = sound(outcome.metrics)
        outcome.finding = (
            f"The final recipe catches {outcome.metrics['caught']:.1%} at five false alarms per "
            f"catch; checks {'passed' if outcome.metrics['sound'] else 'FAILED'}."
        )
    print(json.dumps(outcome.metrics, indent=1), outcome.finding, flush=True)


def sound(m: dict[str, Any]) -> bool:
    """The written rule. How much is caught counts only in the rehearsal, which has enough fraud."""
    same = m["file against library"] < 1e-6 and m["live"]["largest difference"] < 1e-6
    return bool(same and (m["step"] != "rehearse" or m["caught"] >= QUEUE - MARGIN))


def write_report(entries: list[dict[str, Any]]) -> str:
    done = {
        e["metrics"]["step"]: e["metrics"]
        for e in entries
        if e["stage"] == STAGE and e["status"] == "completed"
    }
    if set(done) != set(ENDS):
        raise ValueError("The final model needs a rehearsal and a training run")
    r, t = done["rehearse"], done["train"]
    prices, live = r["at our prices"], t["live"]
    both = "Both runs passed every check." if r["sound"] and t["sound"] else "**A check FAILED.**"
    return f"""# The final model

Generated by `dissentgate history-report`. Do not edit by hand.

**Development test on simulated payments. The one-time test on the sealed years came later: see the [final exam](final-exam.md).**

## What it is

Boosted trees with card memory. Three first trees rate how suspicious each payment looks. Five second trees see the payment, the card's past and those earlier suspicions. Their log-odds are averaged into one chance of fraud.

It learned from {t["training frauds"]:,} frauds and a tenth of the honest payments, {t["training rows"]:,} rows in all, from January 2014 to May 2018. The file holds plain numbers only and takes {t["megabytes"]:.1f} MB. It loads only if its fingerprint is `{t["fingerprint"]}`.

## Does the recipe work?

The final model has learned from almost all open data, so little is left to judge it on. We therefore **rehearsed** the same recipe: trained to November 2016 and judged on {r["judged frauds"]:,} frauds of 2017.

| Rehearsal on 2017 | |
|---|---|
| Fraud caught at five false alarms per catch | **{r["caught"]:.1%}** (95% range {r["range"][0]:.1%} to {r["range"][1]:.1%}) |
| The same trees joined in a queue, from the [final try](final-try.md) | {QUEUE:.1%} |

{both} The rule allowed at most {100 * MARGIN:.0f} point less than the queue.

The final model itself caught {t["caught"]:.1%} of only {t["judged frauds"]} frauds in June 2018 (range {t["range"][0]:.1%} to {t["range"][1]:.1%}). That is a sign of life, not a result.

## At our prices

A payment is blocked when its chance of fraud is {block_line():.1%} or more, because blocking is then cheaper than approving. In the rehearsal, with nobody asked:

| | |
|---|---|
| Payments blocked | {prices["blocked"]:.2%} |
| Fraud caught | {prices["caught"]:.1%} |
| False alarms per catch | {prices["false alarms per catch"]:.1f} |
| Payments where asking a person would be cheaper, if they are always right | {prices["worth asking"]:.2%} |
| Average chance given, against the real share of fraud | {prices["average chance"]:.3%} against {prices["real share of fraud"]:.3%} |

The two kinds of fraud that the benchmark leaves out are not counted here, but the model learned from them. That may explain part of the gap in the last row.

## Is the saved file the tested model?

- The file's scores differ from the training library's by at most {t["file against library"]:.0e}.
- {live["payments"]} payments were judged one at a time, from the card's own past and without answers younger than 30 days. The largest difference from the batch scores is {live["largest difference"]:.0e}.
- **Speed:** {live["typical ms"]:.0f} ms for a typical payment, and under {live["slow ms (95 of 100 are faster)"]:.0f} ms for 95 of 100, on a laptop. This includes working out the facts, and leaves out the network and the database.

## Limits

- The payments, the fraud and the 30-day delay are simulated. This model must not decide about real people.
- 2017 was already used to judge earlier ideas, so the rehearsal is not a fresh exam.
- The model needs the card's whole past, three counts about the shop's last day, and its own earlier suspicions.
- The data has the same 2,000 people throughout, so new customers are not well tested.
"""
