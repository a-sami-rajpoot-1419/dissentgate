"""Turn several fraud scores into one action.

This is the simple starting rule: equal average, with disagreement choosing what people review.
It is a baseline to beat, not the project's final method.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum

import numpy as np
from numpy.typing import NDArray

Floats = NDArray[np.float64]
Ints = NDArray[np.int64]


class Action(IntEnum):
    APPROVE = 0
    BLOCK = 1
    REVIEW = 2


@dataclass(frozen=True)
class Costs:
    """Agreed cost units. Changing them needs an entry in docs/DECISIONS.md."""

    missed_fraud: float = 100
    wrong_block: float = 10
    review: float = 2

    @property
    def block_line(self) -> float:
        """Blocking is cheaper than approving once fraud is at least this likely."""
        return self.wrong_block / (self.wrong_block + self.missed_fraud)


def saved_by_review(chance: Floats) -> Floats:
    """Expected saving of asking a person who is right, against the cheaper automatic action."""
    cost = Costs()
    mistake = np.minimum(chance * cost.missed_fraud, (1 - chance) * cost.wrong_block)
    return np.asarray(mistake - cost.review, dtype=np.float64)


@dataclass(frozen=True)
class Policy:
    block_at: float
    review_at: float

    @classmethod
    def fit(cls, scores: Floats, capacity: float, costs: Costs) -> Policy:
        """Set the cut-offs from one row of scores per case. No labels are needed."""
        if not 0 < capacity < 1:
            raise ValueError("capacity must be between 0 and 1")
        if not np.isfinite(scores).all():
            raise ValueError("cut-offs cannot be set from missing scores")
        return cls(costs.block_line, float(np.quantile(scores.std(axis=1), 1 - capacity)))

    def decide(self, scores: Floats) -> Ints:
        """One action per row. A missing score always means review, never approval."""
        failed = ~np.isfinite(scores).all(axis=1)
        safe = np.where(np.isfinite(scores), scores, 0.0)
        actions = np.where(safe.mean(axis=1) >= self.block_at, Action.BLOCK, Action.APPROVE)
        actions[failed | (safe.std(axis=1) > self.review_at)] = Action.REVIEW
        return actions.astype(np.int64)
