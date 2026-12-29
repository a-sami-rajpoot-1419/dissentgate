from pathlib import Path

import numpy as np
import pytest

from dissentgate import card_model, review_line
from dissentgate.policy import Action, saved_by_review
from dissentgate.recorder import AppendOnlyLog


def test_at_most_the_allowed_share_is_asked() -> None:
    chance = np.random.default_rng(0).beta(0.05, 5, 10_000)
    over = review_line.line(chance)
    share = float((saved_by_review(chance) > over).mean())
    assert 0.004 < share <= review_line.SHARE
    assert review_line.line(np.full(100, 0.001)) == 0.0  # no review is worth its price


def test_costs_follow_the_prices() -> None:
    chance, y = np.array([0.01, 0.5, 0.05, 0.5]), np.array([0, 1, 1, 0])
    nobody = review_line.outcome_of(chance, y, np.zeros(4, dtype=bool), 1.0)
    assert nobody == {"cost per 1,000": 1000 * (100 + 10) / 4, "caught": 0.5}
    asked = np.array([False, False, True, True])
    assert review_line.outcome_of(chance, y, asked, 1.0) == {"cost per 1,000": 1000.0, "caught": 1}
    careless = review_line.outcome_of(chance, y, asked, 0.9)
    assert careless["cost per 1,000"] == pytest.approx(1000 * (2 + 10 + 2 + 1) / 4)


def test_the_live_line_is_the_recorded_one() -> None:
    record = AppendOnlyLog(Path("experiments/registry.jsonl")).verify()
    metrics = [e["metrics"] for e in record if e["stage"] == review_line.REVIEW_STAGE][-1]
    assert metrics["ask when a review saves more than"] == card_model.REVIEW_OVER
    assert card_model.decide(metrics["chance asked, lowest"]) is Action.REVIEW
    assert card_model.decide(metrics["chance asked, highest"]) is Action.REVIEW


@pytest.mark.parametrize(
    ("chance", "action"),
    [(0.001, Action.APPROVE), (0.2, Action.REVIEW), (0.95, Action.BLOCK), (np.nan, Action.REVIEW)],
)
def test_every_chance_gets_one_action(chance: float, action: Action) -> None:
    assert card_model.decide(chance) is action
