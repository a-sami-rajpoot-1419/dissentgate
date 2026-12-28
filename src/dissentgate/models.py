"""The three starting models, trained with scikit-learn and scored by our own code.

Evaluation and the API both score through `ModelBundle`, so the tested code is the served code.
Files hold only plain numbers, checked before use, so no model-file parser or pickle is involved.
"""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.neural_network import MLPClassifier
from threadpoolctl import threadpool_limits

from dissentgate.policy import Policy
from dissentgate.recorder import file_hash

Floats = NDArray[np.float64]
Ints = NDArray[np.int64]
Arrays = dict[str, NDArray[Any]]

MODEL_NAMES = ("boosted_trees", "logistic", "neural_network")
FILES = ("arrays.npz", "policy.json")
ROWS_AT_ONCE = 10_000  # keeps memory flat when scoring large tables

logger = logging.getLogger(__name__)


class BundleError(RuntimeError):
    """The model files are missing, changed or not the expected version."""


def _sigmoid(values: Floats) -> Floats:
    return np.asarray(1 / (1 + np.exp(-np.clip(values, -500, 500))), dtype=np.float64)


def _log_odds(scores: Floats) -> Floats:
    clipped = np.clip(scores, 1e-6, 1 - 1e-6)
    return np.asarray(np.log(clipped / (1 - clipped)), dtype=np.float64)


@dataclass(frozen=True)
class TrainingConfig:
    seed: int = 0
    threads: int = 6
    trees: int = 150
    leaves: int = 15
    learning_rate: float = 0.05
    min_leaf: int = 20
    tree_l2: float = 0.0
    logistic_alpha: float = 1.0
    hidden: int = 16
    epochs: int = 30
    net_alpha: float = 1e-4
    net_rate: float = 1e-3
    net_batch: int = 200
    # Largest size of a rescaled input for the logistic regression and the network. 0 means none.
    input_limit: float = 0.0


@dataclass(frozen=True)
class ModelBundle:
    arrays: Arrays
    policy: Policy

    @property
    def feature_count(self) -> int:
        return len(self.arrays["fill"])

    def _prepare(self, x: Floats) -> Floats:
        a = self.arrays
        limit = float(a["limit"][0]) if "limit" in a else 0.0  # older files have no limit
        return Preparation(a["fill"], a["mean"], a["scale"], limit).apply(x)

    def raw_scores(self, name: str, x: Floats) -> Floats:
        a = self.arrays
        if name == "boosted_trees":
            return _sigmoid(tree_totals(a, x))
        prepared = self._prepare(x)
        if name == "logistic":
            return _sigmoid(prepared @ a["linear_w"] + a["linear_b"][0])
        hidden = np.maximum(prepared @ a["net_w1"] + a["net_b1"], 0)
        return _sigmoid(hidden @ a["net_w2"] + a["net_b2"][0])

    def scores(self, x: Floats) -> Floats:
        """Adjusted scores, one column per model. A model that fails gives NaN, not a guess."""
        columns = []
        for index, name in enumerate(MODEL_NAMES):
            try:
                slope, shift = self.arrays["calibration"][index]
                columns.append(_sigmoid(slope * _log_odds(self.raw_scores(name, x)) + shift))
            except Exception:
                logger.exception("model failed", extra={"model": name})
                columns.append(np.full(len(x), np.nan))
        return np.column_stack(columns)

    def save(self, folder: Path) -> str:
        """Write the files and return the fingerprint needed to load them."""
        folder.mkdir(parents=True, exist_ok=True)
        np.savez(folder / FILES[0], **self.arrays)  # type: ignore[arg-type]
        (folder / FILES[1]).write_text(json.dumps(asdict(self.policy)))
        return bundle_hash(folder)

    @classmethod
    def load(cls, folder: Path, expected_hash: str) -> ModelBundle:
        """Load files only if they are exactly the recorded ones."""
        if bundle_hash(folder) != expected_hash:
            raise BundleError(f"{folder}: files do not match the recorded fingerprint")
        with np.load(folder / FILES[0], allow_pickle=False) as stored:
            arrays = {name: stored[name] for name in stored.files}
        check_trees(arrays)
        return cls(arrays, Policy(**json.loads((folder / FILES[1]).read_text())))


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


def flatten_trees(model: HistGradientBoostingClassifier) -> Arrays:
    """Copy fitted trees into plain arrays, with all trees placed one after another.

    This reads scikit-learn internals. A test compares our scores with scikit-learn's own, so an
    upgrade that changes them cannot pass unnoticed.
    """
    trees = [stage[0].nodes for stage in model._predictors]
    roots = np.cumsum([0, *[len(tree) for tree in trees[:-1]]])
    nodes = np.concatenate(trees)
    shift = np.repeat(roots, [len(tree) for tree in trees])
    return {
        "tree_roots": roots.astype(np.int64),
        "tree_feature": nodes["feature_idx"].astype(np.int64),
        "tree_threshold": nodes["num_threshold"].astype(np.float64),
        "tree_missing_left": nodes["missing_go_to_left"].astype(bool),
        "tree_left": nodes["left"].astype(np.int64) + shift,
        "tree_right": nodes["right"].astype(np.int64) + shift,
        "tree_value": nodes["value"].astype(np.float64),
        "tree_is_leaf": nodes["is_leaf"].astype(bool),
        "tree_base": np.asarray(model._baseline_prediction, dtype=np.float64).ravel(),
    }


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


def bundle_hash(folder: Path) -> str:
    missing = [name for name in FILES if not (folder / name).is_file()]
    if missing:
        raise BundleError(f"{folder}: missing {', '.join(missing)}")
    return hashlib.sha256("".join(file_hash(folder / name) for name in FILES).encode()).hexdigest()


@dataclass(frozen=True)
class Preparation:
    """Typical values used to fill gaps and rescale. Learned from training rows only."""

    fill: Floats
    mean: Floats
    scale: Floats
    limit: float = 0.0

    @classmethod
    def fit(cls, x: Floats, limit: float = 0.0) -> Preparation:
        fill = np.nanmedian(x, axis=0)
        filled = np.where(np.isnan(x), fill, x)
        scale = filled.std(axis=0)
        # A column that never changes can come out at 1e-16 instead of 0 because of rounding.
        scale[scale < 1e-9] = 1.0
        return cls(fill, filled.mean(axis=0), scale, limit)

    def apply(self, x: Floats) -> Floats:
        filled = np.where(np.isnan(x), self.fill, x)
        rescaled = (filled - self.mean) / self.scale
        if self.limit:
            rescaled = np.clip(rescaled, -self.limit, self.limit)
        return np.asarray(rescaled, dtype=np.float64)


def fit_trees(
    x: Floats, y: Ints, config: TrainingConfig, weights: Floats | None = None
) -> HistGradientBoostingClassifier:
    trees = HistGradientBoostingClassifier(
        max_iter=config.trees,
        max_leaf_nodes=config.leaves,
        learning_rate=config.learning_rate,
        min_samples_leaf=config.min_leaf,
        l2_regularization=config.tree_l2,
        early_stopping=False,  # its built-in version would pick a random, not a later, check set
        random_state=config.seed,
    )
    with threadpool_limits(config.threads):
        return trees.fit(x, y, sample_weight=weights)


def fit_linear(prepared: Floats, y: Ints, config: TrainingConfig) -> LogisticRegression:
    with threadpool_limits(config.threads):
        return LogisticRegression(alpha=config.logistic_alpha, max_iter=1000).fit(prepared, y)


def net_epochs(prepared: Floats, y: Ints, config: TrainingConfig) -> Iterator[MLPClassifier]:
    """The network after each pass over the data. Tuning and final training share this loop."""
    net = MLPClassifier(
        (config.hidden,),
        alpha=config.net_alpha,
        learning_rate_init=config.net_rate,
        batch_size=min(config.net_batch, len(y)),
        # One generator for the whole run; a plain number would repeat the same shuffle each pass.
        random_state=np.random.RandomState(config.seed),
    )
    small = prepared.astype(np.float32)
    with threadpool_limits(config.threads):
        for _ in range(config.epochs):
            yield net.partial_fit(small, y, classes=[0, 1])


def fit_models(x: Floats, y: Ints, config: TrainingConfig) -> Arrays:
    """Fit all three models. `x` must hold training rows only; every statistic comes from it."""
    preparation = Preparation.fit(x, config.input_limit)
    prepared = preparation.apply(x)
    linear = fit_linear(prepared, y, config)
    *_, net = net_epochs(prepared, y, config)
    return {
        **flatten_trees(fit_trees(x, y, config)),
        "fill": preparation.fill,
        "mean": preparation.mean,
        "scale": preparation.scale,
        "limit": np.array([preparation.limit]),
        "linear_w": linear.coef_[0],
        "linear_b": linear.intercept_,
        "net_w1": net.coefs_[0].astype(np.float64),
        "net_b1": net.intercepts_[0].astype(np.float64),
        "net_w2": net.coefs_[1][:, 0].astype(np.float64),
        "net_b2": net.intercepts_[1].astype(np.float64),
        "calibration": np.tile([1.0, 0.0], (len(MODEL_NAMES), 1)),
    }


def adjust_scores(bundle: ModelBundle, x: Floats, y: Ints) -> ModelBundle:
    """Fit a slope and shift per model so that its scores read as real probabilities."""
    rows = []
    for name in MODEL_NAMES:
        fitted = LogisticRegression(alpha=1e-6).fit(
            _log_odds(bundle.raw_scores(name, x))[:, None], y
        )
        rows.append([fitted.coef_[0, 0], fitted.intercept_[0]])
    arrays = {**bundle.arrays, "calibration": np.array(rows, dtype=np.float64)}
    return ModelBundle(arrays, bundle.policy)
