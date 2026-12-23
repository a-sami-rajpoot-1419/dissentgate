"""The BAF loader, tested on a small made-up file with the same columns."""

import csv
import hashlib
import io
import zipfile
from pathlib import Path

import numpy as np
import pytest

from dissentgate import baf
from dissentgate.baf_report import shift, strength, write_report
from dissentgate.recorder import RecordError, TestLooks

COLUMNS = [baf.LABEL, *baf.NUMBERS, *baf.CATEGORIES, baf.TIME]
ROWS = 1600


def make_rows() -> list[dict[str, object]]:
    rng = np.random.default_rng(0)
    rows = []
    for i in range(ROWS):
        month = i % 8
        row: dict[str, object] = {name: float(rng.integers(0, 50)) for name in baf.NUMBERS}
        row.update(dict.fromkeys(baf.CATEGORIES, "AB"[int(rng.integers(2))]))
        row.update({baf.TIME: month, baf.LABEL: int(rng.random() < 0.2), "device_fraud_count": 0})
        rows.append(row)
    rows[0]["bank_months_count"] = -1  # month 0, a missing value
    rows[0]["credit_risk_score"] = -20  # month 0, a real negative value
    for row in rows:
        if row[baf.TIME] == 3:
            row["source"] = "NEW"  # never seen in training
    return rows


def pack(path: Path, rows: list[dict[str, object]], columns: list[str]) -> baf.Source:
    text = io.StringIO()
    writer = csv.DictWriter(text, columns, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    content = text.getvalue().encode()
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(baf.MEMBER, content)
    return baf.Source(hashlib.sha256(content).hexdigest(), len(content), ROWS)


@pytest.fixture(scope="module")
def prepared(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, baf.Source]:
    folder = tmp_path_factory.mktemp("baf")
    source = pack(folder / "raw.zip", make_rows(), COLUMNS)
    baf.prepare(folder / "raw.zip", folder / "baf.parquet", source)
    return folder / "baf.parquet", source


def test_split_keeps_time_order_and_a_gap_before_the_test() -> None:
    months = [month for period in baf.SPLIT.values() for month in period]
    assert months == sorted(set(months))
    assert min(baf.SPLIT["test"]) - max(baf.SPLIT["calibrate"]) > 1


def test_development_data_never_holds_gap_or_test_months(
    prepared: tuple[Path, baf.Source],
) -> None:
    parts = baf.load_development(*prepared)
    assert {name: set(part[baf.TIME].to_pylist()) for name, part in parts.items()} == {
        "train": {0, 1, 2},
        "tune": {3},
        "calibrate": {4},
    }


def test_reading_the_test_months_is_recorded_and_limited(
    prepared: tuple[Path, baf.Source], tmp_path: Path
) -> None:
    path, source = prepared
    looks = TestLooks(tmp_path / "looks.jsonl")
    ask = {"approved_by": "owner", "reason": "check", "version": "v1"}
    for used in range(1, 4):
        table = baf.load_test(path, looks, source=source, **ask)
        assert set(table[baf.TIME].to_pylist()) == {6, 7}
        assert len(looks.log.verify()) == used
    with pytest.raises(RecordError, match="looks are used"):
        baf.load_test(path, looks, source=source, **ask)


def test_encoder_learns_from_training_only_and_marks_missing_values(
    prepared: tuple[Path, baf.Source],
) -> None:
    parts = baf.load_development(*prepared)
    encoder = baf.Encoder.fit(parts["train"])
    assert "device_fraud_count" not in encoder.names
    assert not {baf.LABEL, baf.TIME, "source=NEW"} & set(encoder.names)
    train, tune = encoder.transform(parts["train"]), encoder.transform(parts["tune"])
    assert np.isnan(train[0, encoder.names.index("bank_months_count")])
    assert train[0, encoder.names.index("credit_risk_score")] == -20
    source = [i for i, name in enumerate(encoder.names) if name.startswith("source=")]
    assert (train[:, source].sum(axis=1) == 1).all()
    assert (tune[:, source] == 0).all()


def change(rows: list[dict[str, object]], column: str, value: object) -> None:
    rows[5][column] = value


@pytest.mark.parametrize(
    ("column", "value", "message"),
    [
        (baf.LABEL, 2, "0 and 1"),
        (baf.TIME, 9, "months 0 to 7"),
        ("income", "", "empty"),
        ("income", "inf", "not finite"),
        ("income", "abc", "could not be read"),
    ],
)
def test_bad_values_are_refused(tmp_path: Path, column: str, value: object, message: str) -> None:
    rows = make_rows()
    change(rows, column, value)
    source = pack(tmp_path / "raw.zip", rows, COLUMNS)
    with pytest.raises(baf.DataError, match=message):
        baf.prepare(tmp_path / "raw.zip", tmp_path / "out.parquet", source)
    assert not (tmp_path / "out.parquet").exists()


def test_wrong_columns_rows_and_files_are_refused(tmp_path: Path) -> None:
    raw, out = tmp_path / "raw.zip", tmp_path / "out.parquet"
    source = pack(raw, make_rows(), COLUMNS[:-2] + COLUMNS[-1:])
    with pytest.raises(baf.DataError, match="unexpected columns"):
        baf.prepare(raw, out, source)
    source = pack(raw, make_rows()[:-8], COLUMNS)
    with pytest.raises(baf.DataError, match="rows"):
        baf.prepare(raw, out, source)
    good = pack(raw, make_rows(), COLUMNS)
    with pytest.raises(baf.DataError, match="fingerprint"):
        baf.prepare(raw, out, baf.Source("0" * 64, good.size, ROWS))
    with pytest.raises(baf.DataError, match="size"):
        baf.prepare(raw, out, baf.Source(good.sha256, good.size + 1, ROWS))
    raw.write_bytes(b"not a zip")
    with pytest.raises(baf.DataError, match="damaged"):
        baf.prepare(raw, out, good)


def test_parquet_from_another_file_is_refused(prepared: tuple[Path, baf.Source]) -> None:
    with pytest.raises(baf.DataError, match="different file"):
        baf.load_development(prepared[0])


def test_report_hides_fraud_in_the_gap_and_test_months(
    prepared: tuple[Path, baf.Source],
) -> None:
    path, source = prepared
    report = write_report(baf.load_development(path, source), baf.month_sizes(path), source)
    split = report.split("## Split")[1].split("## Checks")[0].splitlines()
    months = [line for line in split if line.startswith(("| 5 |", "| 6 |", "| 7 |"))]
    assert len(months) == 3
    assert all(line.endswith("| 200 | not looked at |") for line in months)


def test_report_measures(prepared: tuple[Path, baf.Source]) -> None:
    same = np.array([0.5, 0.5])
    assert shift(same, same) == 0
    assert shift(same, np.array([0.9, 0.1])) > 0.25
    train = baf.load_development(*prepared)["train"]
    leaked = train.set_column(
        train.column_names.index("income"), "income", train[baf.LABEL].cast("double")
    )
    assert strength(leaked, "income") == 1
    assert strength(train, "device_fraud_count") == 0.5
