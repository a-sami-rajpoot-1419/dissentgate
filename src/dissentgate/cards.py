"""IEEE-CIS card payments: check, split by time and encode. The owner downloads the file.

The competition rules forbid passing the data on. So nothing here prints or logs a row, and error
messages never quote a value from the file. Terms are listed in docs/data/cards.md.
"""

from __future__ import annotations

import hashlib
import os
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pacsv
import pyarrow.parquet as pq
from numpy.typing import NDArray

from dissentgate.baf import DataError
from dissentgate.recorder import TestLooks

PAGE = "https://www.kaggle.com/competitions/ieee-fraud-detection"
LICENCE = "Kaggle competition rules (non-commercial and academic research use, no redistribution)"
PAYMENTS, IDENTITY = "train_transaction.csv", "train_identity.csv"
KEY, LABEL, SECONDS, TIME = "TransactionID", "isFraud", "TransactionDT", "period"

DAY = 86_400
PERIOD_DAYS = 26  # the file covers 182 days, which gives seven equal periods
PERIODS = range(7)
# The same shape as the BAF split: period 5 is a gap, so late answers are known before the test.
SPLIT = {"train": (0, 1, 2), "tune": (3,), "calibrate": (4,), "test": (6,)}
SPLIT_ID = "cards-26days-012-3-4-gap5-6"
DEVELOPMENT = ("train", "tune", "calibrate")

# Numbers that are really names, such as a bank or an area.
CODES = ("card1", "card2", "card3", "card5", "addr1", "addr2", "id_13", "id_17", "id_19", "id_20")
COMMON = 0.05  # a value gets its own yes/no column if at least this share of training rows has it
SAME = 0.85  # of two V columns this alike, only the first is kept
SAMPLE = 50_000  # rows used to find columns that are alike

Floats = NDArray[np.float64]


@dataclass(frozen=True)
class Member:
    sha256: str
    size: int


@dataclass(frozen=True)
class Source:
    """What the files must be. Different files are refused."""

    members: dict[str, Member]
    rows: int

    @property
    def sha256(self) -> str:
        """One fingerprint for both files."""
        joined = "".join(self.members[name].sha256 for name in (PAYMENTS, IDENTITY))
        return hashlib.sha256(joined.encode()).hexdigest()


BASE = Source(
    {
        PAYMENTS: Member(
            "3a5c83ab6b3cc13dcabe5ffa9f522307fd5f7f7b6e6f6a60c32284ca6283d642", 683_351_067
        ),
        IDENTITY: Member(
            "b63c725d8377be90a995268d97f347c17d456b95db45807adcf9f59cd603c37c", 26_529_680
        ),
    },
    rows=590_540,
)


def check_file(path: Path, source: Source) -> None:
    """Raise unless the zip holds exactly the expected files."""
    try:
        with zipfile.ZipFile(path) as archive:
            for name, member in source.members.items():
                # Checked before unpacking, so an oversized file cannot fill memory.
                if archive.getinfo(name).file_size != member.size:
                    raise DataError(f"{name} does not have the expected size")
                with archive.open(name) as handle:
                    found = hashlib.sha256()
                    while block := handle.read(1 << 20):
                        found.update(block)
                if found.hexdigest() != member.sha256:
                    raise DataError(f"{name} does not match the recorded fingerprint")
    except (OSError, KeyError, zipfile.BadZipFile) as error:
        raise DataError(f"{path} is missing or damaged; download it from {PAGE}") from error


def _read_csv(archive: zipfile.ZipFile, name: str) -> pa.Table:
    try:
        with archive.open(name) as handle:
            return pacsv.read_csv(handle)
    except pa.ArrowInvalid:
        # The original message quotes the bad value, so it is not passed on.
        raise DataError(f"{name} could not be read as a table") from None


def check_table(table: pa.Table, rows: int) -> None:
    problems = []
    if table.num_rows != rows:
        problems.append(f"expected {rows} rows, found {table.num_rows}")
    if pc.count_distinct(table[KEY]).as_py() != table.num_rows:
        problems.append(f"{KEY} is not unique")
    if set(pc.unique(table[LABEL]).to_pylist()) != {0, 1}:
        problems.append(f"{LABEL} must hold both 0 and 1 and nothing else")
    if set(pc.unique(table[TIME]).to_pylist()) != set(PERIODS):
        problems.append(f"{SECONDS} must cover {len(PERIODS)} periods of {PERIOD_DAYS} days")
    if problems:
        raise DataError("; ".join(problems))


def prepare(raw: Path, prepared: Path, source: Source = BASE) -> None:
    """Check the raw files, join them in time order and save them once as Parquet."""
    check_file(raw, source)
    with zipfile.ZipFile(raw) as archive:
        payments, identity = _read_csv(archive, PAYMENTS), _read_csv(archive, IDENTITY)
    if missing := {KEY, LABEL, SECONDS} - set(payments.column_names):
        raise DataError(f"{PAYMENTS} lacks {sorted(missing)}")
    table = payments.join(identity, keys=KEY, join_type="left outer")
    # Joining changes the order, so it is set again. The key settles payments in the same second.
    table = table.sort_by([(SECONDS, "ascending"), (KEY, "ascending")])
    period = (table[SECONDS].to_numpy() - DAY) // (PERIOD_DAYS * DAY)
    table = table.append_column(TIME, pa.array(period.astype(np.int64)))
    check_table(table, source.rows)
    prepared.parent.mkdir(parents=True, exist_ok=True)
    partial = prepared.with_suffix(".partial")
    os.close(os.open(partial, os.O_CREAT | os.O_WRONLY, 0o600))  # only the owner may read it
    # The key grows with time, so a model could use it as a clock.
    kept = table.drop_columns([KEY]).combine_chunks()
    pq.write_table(kept.replace_schema_metadata({"source_sha256": source.sha256}), partial)
    partial.replace(prepared)


def _read(path: Path, periods: Sequence[str], source: Source) -> dict[str, pa.Table]:
    if not path.exists():
        raise DataError(f"{path} does not exist; run `dissentgate cards-prepare` first")
    if (pq.read_schema(path).metadata or {}).get(b"source_sha256") != source.sha256.encode():
        raise DataError(f"{path} was made from a different file; run `dissentgate cards-prepare`")
    return {
        name: pq.read_table(path, filters=[(TIME, "in", list(SPLIT[name]))]) for name in periods
    }


def load_development(path: Path, source: Source = BASE) -> dict[str, pa.Table]:
    """The training, tuning and calibration periods. Never the gap or the test period."""
    return _read(path, DEVELOPMENT, source)


def load_test(
    path: Path,
    looks: TestLooks,
    *,
    approved_by: str,
    reason: str,
    version: str,
    source: Source = BASE,
) -> pa.Table:
    """The test period. Uses up one of the three looks, even if reading then fails."""
    looks.open(
        dataset="ieee-cis", sealed=False, approved_by=approved_by, reason=reason, version=version
    )
    return _read(path, ("test",), source)["test"]


def load_everything(
    path: Path,
    looks: TestLooks,
    *,
    approved_by: str,
    reason: str,
    version: str,
    source: Source = BASE,
) -> dict[int, pa.Table]:
    """Every period, the gap and the test period included. Uses up one of the three looks."""
    looks.open(
        dataset="ieee-cis", sealed=False, approved_by=approved_by, reason=reason, version=version
    )
    _read(path, (), source)  # checks the file
    return {p: pq.read_table(path, filters=[(TIME, "=", p)]) for p in PERIODS}


def period_sizes(path: Path) -> dict[int, int]:
    """Rows per period, from the period column alone."""
    counts = pq.read_table(path, columns=[TIME])[TIME].value_counts().to_pylist()
    return {item["values"]: item["counts"] for item in sorted(counts, key=lambda i: i["values"])}


def text_columns(table: pa.Table) -> list[str]:
    return [f.name for f in table.schema if pa.types.is_string(f.type)]


def number_columns(table: pa.Table) -> list[str]:
    skip = {LABEL, SECONDS, TIME, *text_columns(table)}
    return [name for name in table.column_names if name not in skip]


def numbers(table: pa.Table, name: str) -> Floats:
    """One numeric column, with gaps as NaN."""
    column = table[name].cast(pa.float64())
    return np.array(column.to_numpy(zero_copy_only=False), dtype=np.float64)


def _soften(values: Floats) -> Floats:
    """Bring in long tails. Order is kept, so trees see no difference."""
    return np.asarray(np.sign(values) * np.log1p(np.abs(values)), dtype=np.float64)


def _different(train: pa.Table, names: Sequence[str]) -> set[str]:
    """V columns that are not near copies of an earlier V column."""
    if not names:
        return set()
    step = max(1, train.num_rows // SAMPLE)
    sample = train.take(pa.array(np.arange(0, train.num_rows, step)))
    # -1 stands for a gap here, so columns that are empty together also count as alike.
    x = np.column_stack([np.nan_to_num(_soften(numbers(sample, n)), nan=-1.0) for n in names])
    varied = x.std(axis=0) > 0
    alike = np.zeros((len(names), len(names)))
    alike[np.ix_(varied, varied)] = np.abs(np.corrcoef(x[:, varied], rowvar=False))
    kept: list[int] = []
    for i in range(len(names)):
        if not kept or alike[i, kept].max() <= SAME:
            kept.append(i)
    return {names[i] for i in kept}


@dataclass(frozen=True)
class Encoder:
    """Turns a table into numbers. Learned from training rows only."""

    numbers: tuple[str, ...]
    flags: tuple[str, ...]
    levels: dict[str, tuple[str | float, ...]]
    counts: dict[str, pa.Table]

    @classmethod
    def fit(cls, train: pa.Table) -> Encoder:
        columns = number_columns(train)
        kept = _different(train, [n for n in columns if n[0] == "V" and n[1:].isdigit()])
        used, flags, patterns = [], [], set()
        for name in columns:
            values = numbers(train, name)
            known = values[~np.isnan(values)]
            if (name[0] == "V" and name not in kept) or not len(known) or np.ptp(known) == 0:
                continue
            used.append(name)
            empty = np.isnan(values)
            # Many columns are empty for the same payments; one yes/no column covers them all.
            pattern = hashlib.sha256(np.packbits(empty).tobytes()).digest()
            if empty.any() and pattern not in patterns:
                patterns.add(pattern)
                flags.append(name)
        levels, counts = {}, {}
        for name in [*text_columns(train), *(c for c in CODES if c in used)]:
            found = train.group_by(name).aggregate([([], "count_all")]).drop_null()
            found = found.sort_by(name)
            counts[name] = found
            common = pc.greater_equal(found["count_all"], COMMON * train.num_rows)
            levels[name] = tuple(found[name].filter(common).to_pylist())
        return cls(tuple(used), tuple(flags), levels, counts)

    @property
    def names(self) -> list[str]:
        return [
            *self.numbers,
            *(f"{n} missing" for n in self.flags),
            *(f"{n}={v}" for n, values in self.levels.items() for v in values),
            *(f"{n} seen before" for n in self.counts),
            "hour",
            "hour sin",
            "hour cos",
        ]

    def transform(self, table: pa.Table) -> Floats:
        """One row per payment. A value never seen in training counts as seen zero times."""
        x = np.empty((table.num_rows, len(self.names)), dtype=np.float64)
        columns = iter(range(x.shape[1]))
        for name in self.numbers:
            values = numbers(table, name)
            x[:, next(columns)] = values if name in CODES else _soften(values)
        for name in self.flags:
            x[:, next(columns)] = np.isnan(numbers(table, name))
        for name, values_seen in self.levels.items():
            for value in values_seen:
                x[:, next(columns)] = pc.equal(table[name], value).fill_null(False).to_numpy()
        for name, found in self.counts.items():
            place = pc.index_in(table[name], value_set=found[name].combine_chunks())
            seen = np.append(found["count_all"].to_numpy(), 0)
            x[:, next(columns)] = np.log1p(seen[place.fill_null(len(found)).to_numpy()])
        hour = (table[SECONDS].to_numpy() % DAY) / 3600
        x[:, next(columns)] = hour
        x[:, next(columns)] = np.sin(hour * np.pi / 12)
        x[:, next(columns)] = np.cos(hour * np.pi / 12)
        return x
