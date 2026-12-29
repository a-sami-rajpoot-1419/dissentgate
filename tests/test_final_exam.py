import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from dissentgate import final_exam, final_model, history, history_files, ideas
from dissentgate.baf import DataError
from dissentgate.final_exam import LATE_ANSWERS, NO_ANSWERS, Paper
from dissentgate.history import Payments, minutes
from dissentgate.recorder import RecordError, Registry, TestLooks
from test_history import made_up

CODES = [100 + 7 * i for i in range(8)]


def as_raw(pay: Payments, seal: str) -> pa.Table:
    """The made-up payments written the way the benchmark writes them."""
    when = history.START + pay.minute.astype("timedelta64[m]")
    return pa.table(
        {
            "card": pay.card,
            "user": pay.person,
            "timestamp": when.astype("datetime64[us]"),
            "amount": pay.amount,
            "use_chip": np.array(history.MODES)[pay.mode],
            "mcc": np.array(CODES)[pay.trade],
            "merchant_id": pay.shop,
            "merchant_city": [f"{p:04d}" for p in pay.place],
            "merchant_state": ["TX"] * len(pay),
            "errors": ["Bad CVV," if d else "" for d in pay.decline],
            "is_fraud": pay.fraud,
            "scenario_id": pay.pattern,
            "row_id": pay.row,
            "split": np.where(when >= np.datetime64(seal), "test", "train"),
        }
    )


@pytest.fixture(scope="module")
def taken(tmp_path_factory: pytest.TempPathFactory) -> tuple[list[dict], Path, Path]:
    """A model trained to June 2017, and an exam on the second half of that year."""
    folder, seal = tmp_path_factory.mktemp("exam"), "2017-07-01"
    small = made_up(80, 150)
    pay = Payments(**{**vars(small), "minute": small.minute + minutes("2015-08-01")})
    pay = pay.take(pay.minute < minutes("2018-01-01"))
    places = {f"{p:04d}|TX": [a, b] for p, a, b in zip(pay.place, pay.lat, pay.lon, strict=True)}
    (folder / "city_geo.json").write_text(json.dumps(places))
    pq.write_table(as_raw(pay, seal), folder / "raw.parquet")
    old = pay.take(pay.minute < minutes(seal))
    prepared = folder / "prepared.parquet"
    pq.write_table(pa.table({**vars(old), "held_out": np.zeros(len(old), dtype=bool)}), prepared)
    registry, looks = Registry(folder / "log.jsonl", folder), TestLooks(folder / "looks.jsonl")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(ideas, "THREADS", 2)
        patch.setattr(history, "SEAL", np.datetime64(seal))
        patch.setattr(history_files, "raw_files", lambda raw: [raw / "raw.parquet"])
        patch.setattr(final_model, "ENDS", {"train": ("2017-06-01", "2017-06-01", seal)})
        patch.setattr(final_model, "LIVE", 20)
        patch.setattr(final_exam, "LIVE", 60)
        patch.setattr(final_model, "trade_codes", lambda *_: CODES)
        final_model.run(registry, prepared, folder, folder / "model", "train")
        mark = registry.log.verify()[-1]["metrics"]["fingerprint"]
        now = pay.take(pay.minute >= minutes(seal))
        paper = Paper(seal, "2018-01-01", "train", mark, len(now), int(now.fraud.sum()))
        patch.setattr(final_exam, "PAPERS", {"exam": paper})

        def sit() -> None:
            final_exam.run(
                registry, looks, prepared, folder, folder / "model", folder, "exam", "owner"
            )

        sit()
        with pytest.raises(RecordError, match="used"):
            sit()
    return registry.log.verify(), folder, prepared


def test_the_exam_is_taken_once_and_matches_single_payments(
    taken: tuple[list[dict], Path, Path],
) -> None:
    entries, folder, _ = taken
    assert [e["stage"] for e in entries] == ["final-model", "final-exam"]
    m = entries[-1]["metrics"]
    assert entries[-1]["status"] == "completed" and m["frauds"] > 20
    assert m["live"]["payments"] == 60 and m["live"]["largest difference"] < 1e-9
    assert m["payments at new shop types"] == 0
    assert m["results"][LATE_ANSWERS]["caught"] > 0.5
    halves = m["results"][NO_ANSWERS]["by half year"]
    assert list(halves) == ["2017, second half"]
    assert halves["2017, second half"]["frauds"] == m["frauds"]
    page = final_exam.write_report(entries)
    assert m["results"][NO_ANSWERS]["level"] in page and "nan" not in page
    with np.load(folder / "exam.npz") as stored:
        assert len(stored["row"]) == m["payments"]


def test_no_page_without_an_exam() -> None:
    with pytest.raises(ValueError, match="not been taken"):
        final_exam.write_report([])


def test_the_past_must_be_the_one_the_model_learned_from(
    taken: tuple[list[dict], Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(history, "SEAL", np.datetime64("2017-07-01"))
    pay, _ = history_files.load(taken[2])
    final_exam.same_past(pay, taken[2])
    pay = replace(pay, amount=pay.amount + 1)
    with pytest.raises(DataError, match="differ"):
        final_exam.same_past(pay, taken[2])


def test_shop_types_keep_the_numbers_the_model_knows() -> None:
    mcc = np.array([107, 100, 5, 999, 121, 5])
    assert final_exam.same_numbers(mcc, [100, 107, 121]).tolist() == [1, 0, 3, 4, 2, 3]


def test_views_count_the_kinds_the_benchmark_counts() -> None:
    chance = np.array([0.9, 0.8, 0.7, 0.6, 0.5])
    y, pattern = np.array([1, 1, 0, 1, 1]), np.array([3, 11, 0, 13, 1])
    seen = final_exam.views(chance, y, pattern)
    assert seen["headline"] == 1 and seen["with blocked-card attempts"] == 1
    assert final_exam.views(-chance, y, pattern)["two false alarms per catch"] == 1


@pytest.mark.parametrize(
    ("band", "words"),
    [
        ([0.86, 0.90], "above the published network"),
        ([0.84, 0.88], "level with the published network"),
        ([0.78, 0.82], "clearly below the published network"),
        ([0.75, 0.79], "not settled"),
        ([0.68, 0.72], "clearly below the published trees"),
    ],
)
def test_the_verdict_follows_the_written_rule(band: list[float], words: str) -> None:
    assert words in final_exam.level(band)
