from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from dissentgate import card_model, final_model, history, history_files, ideas
from dissentgate.baf import DataError
from dissentgate.card_model import CardModel
from dissentgate.history import Payments, minutes
from dissentgate.policy import Costs
from dissentgate.recorder import Registry
from dissentgate.trees import BundleError
from test_history import made_up

ENDS = {
    "rehearse": ("2016-12-01", "2017-01-01", "2018-01-01"),
    "train": ("2017-06-01", "2017-06-01", "2018-01-01"),
}


@pytest.fixture(scope="module")
def pay() -> Payments:
    small = made_up(80, 150)
    moved = Payments(**{**vars(small), "minute": small.minute + minutes("2015-08-01")})
    return moved.take(moved.minute < minutes("2018-01-01"))


@pytest.fixture(scope="module")
def done(pay: Payments, tmp_path_factory: pytest.TempPathFactory) -> tuple[list[dict], Path]:
    folder = tmp_path_factory.mktemp("final")
    prepared, registry = folder / "prepared.parquet", Registry(folder / "log.jsonl", folder)
    pq.write_table(pa.table({**vars(pay), "held_out": np.zeros(len(pay), dtype=bool)}), prepared)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(ideas, "THREADS", 2)
        patch.setattr(final_model, "ENDS", ENDS)
        patch.setattr(final_model, "LIVE", 60)
        patch.setattr(final_model, "trade_codes", lambda *_: list(range(8)))
        for step in ENDS:
            final_model.run(registry, prepared, folder, folder / "model", step)
    return registry.log.verify(), folder / "model"


def test_the_saved_file_and_single_payments_give_the_tested_scores(
    done: tuple[list[dict], Path],
) -> None:
    for entry in done[0]:
        m = entry["metrics"]
        assert entry["status"] == "completed" and m["judged frauds"] > 20
        assert m["file against library"] < 1e-9
        assert m["live"]["payments"] > 40 and m["live"]["largest difference"] < 1e-9


def test_the_page_needs_both_runs(done: tuple[list[dict], Path]) -> None:
    page = final_model.write_report(done[0])
    assert done[0][-1]["metrics"]["fingerprint"] in page
    with pytest.raises(ValueError, match="rehearsal"):
        final_model.write_report(done[0][:1])


def test_a_changed_file_is_refused(done: tuple[list[dict], Path], tmp_path: Path) -> None:
    mark = done[0][-1]["metrics"]["fingerprint"]
    model = CardModel.load(done[1] / "train", mark)
    assert model.save(tmp_path) != "" and CardModel.load(tmp_path, card_model.fingerprint(tmp_path))
    about = tmp_path / "about.json"
    about.write_text(about.read_text().replace("amount", "amounts"))
    with pytest.raises(BundleError, match="fingerprint"):
        CardModel.load(tmp_path, mark)
    with pytest.raises(BundleError, match="missing"):
        CardModel.load(tmp_path / "nowhere", mark)


def test_people_are_asked_with_trees_that_never_saw_them(
    pay: Payments, done: tuple[list[dict], Path]
) -> None:
    model = CardModel.load(done[1] / "train", done[0][-1]["metrics"]["fingerprint"])
    x, _ = history.facts(pay)
    train = pay.minute < minutes("2017-06-01")
    case = ideas.Case(pay, x, model.names, train, ~train, 0)
    assert np.array_equal(model.fold[pay.person], case.fold)
    some = np.arange(0, len(pay), 97)
    known = model.suspicion(x[some], pay.person[some])
    new = model.suspicion(x[some], pay.person[some] + 10_000)
    assert np.isfinite(new).all() and not np.array_equal(known, new)


def test_a_broken_check_is_not_sound() -> None:
    good = {
        "step": "rehearse",
        "caught": 0.89,
        "file against library": 0.0,
        "live": {"largest difference": 0.0},
    }
    assert final_model.sound(good)
    assert not final_model.sound({**good, "caught": 0.87})
    assert final_model.sound({**good, "step": "train", "caught": 0.87})
    assert not final_model.sound({**good, "live": {"largest difference": 0.01}})


def test_shop_types_come_from_the_open_years_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pay: Payments
) -> None:
    open_years, sealed = np.datetime64("2015-01-01"), np.datetime64("2019-01-01")
    table = pa.table(
        {
            "mcc": pa.array([5411, 4829, 5411, 9999]),
            "split": ["train", "train", "validation", "test"],
            "timestamp": np.array([open_years] * 3 + [sealed], dtype="datetime64[us]"),
        }
    )
    pq.write_table(table, tmp_path / "part-00.parquet")
    monkeypatch.setattr(history_files, "PARTS", ("one",))
    three = pay.take(np.arange(3))
    right = Payments(**{**vars(three), "trade": np.array([1, 0, 1])})
    assert final_model.trade_codes(tmp_path, right) == [4829, 5411]
    wrong = Payments(**{**vars(three), "trade": np.array([0, 0, 1])})
    with pytest.raises(DataError, match="shop types"):
        final_model.trade_codes(tmp_path, wrong)


def test_the_block_line_follows_from_the_prices() -> None:
    p, y = np.array([0.05, 0.10, 0.9, 0.95]), np.array([0, 0, 1, 1])
    result = final_model.decisions(p, y)
    assert Costs().block_line == pytest.approx(10 / 110)
    assert result["blocked"] == 0.75 and result["caught"] == 1
    assert result["false alarms per catch"] == 0.5 and result["worth asking"] == 0.5
