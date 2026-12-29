"""Score boosted trees that are stored as plain numbers. Needs only numpy.

Evaluation and the live service both use this code, so the tested code is the served code.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from numpy.typing import NDArray

Floats = NDArray[np.float64]
Arrays = dict[str, NDArray[Any]]

ROWS_AT_ONCE = 10_000  # keeps memory flat when scoring large tables


class BundleError(RuntimeError):
    """The model files are missing, changed or not the expected version."""


def sigmoid(values: Floats) -> Floats:
    return np.asarray(1 / (1 + np.exp(-np.clip(values, -500, 500))), dtype=np.float64)


def tree_totals(a: Arrays, x: Floats | NDArray[np.float32]) -> Floats:
    """Add up the leaf each case reaches in every tree."""
    totals = np.empty(len(x), dtype=np.float64)
    for start in range(0, len(x), ROWS_AT_ONCE):
        part = x[start : start + ROWS_AT_ONCE]
        rows = np.arange(len(part))[:, None]
        nodes = np.broadcast_to(a["tree_roots"], (len(part), len(a["tree_roots"])))
        # Children always come after their parent, so this ends once every case is at a leaf.
        while not a["tree_is_leaf"][nodes].all():
            values = part[rows, a["tree_feature"][nodes]]
            left = np.where(
                np.isnan(values),
                a["tree_missing_left"][nodes],
                values <= a["tree_threshold"][nodes],
            )
            step = np.where(left, a["tree_left"][nodes], a["tree_right"][nodes])
            nodes = np.where(a["tree_is_leaf"][nodes], nodes, step)
        totals[start : start + ROWS_AT_ONCE] = a["tree_value"][nodes].sum(axis=1)
    return np.asarray(totals + a["tree_base"][0], dtype=np.float64)


def check_trees(a: Arrays) -> None:
    """Refuse trees whose links point backwards or outside the arrays."""
    try:
        inner = np.flatnonzero(~a["tree_is_leaf"])
        count = len(a["tree_value"])
        children = np.concatenate([a["tree_left"][inner], a["tree_right"][inner]])
        valid = (
            all(
                len(a[f"tree_{name}"]) == count
                for name in ("feature", "threshold", "missing_left", "left", "right", "is_leaf")
            )
            and (children > np.tile(inner, 2)).all()
            and (children < count).all()
            and (a["tree_feature"][inner] >= 0).all()
            and (a["tree_feature"][inner] < len(a["fill"])).all()
            and (a["tree_roots"] >= 0).all()
            and (a["tree_roots"] < count).all()
        )
    except (KeyError, IndexError, TypeError) as error:
        raise BundleError("the tree data is damaged") from error
    if not valid:
        raise BundleError("the trees have links that point outside the tree")
