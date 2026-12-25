"""The study of missed first frauds must measure what it says it measures."""

from dataclasses import replace

import numpy as np
import pyarrow as pa
import pytest

from dissentgate import cards, first_frauds
from test_stage2 import SMALL


def test_a_cards_own_answers_never_reach_its_fresh_score() -> None:
    rng = np.random.default_rng(1)
    x, y = rng.normal(size=(600, 3)), (rng.random(600) < 0.3).astype(np.int64)
    later, group = np.arange(600) >= 400, rng.integers(40, size=600)
    config = replace(SMALL, trees=8)
    before = first_frauds.fresh_scores(x, y, later, group, 0, config)
    changed = y.copy()
    own = later & (group == 5)
    changed[own] = 1 - y[own]
    after = first_frauds.fresh_scores(x, changed, later, group, 0, config)
    assert own.any()
    np.testing.assert_array_equal(after[own[later]], before[own[later]])
    assert (after != before).any()  # other cards do learn from it


def test_every_model_gets_the_same_number_of_false_alarms() -> None:
    score = np.array([0.9, 0.8, 0.7, 0.6, 0.5, 0.4])
    first = np.array([True, False, True, False, True, False])
    assert first_frauds.caught(score, first, ~first, 1).tolist() == [True, False, False]
    assert first_frauds.caught(score, first, ~first, 2).tolist() == [True, True, False]


def test_groups_need_another_card_and_an_earlier_payment() -> None:
    names = {n for group in first_frauds.CROWDS.values() for n in group}
    table = pa.table(
        {
            cards.SECONDS: [0, 10, 20, 30 + cards.DAY],
            **{n: pa.array(["same"] * 4) for n in names},
        }
    )
    card, marks = np.array([1, 1, 2, 3]), np.array([1.0, 0, 0, 0])
    for found in first_frauds.shared(table, card, marks).values():
        assert found.tolist() == [False, False, True, False]


def test_followed_looks_only_forward_on_the_same_card() -> None:
    seconds = np.array([0, 1, 2, 9]) * cards.DAY
    card, y = np.array([1, 2, 1, 1]), np.array([1, 0, 1, 1])
    assert first_frauds.followed(card, seconds, y, 3).tolist() == [True, False, False, False]


@pytest.mark.parametrize(
    ("gain", "low", "word"),
    [
        ((12, 10), (0.1, 0.1), "much"),
        ((12, 10), (0.1, -0.1), "unclear"),
        ((12, 4), (0.1, 0.1), "some"),
        ((2, -4), (0.1, 0.1), "little or nothing"),
    ],
)
def test_words(gain: list[float], low: list[float], word: str) -> None:
    assert first_frauds.verdict(gain, low) == word
