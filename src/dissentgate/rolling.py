"""Shared base scores for stage 3, made month by month.

For each month the models are trained on earlier months only, so every score is a forecast.
Every consensus method starts from these same files. Test months are never read.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
from numpy.typing import NDArray
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.model_selection import StratifiedKFold

from dissentgate import baf
from dissentgate.datasets import BAF, Dataset
from dissentgate.models import MODEL_NAMES, ModelBundle, TrainingConfig, fit_models
from dissentgate.policy import Policy
from dissentgate.recorder import Registry, RunPlan, file_hash

Floats = NDArray[np.float64]
Ints = NDArray[np.int64]

STAGE = "3-base-scores"
MONTHS = (1, 2, 3, 4)
FOLDS = 3  # as in the DAUNT paper


def by_month(parts: dict[str, pa.Table], source: Dataset = BAF) -> dict[int, pa.Table]:
    """Development rows per month, in the fixed order of the prepared file."""
    table = pa.concat_tables([parts[name] for name in baf.DEVELOPMENT])
    months = table[source.time].to_numpy()
    return {int(m): table.filter(pa.array(months == m)) for m in np.unique(months)}


def base_scores(train: Floats, y: Ints, later: Floats, config: TrainingConfig) -> Floats:
    bundle = ModelBundle(fit_models(train, y, config), Policy(1.0, 0.0))
    return np.column_stack([bundle.raw_scores(name, later) for name in MODEL_NAMES])


def unseen_scores(train: Floats, y: Ints, config: TrainingConfig) -> Floats:
    """Scores for the training rows, each from models that had not seen that row."""
    unseen = np.empty((len(y), len(MODEL_NAMES)))
    folds = StratifiedKFold(FOLDS, shuffle=True, random_state=config.seed)
    for inside, outside in folds.split(train, y):
        unseen[outside] = base_scores(train[inside], y[inside], train[outside], config)
    return unseen


def daunt_score(
    train: Floats, y: Ints, scores: Floats, config: TrainingConfig
) -> tuple[Floats, list[float]]:
    """The combined score of DAUNT (Liu and Zhu, 2026), using our three models.

    A logistic regression learns from scores that each model gave to training rows it had not
    seen. Folds are random, as in the paper, so it does not respect time inside the training data.
    """
    combined = LogisticRegression().fit(unseen_scores(train, y, config), y)
    return combined.predict_proba(scores)[:, 1], [*combined.coef_[0].tolist()]


def score_path(folder: Path, seed: int, month: int) -> Path:
    return folder / f"seed{seed}-month{month}.npz"


def make_scores(
    registry: Registry,
    parts: dict[str, pa.Table],
    config: TrainingConfig,
    folder: Path,
    source: Dataset = BAF,
    months: Sequence[int] | None = None,
) -> None:
    """Fit on every month before the target month, score the target month, save and record."""
    tables = by_month(parts, source)
    folder.mkdir(parents=True, exist_ok=True)
    for month in months or MONTHS:
        train = pa.concat_tables([tables[m] for m in range(month)])
        encoder = source.encode(train)
        x, later = encoder.transform(train), encoder.transform(tables[month])
        y, answers = source.labels(train), source.labels(tables[month])
        plan = RunPlan(
            stage=STAGE,
            hypothesis=f"Forecast scores for one {source.unit} from earlier {source.unit}s. "
            "Input for consensus.",
            dataset=source.name,
            dataset_hash=source.sha256,
            split_id=source.rolling_id,
            rows=len(x) + len(later),
            is_sample=False,
            simulated=[f"answers known at the start of the next {source.unit}"],
            model="+".join(MODEL_NAMES),
            config={**asdict(config), "month": month, "leave_out": list(source.left_out)},
            seed=config.seed,
            threads=config.threads,
        )
        with registry.run(plan) as outcome:
            scores = base_scores(x, y, later, config)
            saved: dict[str, NDArray[Any]] = {"scores": scores, "labels": answers}
            measured = dict(zip(MODEL_NAMES, scores.T, strict=True))
            # The first month has nothing to compare: combining needs an earlier scored month.
            if month > MONTHS[0]:
                saved["daunt"], weights = daunt_score(x, y, scores, config)
                measured["daunt"] = saved["daunt"]
                outcome.metrics["daunt_weights"] = weights
            path = score_path(folder, config.seed, month)
            np.savez(path, **saved)  # type: ignore[arg-type]
            outcome.metrics["pr_auc"] = {
                name: float(average_precision_score(answers, p)) for name, p in measured.items()
            }
            outcome.metrics["file_sha256"] = file_hash(path)
            outcome.finding, outcome.decision = "Scores saved.", "keep"
        print(f"seed {config.seed} month {month}: {outcome.metrics['pr_auc']}", flush=True)


def make_all(
    registry: Registry,
    parts: dict[str, pa.Table],
    tuned: TrainingConfig,
    folder: Path,
    source: Dataset = BAF,
    months: Sequence[int] | None = None,
) -> None:
    for seed in range(5):
        make_scores(registry, parts, replace(tuned, seed=seed), folder, source, months)


def load_scores(folder: Path, seed: int, month: int, expected_hash: str) -> dict[str, Floats]:
    """Read saved scores only if they are the recorded ones."""
    path = score_path(folder, seed, month)
    if not path.exists() or file_hash(path) != expected_hash:
        raise baf.DataError(f"{path} is missing or differs from the record; make the scores again")
    with np.load(path, allow_pickle=False) as stored:
        return {name: stored[name] for name in stored.files}
