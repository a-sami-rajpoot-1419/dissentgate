"""Bank Account Fraud (BAF) base data: download, check, split by month and encode.

Test months are only readable through `load_test`, which records the look first.
Source and terms are listed in docs/data/baf.md.
"""

from __future__ import annotations

import hashlib
import shutil
import urllib.request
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

from dissentgate.recorder import TestLooks

URL = (
    "https://www.kaggle.com/api/v1/datasets/download/"
    "sgpjesus/bank-account-fraud-dataset-neurips-2022/Base.csv"
)
PAGE = "https://www.kaggle.com/datasets/sgpjesus/bank-account-fraud-dataset-neurips-2022"
LICENCE = "CC BY-NC-SA 4.0 (credit the authors, non-commercial, share adapted data alike)"
MEMBER = "Base.csv"
LABEL, TIME = "fraud_bool", "month"
MONTHS = range(8)

# Month 5 is left out, so answers up to a month late are known before the first test month.
SPLIT = {"train": (0, 1, 2), "tune": (3,), "calibrate": (4,), "test": (6, 7)}
SPLIT_ID = "baf-months-012-3-4-gap5-67"
DEVELOPMENT = ("train", "tune", "calibrate")

CATEGORIES = ("payment_type", "employment_status", "housing_status", "source", "device_os")
# Left out of the models by the owner's decision. Kept in the data to check for unfair results.
SENSITIVE = ("customer_age", "income", "employment_status")
# The authors' datasheet uses negative values for "missing" in these columns.
MISSING_IF_NEGATIVE = (
    "prev_address_months_count",
    "current_address_months_count",
    "intended_balcon_amount",
    "bank_months_count",
    "session_length_in_minutes",
    "device_distinct_emails_8w",
)
NUMBERS = (
    "income",
    "name_email_similarity",
    "prev_address_months_count",
    "current_address_months_count",
    "customer_age",
    "days_since_request",
    "intended_balcon_amount",
    "zip_count_4w",
    "velocity_6h",
    "velocity_24h",
    "velocity_4w",
    "bank_branch_count_8w",
    "date_of_birth_distinct_emails_4w",
    "credit_risk_score",
    "email_is_free",
    "phone_home_valid",
    "phone_mobile_valid",
    "bank_months_count",
    "has_other_cards",
    "proposed_credit_limit",
    "foreign_request",
    "session_length_in_minutes",
    "keep_alive_session",
    "device_distinct_emails_8w",
    "device_fraud_count",
)

Floats = NDArray[np.float64]
Ints = NDArray[np.int64]


class DataError(RuntimeError):
    """The data is missing, altered or not what we expect."""


@dataclass(frozen=True)
class Source:
    """What the file must be. A different file is refused."""

    sha256: str
    size: int
    rows: int


BASE = Source(
    sha256="7bf10a37ce07e72e14c1b09e5efee3d27261baff4facc7da767b0474dcf9b809",
    size=213_427_735,
    rows=1_000_000,
)


def download(target: Path) -> None:
    """Fetch the zip file. The caller must already have accepted the licence."""
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".partial")
    # URL is a fixed https address above, never input, so file:// cannot be reached.
    # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
    with urllib.request.urlopen(URL, timeout=60) as reply, partial.open("wb") as out:  # nosec B310
        shutil.copyfileobj(reply, out)
    partial.replace(target)


def check_file(path: Path, source: Source) -> None:
    """Raise unless the zip holds exactly the expected CSV."""
    try:
        with zipfile.ZipFile(path) as archive:
            # Checked before unpacking, so an oversized file cannot fill memory.
            if archive.getinfo(MEMBER).file_size != source.size:
                raise DataError(f"{MEMBER} does not have the expected size")
            with archive.open(MEMBER) as handle:
                found = hashlib.sha256()
                while block := handle.read(1 << 20):
                    found.update(block)
    except (OSError, KeyError, zipfile.BadZipFile) as error:
        raise DataError(f"{path} is missing or damaged; download it again") from error
    if found.hexdigest() != source.sha256:
        raise DataError(f"{MEMBER} does not match the recorded fingerprint")


def check_table(table: pa.Table, rows: int) -> None:
    """Raise with every problem found, so one run shows them all."""
    problems = []
    if table.num_rows != rows:
        problems.append(f"expected {rows} rows, found {table.num_rows}")
    problems += [
        f"{name} has empty values" for name in table.column_names if table[name].null_count
    ]
    if set(pc.unique(table[LABEL]).to_pylist()) != {0, 1}:
        problems.append(f"{LABEL} must hold both 0 and 1 and nothing else")
    if set(pc.unique(table[TIME]).to_pylist()) != set(MONTHS):
        problems.append(f"{TIME} must cover months {MONTHS.start} to {MONTHS.stop - 1}")
    problems += [
        f"{name} has values that are not finite"
        for name in NUMBERS
        if not pc.all(pc.is_finite(table[name])).as_py()
    ]
    if problems:
        raise DataError("; ".join(problems))


def prepare(raw: Path, prepared: Path, source: Source = BASE) -> None:
    """Check the raw file and save it once as Parquet."""
    check_file(raw, source)
    types = {
        LABEL: pa.int64(),
        TIME: pa.int64(),
        **dict.fromkeys(NUMBERS, pa.float64()),
        **dict.fromkeys(CATEGORIES, pa.string()),
    }
    with zipfile.ZipFile(raw) as archive, archive.open(MEMBER) as handle:
        try:
            table = pacsv.read_csv(handle, convert_options=pacsv.ConvertOptions(column_types=types))
        except pa.ArrowInvalid as error:
            raise DataError(f"{MEMBER} could not be read: {error}") from error
    if set(table.column_names) != set(types):
        raise DataError(f"unexpected columns: {sorted(set(table.column_names) ^ set(types))}")
    check_table(table, source.rows)
    prepared.parent.mkdir(parents=True, exist_ok=True)
    partial = prepared.with_suffix(".partial")
    pq.write_table(table.replace_schema_metadata({"source_sha256": source.sha256}), partial)
    partial.replace(prepared)


def _read(path: Path, periods: Sequence[str], source: Source) -> dict[str, pa.Table]:
    if not path.exists():
        raise DataError(f"{path} does not exist; run `dissentgate baf-prepare` first")
    if (pq.read_schema(path).metadata or {}).get(b"source_sha256") != source.sha256.encode():
        raise DataError(f"{path} was made from a different file; run `dissentgate baf-prepare`")
    # Filtering while reading keeps the other months out of memory entirely.
    return {
        name: pq.read_table(path, filters=[(TIME, "in", list(SPLIT[name]))]) for name in periods
    }


def load_development(path: Path, source: Source = BASE) -> dict[str, pa.Table]:
    """The training, tuning and calibration months. Never the gap or the test months."""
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
    """The test months. Uses up one of the project's three looks, even if reading then fails."""
    looks.open(
        dataset="baf-base", sealed=False, approved_by=approved_by, reason=reason, version=version
    )
    return _read(path, ("test",), source)["test"]


def month_sizes(path: Path) -> dict[int, int]:
    """Rows per month, from the month column alone. Reveals nothing about test answers."""
    counts = pq.read_table(path, columns=[TIME])[TIME].value_counts().to_pylist()
    return {item["values"]: item["counts"] for item in sorted(counts, key=lambda i: i["values"])}


def labels(table: pa.Table) -> Ints:
    return np.asarray(table[LABEL].to_numpy(), dtype=np.int64)


def numbers(table: pa.Table, name: str) -> Floats:
    """One numeric column, with the authors' negative "missing" codes turned into NaN."""
    values = np.array(table[name].to_numpy(), dtype=np.float64)
    if name in MISSING_IF_NEGATIVE:
        values[values < 0] = np.nan
    return values


@dataclass(frozen=True)
class Encoder:
    """Turns a table into numbers. Learned from training months only."""

    numbers: tuple[str, ...]
    flags: tuple[str, ...]
    levels: dict[str, tuple[str, ...]]

    @classmethod
    def fit(cls, train: pa.Table, leave_out: Sequence[str] = SENSITIVE) -> Encoder:
        """Each column with missing values also gets a yes/no column saying it was missing."""
        kept = [n for n in NUMBERS if n not in leave_out]
        varied = tuple(n for n in kept if len(np.unique(numbers(train, n))) > 1)
        return cls(
            varied,
            tuple(n for n in varied if np.isnan(numbers(train, n)).any()),
            {
                n: tuple(sorted(pc.unique(train[n]).to_pylist()))
                for n in CATEGORIES
                if n not in leave_out
            },
        )

    @property
    def names(self) -> list[str]:
        return [
            *self.numbers,
            *(f"{n} missing" for n in self.flags),
            *(f"{n}={v}" for n, values in self.levels.items() for v in values),
        ]

    def transform(self, table: pa.Table) -> Floats:
        """One row per case. A category never seen in training becomes all zeros."""
        columns = [numbers(table, name) for name in self.numbers]
        columns += [np.isnan(numbers(table, name)).astype(np.float64) for name in self.flags]
        for name, values in self.levels.items():
            columns += [
                pc.equal(table[name], value).to_numpy().astype(np.float64) for value in values
            ]
        return np.column_stack(columns)
