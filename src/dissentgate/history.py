"""CardHistory-Fraud: check, seal the test years, and turn each card's past into facts.

The data is simulated (IBM's payments, Toloka's added fraud). Rows from the benchmark's test period
are dropped while reading, so no later step can see them. Every fact about a payment uses that
payment and earlier ones only. Fraud answers become known 30 days late, which is our assumption.
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, fields, replace
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
from numpy.typing import NDArray

from dissentgate.baf import DataError
from dissentgate.recorder import file_hash

Floats = NDArray[np.float64]
Small = NDArray[np.float32]
Numbers = NDArray[np.floating[Any]]
Ints = NDArray[np.int64]
Marks = NDArray[np.bool_]

NAME = "cardhistory-fraud"
VERSION = "71136b34bbb14fc7b6e96de86f3a8dc9c6d9ef2a"
PAGE = "https://huggingface.co/datasets/toloka/CardHistory-Fraud"
PLACES_SHA256 = "404f6346233c88e1502a16b4a9f96896486ce32af912a5ef370999054e7dddfd"
PARTS = (
    "eecefac7312485c04cbe0a967778b8565e66d66e03ce930aa2a820d93ab0bbc8",
    "403afe4a92ef663b1d57dbbf4a476838ab109b8d4684babd39817c101c28077a",
    "67944a75f458a723081004562bc7e4e0623bcc7d68514a3f65226f4a09787b0e",
    "2a89349b52ab7e3ba9c3228c5459682a653a58e8b00a37d0f83a38c938a18ae6",
    "a86d04e6d97dbf4d6f3609759a5bba2795757d28d33220dd1d5e8660f9831c1b",
    "20f3d7c9fda5ae823c2c08cb23e0411804f72fc50e2ba3637cce9dd3e40e7803",
    "1e848fe5736042c69bab1500ffd5ed6ea951dbdfc749f9793bd8dd374af430d8",
    "d0633d9767a8c99dfcd3a3a4adb00fd0e37e24e3eae91872de42c173ae3d24d0",
    "10bf4be5a4cd49c56dd7ec33dfd6c245cab21c2676923789c2a4d803763c88e5",
    "b2f8ea21a9163d57dd37e9125a85c4482502590222f75d3bba2666e13712be06",
    "cf875b81c9a19b9d15591bc94c6916f3bd5e0af243f461f41690bc9930aaf4b5",
    "d6b0959e8e3fe87aed0d0408cb7b8144f7cda18c8f1bed21eda2dbeba9d9f2a2",
    "66e5008354dc3ed6a7c95cbfc09f3beaf5c90b2ed773b03a685ba142eaf22b2e",
)

START, SEAL = np.datetime64("2012-01-01"), np.datetime64("2018-07-01")
HOUR, DAY = 60, 1440  # all times are minutes since START
SHOP = ("shop payments 24h", "shop tiny 24h", "shop refused 24h")
LATE = 30 * DAY  # assumption: a fraud is confirmed 30 days after the payment
WIDE = 10_000_000  # longer than the whole period, so windows never reach another card
MODES = ("Chip Transaction", "Swipe Transaction", "Online Transaction")
DECLINES = ("Bad", "Insufficient Balance", "Technical Glitch", "Card Blocked", "Do Not Honor")

# Fraud patterns that count in the benchmark. IBM's own fraud (1) is too easy, and attempts on a
# blocked card (13) are already stopped, so both are left out when judging.
COUNTED = (3, 4, 5, 8, 9, 10, 11, 12, 14)
TRIPS = (2, 6)
PATTERNS = {
    2: "honest trip abroad",
    3: "card-testing burst",
    4: "stolen card",
    5: "breached shop",
    6: "honest trip at home",
    7: "honest new subscription",
    8: "counterfeit card",
    9: "spread-out testing: purchase",
    10: "testing wave: purchase",
    11: "spread-out testing: test payment",
    12: "testing wave: test payment",
    14: "fraudulent subscription",
}


@dataclass(frozen=True)
class Payments:
    """Columns of equal length, sorted by card and then time."""

    card: Ints
    person: Ints
    minute: Ints
    amount: Floats
    mode: Ints
    trade: Ints  # kind of shop
    shop: Ints
    place: Ints
    abroad: Marks
    decline: Ints  # one bit for each entry of DECLINES
    lat: Floats
    lon: Floats
    fraud: Ints
    pattern: Ints
    row: Ints  # the benchmark's own row number

    def __len__(self) -> int:
        return len(self.card)

    def take(self, rows: Ints | Marks) -> Payments:
        return Payments(**{f.name: getattr(self, f.name)[rows] for f in fields(self)})

    def sort(self) -> tuple[Payments, Ints]:
        order = np.lexsort([self.minute, self.card])
        return self.take(order), order


def join(parts: list[Payments]) -> Payments:
    return Payments(
        **{f.name: np.concatenate([getattr(p, f.name) for p in parts]) for f in fields(Payments)}
    )


def minutes(day: str) -> int:
    return int((np.datetime64(day) - START) / np.timedelta64(1, "m"))


def encode(table: pa.Table, places: dict[str, list[float]], stop: np.datetime64 = SEAL) -> Payments:
    """Text to numbers. The benchmark's helper columns are kept only for judging."""
    when = table["timestamp"].to_numpy().astype("datetime64[m]")
    if len(when) and when.max() >= stop:
        raise DataError("rows from the sealed test period reached the loader")

    def text(name: str) -> pa.ChunkedArray:
        return pc.fill_null(table[name].cast(pa.string()), "")

    state = text("merchant_state")
    city = pc.binary_join_element_wise(text("merchant_city"), state, "|")
    names, place = np.unique(city.to_numpy(zero_copy_only=False).astype(str), return_inverse=True)
    spots = np.array([places.get(n, [np.nan, np.nan])[:2] for n in names], dtype=np.float64)
    mode = pc.index_in(text("use_chip"), value_set=pa.array(MODES))
    if mode.null_count:
        raise DataError("unknown way of paying")
    errors = text("errors")
    bits = sum(
        pc.match_substring(errors, text).to_numpy().astype(np.int64) << i
        for i, text in enumerate(DECLINES)
    )

    def whole(name: str) -> Ints:
        return np.asarray(table[name].to_numpy(), dtype=np.int64)

    return Payments(
        card=whole("card"),
        person=whole("user"),
        minute=((when - START) / np.timedelta64(1, "m")).astype(np.int64),
        amount=table["amount"].to_numpy().astype(np.float64),
        mode=np.asarray(mode.to_numpy(), dtype=np.int64),
        trade=np.unique(whole("mcc"), return_inverse=True)[1],
        shop=np.unique(whole("merchant_id"), return_inverse=True)[1],
        place=np.asarray(place, dtype=np.int64),
        abroad=pc.greater(pc.utf8_length(state), 2).to_numpy(),
        decline=np.asarray(bits, dtype=np.int64),
        lat=spots[place, 0],
        lon=spots[place, 1],
        fraud=whole("is_fraud"),
        pattern=whole("scenario_id"),
        row=whole("row_id"),
    )


def raw_files(raw: Path) -> list[Path]:
    """The benchmark's files, after checking every fingerprint."""
    files = [raw / f"part-{i:02d}.parquet" for i in range(len(PARTS))]
    for path, wanted in zip([*files, raw / "city_geo.json"], [*PARTS, PLACES_SHA256], strict=True):
        if not path.exists() or file_hash(path) != wanted:
            raise DataError(f"{path} is missing or not the expected version. Get it from {PAGE}")
    return files


def prepare(raw: Path, prepared: Path) -> None:
    """Check every fingerprint, drop the sealed period and the years before 2012, and save."""
    files = raw_files(raw)
    table = pq.read_table(
        files,
        filters=(pc.field("split") != "test")
        & (pc.field("timestamp") >= pa.scalar(START.astype("datetime64[us]")))
        & (pc.field("timestamp") < pa.scalar(SEAL.astype("datetime64[us]"))),
    )
    pay, order = encode(table, json.loads((raw / "city_geo.json").read_text())).sort()
    held_out = pc.equal(table["split"].cast(pa.string()), "validation").to_numpy()[order]
    columns = {f.name: getattr(pay, f.name) for f in fields(Payments)}
    prepared.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.table({**columns, "held_out": held_out}), prepared)


def load(prepared: Path) -> tuple[Payments, Marks]:
    """All development payments, and which ones are the benchmark's own validation set."""
    table = pq.read_table(prepared)
    pay = Payments(**{f.name: table[f.name].to_numpy() for f in fields(Payments)})
    if pay.minute.max() >= minutes(str(SEAL)):
        raise DataError("the prepared file holds rows from the sealed test period")
    return pay, table["held_out"].to_numpy()


def before(group: Ints, minute: Ints, value: Numbers, window: int, until: int = 0) -> Floats:
    """Sum of `value` over earlier rows of the group, from `window` to `until` minutes ago.

    Rows must be sorted by group and time. With `until` = 0 the sum ends just before this row.
    """
    dense = np.cumsum(np.r_[0, np.diff(group) != 0])
    key, total = dense * WIDE + minute, np.r_[0.0, np.cumsum(value, dtype=np.float64)]
    first = np.searchsorted(key, key - window)
    last = np.searchsorted(key, key - until, "right") if until else np.arange(len(key))
    return np.asarray(total[np.maximum(last, first)] - total[first], dtype=np.float64)


def earlier(card: Ints, thing: Ints) -> tuple[Ints, Ints]:
    """How often this card met this thing before, and the row where it last did (-1 if never)."""
    order = np.lexsort([np.arange(len(card)), thing, card])
    c, t = card[order], thing[order]
    new = np.r_[True, (c[1:] != c[:-1]) | (t[1:] != t[:-1])]
    start = np.maximum.accumulate(np.where(new, np.arange(len(c)), 0))
    count, last = np.empty(len(c), dtype=np.int64), np.empty(len(c), dtype=np.int64)
    count[order] = np.arange(len(c)) - start
    last[order] = np.where(new, -1, np.r_[-1, order[:-1]])
    return count, last


def last_where(card: Ints, marked: Marks) -> Ints:
    """The latest earlier row of the same card that is marked, or -1."""
    rows = np.maximum.accumulate(np.where(marked, np.arange(len(card)), -1))
    rows = np.r_[-1, rows[:-1]]
    return np.where((rows >= 0) & (card[rows] == card), rows, -1)


def pick(values: Numbers, rows: Ints) -> Floats:
    return np.where(rows >= 0, values[rows], np.nan)


def distance(lat: Numbers, lon: Numbers, lat2: Numbers, lon2: Numbers) -> Floats:
    """Kilometres between two places on the globe."""
    a, b, c, d = (np.radians(v) for v in (lat, lon, lat2, lon2))
    h = np.sin((c - a) / 2) ** 2 + np.cos(a) * np.cos(c) * np.sin((d - b) / 2) ** 2
    return np.asarray(12_742 * np.arcsin(np.sqrt(np.clip(h, 0, 1))), dtype=np.float64)


def homes(pay: Payments) -> Ints:
    """A row at the card's usual place: the most used one in the quarter before, or -1."""
    quarter = pay.minute // (90 * DAY)
    here = np.flatnonzero((pay.mode != 2) & ~np.isnan(pay.lat))
    if not len(here):
        return np.full(len(pay), -1, dtype=np.int64)
    keys = np.column_stack([pay.card[here], quarter[here], pay.place[here]])
    groups, first, count = np.unique(keys, axis=0, return_index=True, return_counts=True)
    order = np.lexsort([count, groups[:, 1], groups[:, 0]])
    g = groups[order]
    top = np.r_[(g[1:, 0] != g[:-1, 0]) | (g[1:, 1] != g[:-1, 1]), True]
    known, rows = g[top], here[first[order][top]]
    wanted = pay.card * 1000 + quarter
    at = np.searchsorted(known[:, 0] * 1000 + known[:, 1], wanted) - 1  # any earlier quarter
    return np.where((at >= 0) & (known[at, 0] == pay.card), rows[at], -1)


def facts(pay: Payments, block: int = 700_000) -> tuple[Small, list[str]]:
    """What a bank could know when each payment arrives. `trade` is the only plain code.

    Cards are handled in blocks, side by side, which keeps memory low.
    """
    starts = np.flatnonzero(np.r_[True, np.diff(pay.card) != 0])
    cuts = np.unique(starts[np.searchsorted(starts, np.arange(0, len(pay), block), "right") - 1])
    spans = [slice(a, b) for a, b in pairwise([*cuts.tolist(), len(pay)])]
    names = [*_own_facts(pay.take(np.arange(min(len(pay), 2))))[1], *SHOP]
    x = np.empty((len(pay), len(names)), dtype=np.float32)

    def fill(span: slice) -> None:
        x[span, : -len(SHOP)] = _own_facts(pay.take(np.arange(span.start, span.stop)))[0]

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(fill, spans))
    order = np.lexsort([pay.minute, pay.shop])  # what the bank sees at this shop, on all its cards
    shop, now = pay.shop[order], pay.minute[order]
    marks = (np.ones(len(pay), dtype=bool), _tiny(pay), pay.decline > 0)
    for i, marked in enumerate(marks, start=len(names) - len(SHOP)):
        x[order, i] = before(shop, now, marked[order] * 1.0, DAY)
    return x, names


def _tiny(pay: Payments) -> Marks:
    return np.asarray((pay.amount > 0) & (pay.amount <= 5))


def _own_facts(pay: Payments) -> tuple[Small, list[str]]:
    card, now, n = pay.card, pay.minute, len(pay)
    size, online = np.log1p(np.abs(pay.amount)), pay.mode == 2
    tiny = _tiny(pay)
    refused = pay.decline > 0
    stopped = pay.decline >= 8  # the bank had already blocked the card
    here = ~online & ~np.isnan(pay.lat)
    previous = last_where(card, np.ones(n, dtype=bool))
    spot, home = last_where(card, here), homes(pay)
    f: dict[str, NDArray[np.generic]] = {
        "trade": pay.trade,
        "amount": pay.amount,
        "size": size,
        "mode": pay.mode,
        "abroad": pay.abroad,
        "hour": (now % DAY) / HOUR,
        "weekday": (now // DAY) % 7,
        **{f"error: {name}": (pay.decline >> i) & 1 for i, name in enumerate(DECLINES)},
    }
    f["minutes since last"] = now - pick(now.astype(np.float64), previous)
    f["last size"], f["last mode"] = pick(size, previous), pick(pay.mode * 1.0, previous)
    f["last refused"] = pick(refused * 1.0, previous)
    f["same amount as last"] = pick(pay.amount, previous) == pay.amount
    since = now - pick(now.astype(np.float64), spot)
    away = distance(pay.lat, pay.lon, pick(pay.lat, spot), pick(pay.lon, spot))
    f["minutes since last in person"], f["km from last in person"] = since, away
    f["km per hour"] = away / np.maximum(since / HOUR, 0.25)
    f["km from home"] = distance(pay.lat, pay.lon, pick(pay.lat, home), pick(pay.lon, home))
    f["last km from home"] = pick(f["km from home"].astype(np.float64), previous)
    ones = np.ones(n)
    for name, value, windows in (
        ("payments", ones, (HOUR, DAY, 7 * DAY, 30 * DAY)),
        ("spent", np.maximum(pay.amount, 0), (DAY, 7 * DAY)),
        ("tiny", tiny * 1.0, (HOUR, DAY, 3 * DAY, 30 * DAY)),
        ("refused", refused * 1.0, (HOUR, DAY, 7 * DAY)),
        ("already blocked", stopped * 1.0, (DAY, 30 * DAY)),
        ("online", online * 1.0, (DAY, 30 * DAY)),
        ("swiped", (pay.mode == 1) * 1.0, (3 * DAY, 60 * DAY)),
        ("chip", (pay.mode == 0) * 1.0, (3 * DAY, 60 * DAY)),
        ("far from home", (np.nan_to_num(f["km from home"]) > 100) * 1.0, (DAY, 7 * DAY)),
    ):
        for w in windows:
            f[f"{name} {w // HOUR}h"] = before(card, now, value, w)
    many = np.maximum(before(card, now, ones, 90 * DAY), 1)
    mean = before(card, now, size, 90 * DAY) / many
    spread = np.sqrt(np.maximum(before(card, now, size**2, 90 * DAY) / many - mean**2, 0.01))
    f["usual size"], f["size against usual"] = mean, (size - mean) / spread
    for name, thing in (("shop", pay.shop), ("trade", pay.trade), ("place", pay.place)):
        count, last = earlier(card, thing)
        f[f"{name} seen"] = count
        f[f"days since {name}"] = (now - pick(now.astype(np.float64), last)) / DAY
        if name == "shop":
            f["change at shop"] = size - pick(size, last)
    f["confirmed fraud"] = before(card, now, pay.fraud * 1.0, 365 * DAY, LATE)
    return np.column_stack([np.asarray(v, dtype=np.float32) for v in f.values()]), list(f)


def memory(pay: Payments, suspicion: Floats) -> Small:
    """How suspicious this card's earlier payments looked, over a day and a week, and the last."""
    day, week = np.full(len(pay), np.nan), np.full(len(pay), np.nan)
    for lag in range(1, 21):
        if lag >= len(pay):
            break
        age = pay.minute[lag:] - pay.minute[:-lag]
        same, old = pay.card[lag:] == pay.card[:-lag], suspicion[:-lag]
        for highest, window in ((day, DAY), (week, 7 * DAY)):
            highest[lag:] = np.fmax(highest[lag:], np.where(same & (age <= window), old, np.nan))
    last = pick(suspicion, last_where(pay.card, np.ones(len(pay), dtype=bool)))
    return np.column_stack([day, week, last]).astype(np.float32)


def hide_answers(pay: Payments) -> Payments:
    return replace(pay, fraud=np.zeros_like(pay.fraud))
