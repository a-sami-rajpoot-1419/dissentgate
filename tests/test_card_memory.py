"""Card memory may look only backwards, and the rules must do what they say."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pyarrow as pa
import pytest

from dissentgate import bottleneck, card_memory, cards, last_round, rolling, stage3
from dissentgate.baf import DataError
from dissentgate.datasets import CARDS
from dissentgate.recorder import Registry
from test_cards import parts as card_parts
from test_cards import prepared
from test_stage2 import SMALL

__all__ = ["card_parts", "prepared"]
HOUR = 3600


def test_memory_counts_only_the_cards_own_past() -> None:
    card = np.array([7, 7, 8, 7, 7])
    seconds = np.array([0, HOUR // 2, HOUR, 3 * cards.DAY, 40 * cards.DAY])
    found = card_memory.remember(card, seconds, np.array([0.9, 0.1, 0.5, 0.2, 0.3]))
    empty = [0, 0, 0, np.nan, np.nan, np.nan]
    np.testing.assert_allclose(found[0], empty)
    np.testing.assert_allclose(found[1], [1, 1, 1, 0.5 / 24, 0.9, 0.9])
    np.testing.assert_allclose(found[2], empty)
    np.testing.assert_allclose(found[3], [2, 0, 0, 3 - 0.5 / 24, 0.9, 0.1])
    np.testing.assert_allclose(found[4], empty)  # everything is older than 26 days


def test_later_payments_and_the_payment_itself_change_nothing() -> None:
    rng = np.random.default_rng(0)
    card, seconds = rng.integers(9, size=400), np.sort(rng.integers(60 * cards.DAY, size=400))
    suspicion = rng.random(400)
    before = card_memory.remember(card, seconds, suspicion)
    for i in (0, 57, 250, 399):
        changed = suspicion.copy()
        changed[i:] = 1 - changed[i:]
        after = card_memory.remember(card, seconds, changed)
        np.testing.assert_array_equal(before[: i + 1], after[: i + 1])


def test_answers_are_known_only_one_period_later() -> None:
    card, period = np.array([1, 1, 2, 1, 1, 1]), np.array([0, 0, 0, 1, 1, 2])
    y = np.array([1, 1, 0, 1, 0, 1])
    found = card_memory.confirmed(card, period, y)
    np.testing.assert_array_equal(found, [np.nan, np.nan, np.nan, 2, 2, 1])
    for p in range(3):  # answers from the same period or later must not matter
        changed = np.where(period >= p, 1 - y, y)
        after = card_memory.confirmed(card, period, changed)
        np.testing.assert_array_equal(found[period <= p], after[period <= p])


def test_a_card_that_is_kept_out_cannot_be_recognised() -> None:
    # Fraud depends on the card alone, so only a model that saw the card can know it.
    rng = np.random.default_rng(0)
    card = rng.integers(300, size=9000)
    bad = rng.random(300) < 0.2
    y, x = bad[card].astype(np.int64), card[:, None].astype(np.float64)
    config = replace(SMALL, trees=60, leaves=63, learning_rate=0.3)
    train = y[:6000]
    by_card = card_memory.fold_scores(x, train, card % 3, config)
    by_row = card_memory.fold_scores(x, train, np.arange(9000) % 3, config)
    for rows in (slice(0, 6000), slice(6000, None)):
        assert by_row[rows][y[rows] == 1].mean() > 0.8
        gap = by_card[rows][y[rows] == 1].mean() - by_card[rows][y[rows] == 0].mean()
        assert abs(gap) < 0.25


def test_the_share_of_the_cause() -> None:
    names = [f"{t}, card {c}" for t in ("same weeks", "next period") for c in ("known", "kept out")]

    def share(*values: float) -> float:
        return card_memory.cause_share(dict(zip(names, values, strict=True)))

    assert share(0.8, 0.5, 0.8, 0.5) == pytest.approx(1)  # only the card matters
    assert share(0.8, 0.8, 0.5, 0.5) == pytest.approx(0)  # only time matters
    assert share(0.8, 0.6, 0.6, 0.4) == pytest.approx(0.5)


def test_names_of_a_card_are_removed_and_countries_stay() -> None:
    names = ["card1", "card1 seen before", "addr1=3", "card3", "addr2 seen before", "D1", "hour"]
    assert card_memory.clean_columns(names).tolist() == [False] * 3 + [True] * 4


def test_first_and_repeat_fraud() -> None:
    first, repeat = card_memory.first_or_repeat(
        np.array([1, 1, 2, 1, 2]), np.array([0, 1, 0, 1, 1])
    )
    assert first.tolist() == [False, True, False, False, True]
    assert repeat.tolist() == [False, False, False, True, False]


def test_the_rule_needs_both_periods() -> None:
    old = {"2": [100.0, 100.0], "3": [100.0, 100.0]}
    assert card_memory.passed(old, {"2": [96.0, 98.0], "3": [90.0, 97.0]})
    assert not card_memory.passed(old, {"2": [80.0, 80.0], "3": [97.5, 97.5]})


def test_the_range_is_wide_when_one_card_makes_the_saving() -> None:
    before, card = np.full(1000, 1.0), np.arange(1000) // 10
    even = card_memory.saving_range(before, before * 0.9, card)
    np.testing.assert_allclose(even, [0.1, 0.1])
    after = before.copy()
    after[card == 0] = 0
    low, high = card_memory.saving_range(before, after, card)
    assert low == 0 and high > 0.02


def test_every_step_runs(
    card_parts: dict[str, pa.Table], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    parts = {
        n: t.append_column(
            "ProductCD", pa.array(["W", None, "C"] * len(t))[: len(t)]
        ).append_column("D1", pa.array([0.0, None, 3.0] * len(t))[: len(t)])
        for n, t in card_parts.items()
    }
    monkeypatch.setattr(stage3, "SEEDS", range(1))
    registry, tuned = Registry(tmp_path / "registry.jsonl", tmp_path), replace(SMALL, trees=8)
    rolling.make_scores(registry, parts, tuned, tmp_path, CARDS, (1, 2, 3))
    last_round.make_unseen(registry, parts, tuned, tmp_path)
    full = stage3.candidates
    monkeypatch.setattr(
        stage3, "candidates", lambda f, s=None: full(f, s)[: 1 if f != "single" else 2]
    )
    last_round.search(registry, parts, tmp_path)
    bottleneck.repair(registry, parts, tuned, tmp_path)
    bottleneck.cost_split(registry, parts, tmp_path, repaired=True)
    with pytest.raises(DataError, match="missing"):
        card_memory.memory_scores(registry, parts, tuned, tmp_path)
    card_memory.cause(registry, parts, tuned, tmp_path)
    card_memory.memory_scores(registry, parts, tuned, tmp_path)
    card_memory.costs(registry, parts, tmp_path)
    runs = registry.log.verify()
    assert all(e["status"] == "completed" for e in runs if e["stage"] in ("cause-check",))
    arms = [e["config"]["arm"] for e in runs if e["stage"] == card_memory.MEMORY_STAGE]
    assert arms == [*card_memory.ARMS, *card_memory.ARMS, card_memory.SHUFFLED]
    result = runs[-1]["metrics"]
    assert runs[-1]["stage"] == card_memory.COST_STAGE
    assert set(result["cost_as_they_are"]) == {"all facts", *card_memory.ARMS}
    (tmp_path / "seed0-clean-facts-and-memory2.npz").write_bytes(b"changed")
    with pytest.raises(DataError, match="differs"):
        card_memory.costs(registry, parts, tmp_path)
