import csv
import io
import zipfile
from dataclasses import replace
from pathlib import Path

import numpy as np
import pyarrow.csv as pacsv
import pytest

from dissentgate import cards, kaggle_entry, stage2
from dissentgate.baf import DataError
from dissentgate.recorder import RecordError, Registry, TestLooks, file_hash
from test_cards import Row, make_rows, pack
from test_stage2 import SMALL


def with_first_day() -> tuple[list[Row], list[Row]]:
    payments, identity = make_rows()
    return [{**row, "D1": i % 50} for i, row in enumerate(payments)], identity


def pack_test(path: Path, payments: list[Row], identity: list[Row]) -> cards.Source:
    """Kaggle's side: later payments, no answers, and another spelling of the id columns."""
    asked = [
        {k: v for k, v in row.items() if k != "isFraud"}
        | {
            "TransactionID": int(str(row["TransactionID"])) + 9000,
            "TransactionDT": int(str(row["TransactionDT"])) + 212 * cards.DAY,
        }
        for row in payments[:600]
    ]
    known = [
        {k.replace("id_", "id-"): v for k, v in row.items()}
        | {"TransactionID": int(str(row["TransactionID"])) + 9000}
        for row in identity[:100]
    ]
    sample = [{"TransactionID": row["TransactionID"], "isFraud": 0.5} for row in reversed(asked)]
    with zipfile.ZipFile(path, "a") as archive:
        for name, rows in zip(kaggle_entry.TEST.members, (asked, known, sample), strict=True):
            text = io.StringIO()
            writer = csv.DictWriter(text, list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
            archive.writestr(name, text.getvalue())
    members = {}
    with zipfile.ZipFile(path) as archive:
        for name in kaggle_entry.TEST.members:
            data = archive.read(name)
            copy = path.with_name("member")
            copy.write_bytes(data)
            members[name] = cards.Member(file_hash(copy), len(data))
    return cards.Source(members, rows=len(asked))


def test_rehearse_then_enter(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    raw, prepared = tmp_path / "raw.zip", tmp_path / "cards.parquet"
    source = pack(raw, *with_first_day())
    test = pack_test(raw, *with_first_day())
    cards.prepare(raw, prepared, source)
    registry, looks = Registry(tmp_path / "log.jsonl", tmp_path), TestLooks(tmp_path / "l.jsonl")
    monkeypatch.setattr(stage2, "tuned_config", lambda *_, **__: replace(SMALL, threads=2))
    monkeypatch.setattr(kaggle_entry, "SEEDS", (0, 1))
    monkeypatch.setattr(kaggle_entry, "RESAMPLES", 20)
    monkeypatch.setattr(kaggle_entry, "FLOOR", 0.6)

    def step(name: str) -> None:
        kaggle_entry.run(
            registry, looks, prepared, raw, tmp_path / "out", name, "owner", source, test
        )

    with pytest.raises(DataError, match="rehearse first"):
        step("enter")
    step("rehearse")
    step("enter")
    first, last = registry.log.verify()
    assert first["metrics"]["sound"] and len(looks.log.verify()) == 2
    made = pacsv.read_csv(tmp_path / "out" / "entry.csv")
    assert made.column_names == ["TransactionID", "isFraud"]
    numbers = made["TransactionID"].to_pylist()
    assert numbers == sorted(numbers, reverse=True) and len(numbers) == 600
    assert {name: m["file_sha256"] for name, m in last["metrics"]["files"].items()} == {
        name: file_hash(tmp_path / "out" / name) for name in kaggle_entry.FILES.values()
    }
    # The made-up signal is the amount, so the entry must follow it, row by row.
    amount = {int(str(r["TransactionID"])) + 9000: r["TransactionAmt"] for r in make_rows()[0]}
    truth = np.array([amount[n] for n in numbers], dtype=np.float64)
    chance = made["isFraud"].to_numpy()
    assert np.corrcoef(np.argsort(np.argsort(truth)), np.argsort(np.argsort(chance)))[0, 1] > 0.7
    step("rehearse")
    with pytest.raises(RecordError, match="used"):
        step("rehearse")


def test_a_bad_entry_is_refused() -> None:
    numbers, order = np.array([3, 1, 2]), np.array([1, 2, 3])
    text = kaggle_entry.entry_file(numbers, np.array([0.3, 0.1, 0.2]), order)
    assert text.splitlines() == ["TransactionID,isFraud", "1,0.1", "2,0.2", "3,0.3"]
    with pytest.raises(DataError, match="missing"):
        kaggle_entry.entry_file(numbers, np.array([0.3, np.nan, 0.2]), order)
    with pytest.raises(DataError, match="cover"):
        kaggle_entry.entry_file(np.array([3, 1, 4]), np.array([0.3, 0.1, 0.2]), order)
