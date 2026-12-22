"""The full path from data to recorded result."""

from __future__ import annotations

import hashlib
from dataclasses import asdict
from pathlib import Path

import numpy as np

from dissentgate.metrics import describe_decisions, describe_scores
from dissentgate.models import MODEL_NAMES, ModelBundle, TrainingConfig, adjust_scores, fit_models
from dissentgate.policy import Costs, Policy
from dissentgate.recorder import Registry, RunPlan
from dissentgate.splits import time_split
from dissentgate.synthetic import Table, make_payments

FRACTIONS = {"train": 0.55, "tune": 0.15, "calibrate": 0.15, "test": 0.15}
GAP_DAYS = 5
CAPACITY = 0.05


def table_hash(table: Table) -> str:
    parts = (table.features, table.labels, table.times)
    return hashlib.sha256(b"".join(part.tobytes() for part in parts)).hexdigest()


def run_synthetic(registry: Registry, output: Path, rows: int, config: TrainingConfig) -> str:
    """Train, evaluate, record and save on made-up data. Returns the model fingerprint."""
    table, costs = make_payments(rows, config.seed), Costs()
    plan = RunPlan(
        stage="0-foundation",
        hypothesis="The whole path runs and records itself. No claim about model quality.",
        dataset="synthetic",
        dataset_hash=table_hash(table),
        split_id=f"time-55-15-15-15-gap{GAP_DAYS}",
        rows=rows,
        is_sample=False,
        simulated=["data", "label delay"],
        model="+".join(MODEL_NAMES),
        config={**asdict(config), "costs": asdict(costs), "capacity": CAPACITY},
        seed=config.seed,
        threads=config.threads,
    )
    with registry.run(plan) as outcome:
        parts = time_split(table.times, FRACTIONS, GAP_DAYS)
        x = {name: table.features[rows_] for name, rows_ in parts.items()}
        y = {name: table.labels[rows_] for name, rows_ in parts.items()}
        arrays = fit_models(x["train"], y["train"], config)
        draft = ModelBundle(arrays, Policy(block_at=1.0, review_at=0.0))
        adjusted = adjust_scores(draft, x["tune"], y["tune"])
        policy = Policy.fit(adjusted.scores(x["calibrate"]), CAPACITY, costs)
        bundle = ModelBundle(adjusted.arrays, policy)
        for period in ("train", "test"):
            scores = bundle.scores(x[period])
            outcome.metrics[period] = {
                **{
                    name: describe_scores(y[period], scores[:, column])
                    for column, name in enumerate(MODEL_NAMES)
                },
                "equal_average": describe_scores(y[period], np.mean(scores, axis=1)),
                "decisions": describe_decisions(y[period], policy.decide(scores), costs),
            }
        fingerprint = bundle.save(output)
        outcome.finding = "Pipeline check only."
        outcome.decision = "keep"
    return fingerprint
