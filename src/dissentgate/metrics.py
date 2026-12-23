"""Measures defined in docs/SCOPE.md, section 5."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from sklearn.metrics import average_precision_score, roc_curve

from dissentgate.policy import Action, Costs

Floats = NDArray[np.float64]
Ints = NDArray[np.int64]


def recall_at_false_alarm_rate(labels: Ints, scores: Floats, limit: float) -> float:
    """Share of fraud caught while flagging at most `limit` of good cases."""
    false_alarms, caught, _ = roc_curve(labels, scores)
    return float(caught[false_alarms <= limit].max())


def calibration_error(labels: Ints, scores: Floats, bins: int = 10) -> float:
    """Average gap between predicted and observed fraud, over equal-sized groups."""
    order = np.argsort(scores, kind="stable")
    gaps = [
        len(group) * abs(float(scores[group].mean()) - float(labels[group].mean()))
        for group in np.array_split(order, bins)
        if len(group)
    ]
    return float(sum(gaps) / len(scores))


def describe_scores(labels: Ints, scores: Floats) -> dict[str, float]:
    return {
        "pr_auc": float(average_precision_score(labels, scores)),
        "recall_at_1pct_false_alarms": recall_at_false_alarm_rate(labels, scores, 0.01),
        "recall_at_5pct_false_alarms": recall_at_false_alarm_rate(labels, scores, 0.05),
        "brier": float(np.mean((scores - labels) ** 2)),
        "calibration_error": calibration_error(labels, scores),
    }


def describe_decisions(labels: Ints, actions: Ints, costs: Costs) -> dict[str, float]:
    """Cost and behaviour of decisions, assuming reviewers are always right."""
    review = actions == Action.REVIEW
    missed = (actions == Action.APPROVE) & (labels == 1)
    wrong_block = (actions == Action.BLOCK) & (labels == 0)
    total = (
        costs.missed_fraud * missed.sum()
        + costs.wrong_block * wrong_block.sum()
        + costs.review * review.sum()
    )
    automatic = int((~review).sum())
    return {
        "cost_per_1000": float(1000 * total / len(labels)),
        "review_share": float(review.mean()),
        "automatic_error_rate": float((missed | wrong_block).sum() / automatic) if automatic else 0,
    }


@dataclass(frozen=True)
class Comparison:
    fixed: int
    added: int


def mistakes_fixed_and_added(labels: Ints, before: Ints, after: Ints) -> Comparison:
    """How many of the first method's mistakes the second one fixes, and how many it adds."""
    was_wrong, is_wrong = before != labels, after != labels
    return Comparison(int((was_wrong & ~is_wrong).sum()), int((~was_wrong & is_wrong).sum()))


def actions_with_review(scores: Floats, capacity: float, costs: Costs) -> Ints:
    """Best action from one probability per case, with exactly `capacity` of cases reviewed.

    People get the cases where acting alone is expected to cost the most.
    """
    if_approved, if_blocked = costs.missed_fraud * scores, costs.wrong_block * (1 - scores)
    actions = np.where(if_blocked < if_approved, Action.BLOCK, Action.APPROVE).astype(np.int64)
    reviews = round(capacity * len(scores))
    if reviews:
        expected = np.minimum(if_approved, if_blocked)
        actions[np.argsort(-expected, kind="stable")[:reviews]] = Action.REVIEW
    return actions
