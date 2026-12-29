from pathlib import Path

import numpy as np
import pytest

from dissentgate import cards, memory_cause
from dissentgate.recorder import Registry
from test_cards import pack
from test_kaggle_entry import with_first_day
from test_stage2 import SMALL


def test_each_part_is_put_back_alone() -> None:
    auc = {memory_cause._name(a, g): 0.90 for a in memory_cause.ARMS for g in (True, False)}
    auc["clean | gap"] = 0.88
    auc["clean + answers | gap"] = 0.91
    auc["all | gap"] = 0.89
    auc["no memory | no gap"] = 0.92
    auc["clean | no gap"] = 0.91
    found = memory_cause.effects(auc)
    assert found["gain: clean | gap"] == pytest.approx(-0.02)
    # The easier test without a gap also helps the rival, so only the change in the lead counts.
    assert [found[p] for p in memory_cause.PARTS] == pytest.approx([0.03, 0.01, 0.01])


def test_a_cause_must_hold_in_both_periods() -> None:
    def effect(value: float, low: float) -> dict[str, object]:
        return {"value": value, "range": [low, 1.0]}

    names = [f"gain: {memory_cause._name(a, g)}" for a in memory_cause.ARMS for g in (True, False)]
    good = {n: effect(0.1, 0.05) for n in [*names, *memory_cause.PARTS]}
    weak = {**good, "no gap": effect(0.1, -0.01), "gain: clean | gap": effect(-0.1, -0.2)}
    found = memory_cause.verdict({"3": good, "4": weak})
    assert found["causes"] == ["fresh fraud answers", "facts that name a card"]
    assert not found["loss repeated"] and found["win repeated"]


def test_the_whole_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = pack(tmp_path / "raw.zip", *with_first_day())
    cards.prepare(tmp_path / "raw.zip", tmp_path / "cards.parquet", source)
    parts = cards.load_development(tmp_path / "cards.parquet", source)
    monkeypatch.setattr(memory_cause, "SEEDS", (0,))
    monkeypatch.setattr(memory_cause, "RESAMPLES", 10)
    registry = Registry(tmp_path / "log.jsonl", tmp_path)
    memory_cause.run(registry, parts, SMALL, tmp_path / "out")
    *scored, last = registry.log.verify()
    assert len(scored) == 3 and set(last["metrics"]["effects"]) == {"3", "4"}
    assert len(last["metrics"]["quality"]["4"]) == 10


def test_memory_never_sees_the_answers_it_is_judged_on(tmp_path: Path) -> None:
    source = pack(tmp_path / "raw.zip", *with_first_day())
    cards.prepare(tmp_path / "raw.zip", tmp_path / "cards.parquet", source)
    parts = cards.load_development(tmp_path / "cards.parquet", source)
    tables = memory_cause.rolling.by_month(parts, memory_cause.CARDS)
    whole = memory_cause.pa.concat_tables([tables[p] for p in range(5)]).combine_chunks()
    before = memory_cause.make_scores(whole, 3, SMALL)
    y = memory_cause.CARDS.labels(whole).copy()
    period = whole[cards.TIME].to_numpy()

    def change(p: int) -> dict[str, memory_cause.Floats]:
        other = np.where(period == p, 1 - y, y)
        at = whole.column_names.index(cards.LABEL)
        table = whole.set_column(at, cards.LABEL, memory_cause.pa.array(other))
        return memory_cause.make_scores(table, 3, SMALL)

    last = change(4)
    assert all(np.array_equal(before[k], last[k]) for k in before)
    skipped = change(3)
    # Period 4 may learn of fraud in period 3 only through the fresh answers.
    differs = {k for k in before if not np.array_equal(before[k], skipped[k])}
    assert differs <= {"4 clean + answers | gap", "4 all + answers | gap"}
