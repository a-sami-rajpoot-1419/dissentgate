import json
import lzma
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from dissentgate import final_try, signal_check
from dissentgate.baf import DataError
from dissentgate.history import DAY, Payments, minutes
from dissentgate.recorder import Registry
from test_history import made_up


@pytest.fixture(scope="module")
def pay() -> Payments:
    small = made_up(80, 150)
    shift = minutes("2015-08-01")  # 900 days from here reach past the end of 2017
    moved = Payments(**{**vars(small), "minute": small.minute + shift})
    return moved.take(moved.minute < minutes("2018-01-01"))


def unpack(blob: bytes) -> tuple[dict, dict[str, np.ndarray]]:
    size = int.from_bytes(blob[:8], "little")
    about, at, columns = json.loads(blob[8 : 8 + size]), 8 + size, {}
    for c in about["columns"]:
        raw = np.frombuffer(lzma.decompress(blob[at : at + c["bytes"]]), dtype=np.uint8)
        kind = np.dtype(c["type"])
        columns[c["name"]] = raw.reshape(kind.itemsize, -1).T.copy().view(kind).ravel()
        at += c["bytes"]
    return about, columns


def test_the_kaggle_file_keeps_the_payments_and_hides_late_answers(pay: Payments) -> None:
    about, columns = unpack(final_try.pack(pay))
    late = pay.minute >= minutes("2016-12-01")
    assert pay.fraud[late].any() and (columns["answer"][late] == -1).all()
    assert np.array_equal(columns["answer"][~late], pay.fraud[~late])
    starts = np.cumsum(np.r_[0, columns["length"][:-1]])
    minute = np.concatenate([np.cumsum(s) for s in np.split(columns["step"], starts[1:])])
    assert np.array_equal(minute, pay.minute)
    assert np.allclose(columns["cents"] / 100, pay.amount, atol=0.006)
    assert about["answers_until"] < about["judge_from"]


def test_numbers_for_shops_come_from_training_only() -> None:
    value = np.array([7, 7, 7, 7, 7, 3, 9, 9, 9, 9, 9, 7])
    known = np.arange(12) < 6
    assert final_try._numbered(value, known).tolist() == [2] * 5 + [1] * 6 + [2]


def test_the_sealed_years_never_reach_kaggle(pay: Payments) -> None:
    later = Payments(**{**vars(pay), "minute": pay.minute + 300 * DAY})
    with pytest.raises(DataError, match="end of 2017"):
        final_try.pack(later)


def test_the_notebook_holds_the_script_and_no_way_out() -> None:
    script = (Path(__file__).parents[1] / final_try.SCRIPT).read_text()
    page = json.loads(final_try.notebook(script, "f" * 64))
    code = [c["source"] for c in page["cells"] if c["cell_type"] == "code"]
    assert code[0] == script and "f" * 64 in code[1]
    for word in ("requests", "urllib", "http", "socket", "subprocess", "secrets", "environ"):
        assert word not in script


@pytest.mark.parametrize(
    ("helps", "expected"), [(6.0, {"clear signal", "unclear"}), (0.0, {"not a fair try"})]
)
def test_returned_scores_are_joined_and_judged(
    pay: Payments,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    helps: float,
    expected: set[str],
) -> None:
    judge = pay.minute >= minutes("2017-01-01")
    judged = judge & signal_check.counted(pay)
    rng = np.random.default_rng(0)
    truth = pay.fraud * 1.0
    seen = truth * (rng.random(len(pay)) < 0.5)

    def trees(*_: object) -> tuple[list, list]:
        make = [(6 * seen + rng.normal(size=len(pay)))[judged] for _ in range(3)]
        return make[:2], make[2:]

    monkeypatch.setattr(final_try, "our_trees", trees)
    prepared, folder = tmp_path / "prepared.parquet", tmp_path / "returned"
    held_out = np.zeros(len(pay), dtype=bool)
    pq.write_table(pa.table({**vars(pay), "held_out": held_out}), prepared)
    folder.mkdir()
    notes = {
        "settings": {"seeds": [0], "layers": 6, "width": 256, "window": 128},
        "data": "x",
        "device": "none",
    }
    (folder / "notes.json").write_text(json.dumps(notes))
    network = (helps * truth + rng.normal(size=len(pay)))[judge].astype(np.float32)
    np.save(folder / "network-seed0.npy", network)
    registry = Registry(tmp_path / "registry.jsonl", tmp_path)
    final_try.run(registry, prepared, folder)
    result = registry.log.verify()[-1]
    assert result["status"] == "completed" and result["metrics"]["verdict"] in expected
    page = final_try.write_report(registry.log.verify())
    assert result["metrics"]["verdict"].capitalize() in page
    np.save(folder / "network-seed0.npy", network[:-1])
    with pytest.raises(DataError, match="incomplete"):
        final_try.run(registry, prepared, folder)
