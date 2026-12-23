from dataclasses import replace

import numpy as np
import pytest

from dissentgate.consensus import (
    Method,
    Month,
    case_costs,
    chance_of_fraud,
    decide,
    rescale_with_answers,
)
from dissentgate.metrics import describe_decisions
from dissentgate.policy import Action, Costs

METHODS = [
    Method("single", model="boosted_trees"),
    Method("average"),
    Method("average", disagreement=1),
    Method("stacking", memory=0.5),
    Method("daunt", disagreement=1),
    Method("ours", situations=4, spread=True, disagreement=0.25),
]


def make_month(seed: int, rows: int = 6000, turned: bool = False) -> Month:
    """Fraud follows a hidden signal. In situation 1 the first model reads it backwards."""
    rng = np.random.default_rng(seed)
    signal, group = rng.normal(size=rows), rng.integers(0, 2, rows)
    labels = (signal + 0.5 * rng.normal(size=rows) > 1.6).astype(np.int64)
    direction = np.where((group == 1) & turned, -1, 1)
    noise = rng.normal(size=(rows, 3))
    strength = np.column_stack([direction * signal, 0.3 * signal, 0.2 * signal])
    scores = 1 / (1 + np.exp(-(strength * 2 + 0.3 * noise - 3)))
    context = np.column_stack([group.astype(float), rng.normal(size=rows)])
    context[:50, 1] = np.nan
    return Month(scores, labels, context, daunt=scores.mean(axis=1))


@pytest.mark.parametrize("method", METHODS, ids=lambda m: f"{m.kind}-{m.disagreement}")
def test_every_method_respects_the_review_budget_and_ignores_todays_answers(
    method: Method,
) -> None:
    past, now = [make_month(0), make_month(1)], make_month(2)
    actions = decide(method, past, now, 0.05)
    assert (actions == Action.REVIEW).sum() == round(0.05 * len(actions))
    hidden = replace(now, labels=1 - now.labels)
    np.testing.assert_array_equal(actions, decide(method, past, hidden, 0.05))


def test_situations_help_when_a_model_is_wrong_in_one_place() -> None:
    past = [make_month(0, turned=True), make_month(1, turned=True)]
    now = make_month(2, turned=True)
    plain = decide(Method("stacking"), past, now, 0.05)
    ours = decide(Method("ours", situations=4, hold_back=1), past, now, 0.05)
    assert case_costs(now.labels, ours).mean() < 0.9 * case_costs(now.labels, plain).mean()


def test_strong_hold_back_falls_back_to_plain_stacking() -> None:
    past, now = [make_month(0, turned=True)], make_month(2, turned=True)
    plain = chance_of_fraud(Method("stacking"), past, now)
    held = chance_of_fraud(Method("ours", situations=4, hold_back=1e9), past, now)
    np.testing.assert_allclose(held, plain, atol=1e-3)


def test_short_memory_follows_the_latest_month() -> None:
    old, new, now = make_month(0), make_month(1, turned=True), make_month(2, turned=True)
    latest = chance_of_fraud(Method("stacking"), [new], now)
    short = chance_of_fraud(Method("stacking", memory=1e-6), [old, new], now)
    long = chance_of_fraud(Method("stacking", memory=1), [old, new], now)
    np.testing.assert_allclose(short, latest, atol=1e-3)
    assert np.abs(long - latest).max() > 0.05


def test_full_disagreement_reviews_exactly_the_most_divided_cases() -> None:
    past, now = [make_month(0)], make_month(2)
    actions = decide(Method("daunt", disagreement=1), past, now, 0.1)
    spread = now.scores.std(axis=1)
    reviewed = actions == Action.REVIEW
    assert spread[reviewed].min() >= spread[~reviewed].max()


def test_case_costs_add_up_to_the_reported_cost() -> None:
    now = make_month(3)
    actions = decide(Method("average"), [make_month(0)], now, 0.05)
    reported = describe_decisions(now.labels, actions, Costs())["cost_per_1000"]
    assert 1000 * case_costs(now.labels, actions).mean() == pytest.approx(reported)


def test_raw_scores_are_not_changed_and_rescaling_repairs_a_bad_scale() -> None:
    rng = np.random.default_rng(0)
    p = rng.beta(0.5, 5, 20_000)
    y = (rng.random(len(p)) < p).astype(np.int64)
    squeezed = p**2 / (p**2 + (1 - p) ** 2)  # same order, log-odds doubled
    now = Month(np.column_stack([squeezed] * 3), y, np.zeros((len(p), 1)))
    raw = chance_of_fraud(Method("raw", model="boosted_trees"), [], now)
    assert np.array_equal(raw, squeezed)
    assert np.abs(rescale_with_answers(squeezed, y) - p).mean() < 0.01
    assert np.abs(squeezed - p).mean() > 0.03
