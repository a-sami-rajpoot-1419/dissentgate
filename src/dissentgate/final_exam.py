# ruff: noqa: E501 - the page is one text, and its lines are its paragraphs
"""The one-time exam: the frozen model on the sealed years of CardHistory-Fraud.

`practice` takes the same steps on the open year 2017 with the rehearsal model. `exam` opens the
sealed years, which the record of test looks allows once. The rules are in docs/DECISIONS.md.
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from dissentgate import history, signal_check
from dissentgate.baf import DataError
from dissentgate.final_model import LIVE, CardModel, decisions, one_at_a_time
from dissentgate.history import DAY, LATE, Floats, Ints, Marks, Payments, Small, minutes
from dissentgate.policy import Costs
from dissentgate.recorder import Registry, TestLooks
from dissentgate.signal_check import caught, draws, interval, spread

STAGE = "final-exam"


@dataclass(frozen=True)
class Paper:
    """One set of exam questions, and the only model that may answer them."""

    start: str
    stop: str
    folder: str
    fingerprint: str
    payments: int | None = None  # published counts, checked before anything is judged
    frauds: int | None = None


PAPERS = {
    "practice": Paper(
        "2017-01-01",
        "2018-01-01",
        "rehearse",
        "bd0d421b3c4e1065012e44afc5652454c5f846b34082c989dbef8c7dd0994f14",
    ),
    "exam": Paper(
        "2018-07-01",
        "2020-04-01",
        "train",
        "0b542fc3aea5e931cf4606a45ea91cdae3cd6b93acfedec2fdee6c2a383d546a",
        3_004_926,
        4_952,
    ),
}
TREES, NETWORK = 0.761, 0.850  # published fraud caught on the sealed years
BACK = 20  # earlier payments of a card whose suspicion the memory can use
TOP = 80_000  # payments kept for the ranges, about three times the alerts expected
PROBES, BLOCKED = (11, 12), 13
PUBLISHED = {  # from the benchmark's page: its best network and its trees
    "headline": (NETWORK, TREES),
    "without test payments": (0.753, 0.604),
    "with blocked-card attempts": (0.936, 0.907),
    "two false alarms per catch": (0.788, 0.682),
}
LATE_ANSWERS, NO_ANSWERS = "answers 30 days late", "no answers from the test years"
COLUMNS = [
    *("card", "user", "timestamp", "amount", "use_chip", "mcc", "merchant_id", "merchant_city"),
    *("merchant_state", "errors", "is_fraud", "scenario_id", "row_id", "split"),
]


def read(raw: Path, stop: str, codes: list[int]) -> tuple[Payments, int]:
    """All payments from 2012 up to `stop`, and how many the benchmark marks as test."""
    end = np.datetime64(stop)
    table = pq.read_table(
        history.raw_files(raw),
        columns=COLUMNS,
        filters=(pc.field("timestamp") >= pa.scalar(history.START.astype("datetime64[us]")))
        & (pc.field("timestamp") < pa.scalar(end.astype("datetime64[us]"))),
    )
    places = json.loads((raw / "city_geo.json").read_text())
    pay = replace(
        history.encode(table, places, end),
        trade=same_numbers(np.asarray(table["mcc"].to_numpy(), dtype=np.int64), codes),
    )
    return pay.sort()[0], int(pc.sum(pc.equal(table["split"].cast(pa.string()), "test")).as_py())


def same_numbers(mcc: Ints, codes: list[int]) -> Ints:
    """Shop types under the numbers the model learned. New types get numbers after the last one."""
    known = np.array(codes, dtype=np.int64)
    new = np.setdiff1d(mcc, known)
    at = np.minimum(np.searchsorted(known, mcc), len(known) - 1)
    return np.where(known[at] == mcc, at, len(known) + np.searchsorted(new, mcc))


def same_past(pay: Payments, prepared: Path) -> None:
    """The open years must be exactly those the model was made from."""
    old, _ = history.load(prepared)
    rows = np.flatnonzero(pay.minute < minutes(str(history.SEAL)))
    if len(rows) != len(old) or not all(
        np.array_equal(getattr(pay, name)[rows], getattr(old, name))
        for name in ("row", "card", "minute", "amount", "trade", "fraud")
    ):
        raise DataError("the open years differ from the prepared file")


def in_parts(work: Any, rows: Ints, size: int = 100_000) -> Floats:
    """Score many rows in small parts, side by side."""
    parts = [rows[i : i + size] for i in range(0, len(rows), size)]
    with ThreadPoolExecutor(4) as pool:
        return np.concatenate(list(pool.map(work, parts)))


def score(model: CardModel, pay: Payments, x: Small, judge: Marks) -> Floats:
    """The chance of fraud of every judged payment, as the live model works it out."""
    asked = judge.copy()
    for lag in range(1, BACK + 1):
        asked[:-lag] |= judge[lag:] & (pay.card[lag:] == pay.card[:-lag])
    suspicion, rows = np.full(len(pay), np.nan), np.flatnonzero(asked)
    suspicion[rows] = in_parts(lambda r: model.suspicion(x[r], pay.person[r]), rows)
    past = history.memory(pay, suspicion)
    return in_parts(lambda r: model.chance(np.column_stack([x[r], past[r]])), np.flatnonzero(judge))


def views(chance: Floats, y: Ints, pattern: Ints) -> dict[str, float]:
    """Fraud caught, the way the benchmark counts it."""
    counts = (y == 0) | np.isin(pattern, history.COUNTED)
    fewer = counts & ~((y == 1) & np.isin(pattern, PROBES))
    more = counts | (pattern == BLOCKED)
    return {
        "headline": caught(chance[counts], y[counts])[0],
        "without test payments": caught(chance[fewer], y[fewer])[0],
        "with blocked-card attempts": caught(chance[more], y[more])[0],
        "two false alarms per catch": caught(chance[counts], y[counts], ratio=2)[0],
    }


def level(band: list[float]) -> str:
    """The written rule: what may be said against the two published numbers."""
    if band[0] > NETWORK:
        return "clearly above the published network"
    if band[0] > TREES:
        return (
            "level with the published network, and clearly above the published trees"
            if band[1] >= NETWORK
            else "clearly above the published trees, clearly below the published network"
        )
    return (
        "not settled against the published trees"
        if band[1] > TREES
        else "clearly below the published trees"
    )


def measure(chance: Floats, now: Payments) -> dict[str, Any]:
    counts = signal_check.counted(now)
    p, y, person = chance[counts], now.fraud[counts], now.person[counts]
    share, line = caught(p, y)
    band = interval(spread([p], y, person, draws(person), TOP))
    months = (history.START + now.minute[counts].astype("timedelta64[m]")).astype("datetime64[M]")
    since = months.astype(np.int64)  # months since January 1970
    halves = np.array(
        [
            f"{1970 + n // 12}, {('first', 'second')[n % 12 // 6]} half"
            for n in range(since.max() + 1)
        ]
    )[since]
    pattern = now.pattern[counts]

    def part(marked: Marks) -> dict[str, float]:
        frauds = marked & (y == 1)
        return {"frauds": int(frauds.sum()), "caught": float((p[frauds] >= line).mean())}

    return {
        "caught": share,
        "range": band,
        "alerts": int((p >= line).sum()),
        "level": level(band),
        "views": views(chance, now.fraud, now.pattern),
        "at our prices": decisions(p, y),
        "by pattern": {
            history.PATTERNS[k]: part(pattern == k)
            for k in history.COUNTED
            if ((pattern == k) & (y == 1)).any()
        },
        "by half year": {
            str(h): part(halves == h) for h in np.unique(halves) if y[halves == h].any()
        },
    }


def run(
    registry: Registry,
    looks: TestLooks,
    prepared: Path,
    raw: Path,
    models: Path,
    scores: Path,
    step: str,
    approved_by: str = "",
) -> None:
    paper = PAPERS[step]
    model = CardModel.load(models / paper.folder, paper.fingerprint)
    plan = replace(
        signal_check.make_plan(
            STAGE,
            "The frozen model catches more than 76.1% of the fraud of the sealed years at five "
            "false alarms per catch, also without fraud answers from those years.",
            prepared,
            paper.payments or 0,
            {"step": step, "judge": [paper.start, paper.stop], "fingerprint": paper.fingerprint},
        ),
        split_id=f"cardhistory-{step}",
        is_sample=False,
    )
    if step == "exam":
        looks.open(
            dataset=history.NAME,
            sealed=True,
            approved_by=approved_by,
            reason="the one-time exam of the frozen card model",
            version=paper.fingerprint,
        )
    with registry.run(plan) as outcome:
        pay, marked = read(raw, paper.stop, model.trades)
        judge = pay.minute >= minutes(paper.start)
        now = pay.take(judge)
        counted = int(now.fraud[signal_check.counted(now)].sum())
        if step == "exam":
            same_past(pay, prepared)
        if paper.payments and (len(now), marked, counted) != (
            paper.payments,
            paper.payments,
            paper.frauds,
        ):
            raise DataError(f"unexpected exam: {len(now)}, {marked} and {counted} rows")
        x, names = history.facts(pay)
        if names != model.names:
            raise DataError("the facts are not the ones the model was trained on")
        chance = {LATE_ANSWERS: score(model, pay, x, judge)}
        rng, rows = np.random.default_rng(0), np.flatnonzero(judge)
        few = np.sort(rng.choice(len(rows), min(LIVE, len(rows)), replace=False))
        live = one_at_a_time(model, pay, x, rows[few], chance[LATE_ANSWERS][few])
        # The published models never get fraud answers from the test years, so ours is also judged
        # without them.
        x[:, names.index("confirmed fraud")] = history.before(
            pay.card, pay.minute, np.where(judge, 0, pay.fraud), 365 * DAY, LATE
        )
        chance[NO_ANSWERS] = score(model, pay, x, judge)
        scores.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(
            scores / f"{step}.npz",
            row=now.row,
            late=chance[LATE_ANSWERS],
            none=chance[NO_ANSWERS],
        )
        outcome.metrics = {
            "step": step,
            "fingerprint": paper.fingerprint,
            "payments": len(now),
            "frauds": counted,
            "people": len(np.unique(now.person)),
            "new people": int((now.person >= len(model.fold)).sum()),
            "payments at new shop types": int((now.trade >= len(model.trades)).sum()),
            "live": live,
            "results": {name: measure(p, now) for name, p in chance.items()},
        }
        strict = outcome.metrics["results"][NO_ANSWERS]
        outcome.finding = (
            f"{step}: {outcome.metrics['results'][LATE_ANSWERS]['caught']:.1%} caught with answers "
            f"30 days late, {strict['caught']:.1%} without; {strict['level']}."
        )
    print(json.dumps(outcome.metrics, indent=1), outcome.finding, flush=True)


def write_report(entries: list[dict[str, Any]]) -> str:
    """The page about the exam. It needs the completed exam, whatever its result."""
    done = {
        e["metrics"]["step"]: e["metrics"]
        for e in entries
        if e["stage"] == STAGE and e["status"] == "completed"
    }
    if "exam" not in done:
        raise ValueError("The exam has not been taken")
    m, practice = done["exam"], done.get("practice")
    ours, strict = m["results"][LATE_ANSWERS], m["results"][NO_ANSWERS]
    live, prices = m["live"], ours["at our prices"]

    def ranged(r: dict[str, Any]) -> str:
        return f"**{r['caught']:.1%}** | {r['range'][0]:.1%} to {r['range'][1]:.1%}"

    def table(name: str) -> str:
        return "\n".join(
            f"| {key} | {part['frauds']:,} | {part['caught']:.1%} | {strict[name][key]['caught']:.1%} |"
            for key, part in ours[name].items()
        )

    seen = "\n".join(
        f"| {name} | {value:.1%} | {strict['views'][name]:.1%} | {PUBLISHED[name][0]:.1%} | {PUBLISHED[name][1]:.1%} |"
        for name, value in ours["views"].items()
    )
    before = (
        f"The same steps on the open year 2017 gave {practice['results'][LATE_ANSWERS]['caught']:.1%} "
        f"and {practice['results'][NO_ANSWERS]['caught']:.1%}."
        if practice
        else ""
    )
    return f"""# The final exam

Generated by `dissentgate history-report`. Do not edit by hand.

**One test on {m["payments"]:,} simulated payments from July 2018 to March 2020, which no step of our work had used before. The model was frozen and the rules were written first. It cannot be repeated.**

## Result

Fraud caught at five false alarms per catch, among {m["frauds"]:,} frauds:

| | Caught | 95% range |
|---|---|---|
| Our model, fraud answers arriving 30 days late | {ranged(ours)} |
| Our model, no fraud answers from the test years | {ranged(strict)} |
| Published network, best of the benchmark | {NETWORK:.1%} | not published |
| Published boosted trees | {TREES:.1%} | not published |

**Verdict by the written rule: {strict["level"]}.**

The verdict uses the second line. The published models never get fraud answers from the test years, so only that line is a fair comparison. The first line is how the product is meant to work. {before}

## Other ways to count

These are the benchmark's own views.

| View | Answers 30 days late | No answers | Published network | Published trees |
|---|---|---|---|---|
{seen}

## By kind of fraud

| Kind | Frauds | Answers 30 days late | No answers |
|---|---|---|---|
{table("by pattern")}

## Does it get worse with time?

| Period | Frauds | Answers 30 days late | No answers |
|---|---|---|---|
{table("by half year")}

The model was never retrained during these 21 months. The last period holds January to March 2020 only. We did not measure why the share changes, and trying it with these years is no longer possible as a fresh test.

## At our prices

The model blocks a payment when its chance of fraud is {Costs().block_line:.1%} or more. This line was fixed before the exam. With answers 30 days late, and nobody asked:

| | |
|---|---|
| Payments blocked | {prices["blocked"]:.2%} |
| Fraud caught | {prices["caught"]:.1%} |
| False alarms per catch | {prices["false alarms per catch"]:.1f} |
| Payments where asking a person would be cheaper, if they are always right | {prices["worth asking"]:.2%} |
| Average chance given, against the real share of fraud | {prices["average chance"]:.3%} against {prices["real share of fraud"]:.3%} |

## Checks

- The model file is `{m["fingerprint"]}`, recorded before the exam.
- The number of payments and frauds matches the published counts.
- {live["payments"]} payments judged one at a time got the same chances as in the batch (largest difference {live["largest difference"]:.1g}). They took {live["typical ms"]:.0f} ms each, and under {live["slow ms (95 of 100 are faster)"]:.0f} ms for 95 of 100, on a laptop, without network or database.
- {m["payments at new shop types"]:,} payments were at a type of shop the model had never seen.

## Limits

- The payments and the fraud are simulated, and the fraud follows known recipes. This does not show that the model works at a real bank.
- The published numbers come from the benchmark's own page. We did not run those models on these years, and did not compare payment by payment. The ranges cover the choice of people in our test, not the luck in training their models or ours, so a small lead over the network should be read with care.
- Our model also sees three counts about the shop across all cards, and it learned from cards that the benchmark sets aside for validation. The published network reads one card at a time and did not train on those cards.
- This is one benchmark. The project's own aim calls it a real success only if the method also wins on data never used for development, which has not been tested.
- The same 2,000 people appear in training and in the exam, so new customers are not well tested.
- The published counts of fraud by kind were known to us before the exam.
"""
