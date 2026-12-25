"""Reviewer mistakes and training weights must do exactly what the rules say."""

from dataclasses import replace

import numpy as np
import pytest

from dissentgate import attention, witnesses
from dissentgate.consensus import case_costs
from dissentgate.models import fit_trees
from dissentgate.policy import Action
from test_stage2 import SMALL


def test_the_kth_fraud_on_a_card_counts_one_kth() -> None:
    card, y = np.array([1, 1, 2, 1, 1, 2]), np.array([1, 0, 1, 1, 1, 0])
    assert attention.turn(card, y).tolist() == [1, 0, 1, 2, 3, 0]
    np.testing.assert_allclose(attention.attention(card, y), [1, 1, 1, 1 / 2, 1 / 3, 1])


def test_weights_reach_the_trees_and_none_changes_nothing() -> None:
    rng = np.random.default_rng(0)
    x, y = rng.normal(size=(400, 2)), (rng.random(400) < 0.4).astype(np.int64)
    config = replace(SMALL, trees=5)
    plain = fit_trees(x, y, config).predict_proba(x)[:, 1]
    ones = fit_trees(x, y, config, np.ones(400)).predict_proba(x)[:, 1]
    np.testing.assert_allclose(ones, plain)
    less = fit_trees(x, y, config, np.where(y == 1, 0.2, 1.0)).predict_proba(x)[:, 1]
    assert less.mean() < plain.mean() - 0.1


def test_with_perfect_reviewers_it_is_the_recorded_rule() -> None:
    rng = np.random.default_rng(4)
    p, y = rng.beta(0.5, 5, 800), (rng.random(800) < 0.1).astype(np.int64)
    actions = attention.act(p, 0.05, 1.0)
    np.testing.assert_array_equal(actions, witnesses.act(p))
    np.testing.assert_array_equal(attention.expected_costs(y, actions, 1.0), case_costs(y, actions))


def test_mistakes_cost_what_they_should_and_useless_reviews_are_not_used() -> None:
    y, actions = np.array([1, 0]), np.array([Action.REVIEW] * 2)
    np.testing.assert_allclose(attention.expected_costs(y, actions, 0.9), [12, 3])
    assert attention.lost(actions, y == 1, Action.APPROVE, 0.9) == pytest.approx(0.1)
    p = np.array([0.001, 0.05, 0.09, 0.9])
    assert (attention.act(p, 1.0, 0.9) == Action.REVIEW).tolist() == [False, True, True, False]
    assert not (attention.act(p, 1.0, 0.5) == Action.REVIEW).any()


def test_the_rule_needs_every_setting() -> None:
    above, fine = [[0.01, 0.1]] * 2, [[0.02, -0.01]]
    assert attention.goes_on("clear yes", above, fine)
    assert attention.goes_on("leans yes", above, fine)
    assert not attention.goes_on("leans yes", [[0.01, 0.1], [-0.01, 0.1]], fine)
    assert not attention.goes_on("clear yes", above, [[0.02, 0.02], [0.01, -0.02]])
    assert not attention.goes_on("mixed", above, fine)
