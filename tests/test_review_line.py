import numpy as np
import pytest

from dissentgate import review_line
from dissentgate.policy import saved_by_review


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
