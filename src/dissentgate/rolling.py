"""Shared base scores for stage 3, made month by month.

For each month the models are trained on earlier months only, so every score is a forecast.
Every consensus method starts from these same files. Test months are never read.
"""

from __future__ import annotations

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
from dissentgate.models import MODEL_NAMES, ModelBundle, TrainingConfig, fit_models
from dissentgate.policy import Policy
from dissentgate.recorder import Registry, RunPlan, file_hash

Floats = NDArray[np.float64]
Ints = NDArray[np.int64]

STAGE = "3-base-scores"
SPLIT_ID = "baf-rolling-months-1-to-4"
MONTHS = (1, 2, 3, 4)
FOLDS = 3  # as in the DAUNT paper


def by_month(parts: dict[str, pa.Table]) -> dict[int, pa.Table]:
    """Development rows per month, in the fixed order of the prepared file."""
    table = pa.concat_tables([parts[name] for name in baf.DEVELOPMENT])
    months = table[baf.TIME].to_numpy()
    return {int(m): table.filter(pa.array(months == m)) for m in np.unique(months)}


def base_scores(train: Floats, y: Ints, later: Floats, config: TrainingConfig) -> Floats:
    bundle = ModelBundle(fit_models(train, y, config), Policy(1.0, 0.0))
    return np.column_stack([bundle.raw_scores(name, later) for name in MODEL_NAMES])


def daunt_score(
    train: Floats, y: Ints, scores: Floats, config: TrainingConfig
) -> tuple[Floats, list[float]]:
    """The combined score of DAUNT (Liu and Zhu, 2026), using our three models.

    A logistic regression learns from scores that each model gave to training rows it had not
    seen. Folds are random, as in the paper, so it does not respect time inside the training data.
    """
    unseen = np.empty((len(y), len(MODEL_NAMES)))
    folds = StratifiedKFold(FOLDS, shuffle=True, random_state=config.seed)
    for inside, outside in folds.split(train, y):
        unseen[outside] = base_scores(train[inside], y[inside], train[outside], config)
    combined = LogisticRegression().fit(unseen, y)
    return combined.predict_proba(scores)[:, 1], [*combined.coef_[0].tolist()]


def score_path(folder: Path, seed: int, month: int) -> Path:
    return folder / f"seed{seed}-month{month}.npz"


def make_scores(
    registry: Registry,
    parts: dict[str, pa.Table],
    config: TrainingConfig,
    folder: Path,
) -> None:
    """Fit on every month before the target month, score the target month, save and record."""
    tables = by_month(parts)
    folder.mkdir(parents=True, exist_ok=True)
    for month in MONTHS:
        train = pa.concat_tables([tables[m] for m in range(month)])
        encoder = baf.Encoder.fit(train)
        x, later = encoder.transform(train), encoder.transform(tables[month])
        y, answers = baf.labels(train), baf.labels(tables[month])
        plan = RunPlan(
            stage=STAGE,
            hypothesis="Forecast scores for one month from earlier months. Input for consensus.",
            dataset="baf-base",
            dataset_hash=baf.BASE.sha256,
            split_id=SPLIT_ID,
            rows=len(x) + len(later),
            is_sample=False,
            simulated=["answers known at the start of the next month"],
            model="+".join(MODEL_NAMES),
            config={**asdict(config), "month": month, "leave_out": list(baf.SENSITIVE)},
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
    registry: Registry, parts: dict[str, pa.Table], tuned: TrainingConfig, folder: Path
) -> None:
    for seed in range(5):
        make_scores(registry, parts, replace(tuned, seed=seed), folder)


def load_scores(folder: Path, seed: int, month: int, expected_hash: str) -> dict[str, Floats]:
    """Read saved scores only if they are the recorded ones."""
    path = score_path(folder, seed, month)
    if not path.exists() or file_hash(path) != expected_hash:
        raise baf.DataError(f"{path} is missing or differs from the record; run `baf-scores`")
    with np.load(path, allow_pickle=False) as stored:
        return {name: stored[name] for name in stored.files}
