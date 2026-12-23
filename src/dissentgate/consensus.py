"""Ways to turn several model scores into one decision, from simplest to ours.

Every method learns from past months only and returns two numbers per case: the chance of fraud,
and how urgently a person should look. The same rule then turns those into actions.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray
from scipy.stats import beta
from sklearn.linear_model import LogisticRegression
from sklearn.tree import DecisionTreeRegressor

from dissentgate.models import MODEL_NAMES
from dissentgate.policy import Action, Costs

Floats = NDArray[np.float64]
Ints = NDArray[np.int64]
Kind = Literal["raw", "single", "average", "stacking", "daunt", "ours"]


@dataclass(frozen=True)
class Month:
    """Forecasts for one month, made by models trained on earlier months."""

    scores: Floats  # one column per model
    labels: Ints
    context: Floats  # columns that may describe a situation; may hold NaN
    daunt: Floats | None = None


@dataclass(frozen=True)
class Method:
    kind: Kind
    model: str = ""  # only for "raw" (the score as the model gives it) and "single" (corrected)
    # Weight of a month compared with the month after it. 1 treats all past months alike.
    memory: float = 1.0
    strictness: float = 1.0  # how strongly weights are pulled towards zero
    # Share of the review order decided by disagreement; the rest is expected cost.
    disagreement: float = 0.0
    # Ours only: number of situations with their own weights, and how strongly those are held back.
    situations: int = 0
    hold_back: float = 100.0
    # Ours only: let the chance of fraud depend on how far the models are apart.
    spread: bool = False
    # Share of the review budget spent on random cases the method was sure about.
    audit: float = 0.0


def log_odds(scores: Floats) -> Floats:
    clipped = np.clip(scores, 1e-6, 1 - 1e-6)
    return np.asarray(np.log(clipped / (1 - clipped)), dtype=np.float64)


def _weights(past: Sequence[Month], memory: float) -> Floats:
    ages = range(len(past) - 1, -1, -1)
    return np.concatenate(
        [np.full(len(m.labels), memory**age) for m, age in zip(past, ages, strict=True)]
    )


def _fit(x: Floats, y: Ints, weights: Floats, now: Floats, strictness: float) -> Floats:
    model = LogisticRegression(alpha=strictness, max_iter=1000).fit(x, y, sample_weight=weights)
    return np.asarray(model.predict_proba(now)[:, 1], dtype=np.float64)


def rescale_with_answers(p: Floats, y: Ints) -> Floats:
    """The best possible scaling of a score, learned from the answers. Never a fair forecast."""
    x = log_odds(p)[:, None]
    return _fit(x, y, np.ones(len(y)), x, 1.0)


def _situations(
    method: Method, past: Sequence[Month], before: Floats, simple: Floats, now: Month
) -> tuple[NDArray[np.bool_], NDArray[np.bool_]]:
    """Groups of cases where the shared weights were wrong before.

    The error alone is not enough: a model that reads a group backwards can still be right on
    average. So the groups are found from the direction in which each weight should have moved
    (the idea behind model-based partitioning, Zeileis et al., 2008).
    """
    context = np.concatenate([m.context for m in past])
    y = np.concatenate([m.labels for m in past])
    centred = (before - before.mean(axis=0)) / before.std(axis=0)
    pull = (y - simple)[:, None] * np.column_stack([np.ones(len(y)), centred])
    pull /= pull.std(axis=0)
    tree = DecisionTreeRegressor(
        max_leaf_nodes=method.situations, min_samples_leaf=0.02, random_state=0
    ).fit(context, pull, sample_weight=_weights(past, method.memory))
    leaves = tree.apply(context)
    known = np.unique(leaves)
    return leaves[:, None] == known, tree.apply(now.context)[:, None] == known


def chance_of_fraud(method: Method, past: Sequence[Month], now: Month) -> Floats:
    if method.kind == "daunt":
        if now.daunt is None:
            raise ValueError("this month has no DAUNT score")
        return now.daunt
    if method.kind == "raw":
        return now.scores[:, MODEL_NAMES.index(method.model)]
    y = np.concatenate([m.labels for m in past])
    before, today = log_odds(np.concatenate([m.scores for m in past])), log_odds(now.scores)
    weights = _weights(past, method.memory)
    if method.kind == "single":
        column = [MODEL_NAMES.index(method.model)]
        return _fit(before[:, column], y, weights, today[:, column], method.strictness)
    if method.kind == "average":
        adjusted = [
            _fit(before[:, [i]], y, weights, today[:, [i]], method.strictness)
            for i in range(before.shape[1])
        ]
        return np.asarray(np.mean(adjusted, axis=0), dtype=np.float64)
    if method.kind == "ours" and method.spread:
        before = np.column_stack([before, before.std(axis=1)])
        today = np.column_stack([today, today.std(axis=1)])
    if method.kind == "ours" and method.situations:
        simple = _fit(before, y, weights, before, method.strictness)
        groups, groups_now = _situations(method, past, before, simple, now)
        # Small columns need large weights, which are held back more. That keeps each situation
        # close to the shared weights unless past answers clearly say otherwise.
        scale = np.sqrt(method.strictness / method.hold_back)

        def widen(x: Floats, inside: NDArray[np.bool_]) -> Floats:
            parts = np.column_stack([x, np.ones(len(x))])
            own = [parts * inside[:, [g]] * scale for g in range(inside.shape[1])]
            return np.column_stack([x, *own])

        before, today = widen(before, groups), widen(today, groups_now)
    return _fit(before, y, weights, today, method.strictness)


def _rank(values: Floats) -> Floats:
    order = np.empty(len(values))
    order[np.argsort(values, kind="stable")] = np.arange(len(values))
    return order / max(len(values) - 1, 1)


def decide(method: Method, past: Sequence[Month], now: Month, capacity: float) -> Ints:
    """One action per case, with exactly `capacity` of the cases sent to a person."""
    costs = Costs()
    p = chance_of_fraud(method, past, now)
    if_approved, if_blocked = costs.missed_fraud * p, costs.wrong_block * (1 - p)
    actions = np.where(if_blocked < if_approved, Action.BLOCK, Action.APPROVE).astype(np.int64)
    urgency = np.minimum(if_approved, if_blocked)
    if method.disagreement == 1:
        urgency = now.scores.std(axis=1)  # exactly the rule in the DAUNT paper
    elif method.disagreement:
        share = method.disagreement
        urgency = (1 - share) * _rank(urgency) + share * _rank(now.scores.std(axis=1))
    reviews = round(capacity * len(p))
    checks = round(method.audit * reviews)
    order = np.argsort(-urgency, kind="stable")
    chosen = order[: reviews - checks]
    if checks:
        # Models can agree and all be wrong. Only a random check can show how often.
        rest = order[reviews - checks :]
        chosen = np.append(chosen, np.random.default_rng(0).choice(rest, checks, replace=False))
    actions[chosen] = Action.REVIEW
    return actions


def automatic_errors(labels: Ints, actions: Ints) -> tuple[int, int]:
    """Wrong automatic decisions, and all automatic decisions."""
    automatic = actions != Action.REVIEW
    return int((automatic & (actions != labels)).sum()), int(automatic.sum())


def upper_limit(errors: int, cases: int, confidence: float = 0.95) -> float:
    """The highest error rate that still fits what was seen (Clopper-Pearson)."""
    if errors >= cases:
        return 1.0
    return float(beta.ppf(confidence, errors + 1, cases - errors))


def review_needed(
    method: Method, past: Sequence[Month], target: float, steps: Sequence[float]
) -> float | None:
    """Smallest review share that kept automatic errors under `target` in the latest past month.

    The method is fitted on the months before that one. Shares are tried from most to least
    review and the search stops at the first failure, so trying several does not weaken the limit.
    The limit holds only if the next month behaves like the latest one. None means no share passed.
    """
    *earlier, latest = past
    passed = None
    for share in sorted(steps, reverse=True):
        actions = decide(method, earlier, latest, share)
        if upper_limit(*automatic_errors(latest.labels, actions)) > target:
            break
        passed = share
    return passed


def case_costs(labels: Ints, actions: Ints) -> Floats:
    """Cost of each case, assuming the person reviewing is always right."""
    costs = Costs()
    return np.select(
        [
            actions == Action.REVIEW,
            (actions == Action.APPROVE) & (labels == 1),
            (actions == Action.BLOCK) & (labels == 0),
        ],
        [costs.review, costs.missed_fraud, costs.wrong_block],
        default=0.0,
    ).astype(np.float64)
