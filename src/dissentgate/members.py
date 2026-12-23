"""Round 2 of stage 3: does a more different model give the group something to combine?

Each candidate joins the three models in plain stacking and is judged on months 2 and 3.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import numpy as np
import pyarrow as pa
from numpy.typing import NDArray
from sklearn.ensemble import ExtraTreesClassifier, RandomForestClassifier
from sklearn.metrics import average_precision_score
from threadpoolctl import threadpool_limits

from dissentgate import rolling
from dissentgate.consensus import Method, Month, case_costs, decide
from dissentgate.datasets import BAF, Dataset
from dissentgate.models import MODEL_NAMES, Preparation, TrainingConfig, fit_trees
from dissentgate.recorder import Registry, RunPlan
from dissentgate.stage3 import CAPACITY, CHOICE_MONTHS, THREADS

Floats = NDArray[np.float64]
Ints = NDArray[np.int64]
Entry = dict[str, Any]

STAGE = "3-members"
SEEDS = range(3)
CANDIDATES = {
    "random forest": "Averages many deep trees instead of correcting step by step. Used by DAUNT.",
    "extra trees": "Like a random forest, with random cut points, so its mistakes differ more.",
    "latest month only": "Boosted trees that learn from the newest month, to follow change.",
}


def forecast(
    name: str, x: Floats, y: Ints, newest: NDArray[np.bool_], later: Floats, config: TrainingConfig
) -> Floats:
    """Chance of fraud for later rows, from a candidate trained on earlier rows."""
    if name == "latest month only":
        with threadpool_limits(config.threads):
            model = fit_trees(x[newest], y[newest], config)
            return np.asarray(model.predict_proba(later)[:, 1], dtype=np.float64)
    kinds = {"random forest": RandomForestClassifier, "extra trees": ExtraTreesClassifier}
    preparation = Preparation.fit(x)
    # 300 trees of depth 16 are the DAUNT paper's settings for its random forest.
    forest = kinds[name](
        n_estimators=300,
        max_depth=16,
        min_samples_leaf=20,
        n_jobs=config.threads,
        random_state=config.seed,
    ).fit(preparation.apply(x).astype(np.float32), y)
    scores = forest.predict_proba(preparation.apply(later).astype(np.float32))[:, 1]
    return np.asarray(scores, dtype=np.float64)


def add_model(months: list[Month], scores: list[Floats]) -> list[Month]:
    return [
        replace(month, scores=np.column_stack([month.scores, extra]))
        for month, extra in zip(months, scores, strict=True)
    ]


def cost(method: Method, months: list[Month], month: int) -> float:
    past, now = months[: month - 1], months[month - 1]
    return float(1000 * case_costs(now.labels, decide(method, past, now, CAPACITY)).mean())


def try_members(
    registry: Registry,
    parts: dict[str, pa.Table],
    data: dict[int, list[Month]],
    tuned: TrainingConfig,
    source: Dataset = BAF,
) -> None:
    """Record, for each candidate, the cost of stacking with it against the trees alone."""
    tables = rolling.by_month(parts, source)
    last = max(CHOICE_MONTHS)
    trees, stacking = Method("single", model=MODEL_NAMES[0]), Method("stacking")
    kept: dict[int, list[list[Floats]]] = {seed: [] for seed in SEEDS}
    for name, why in [*CANDIDATES.items(), ("all three", "Every candidate joins at once.")]:
        plan = RunPlan(
            stage=STAGE,
            hypothesis=f"Adding '{name}' makes stacking cheaper than the trees alone on both "
            f"{source.unit}s 2 and 3. {why}",
            dataset=source.name,
            dataset_hash=source.sha256,
            split_id=source.rolling_id,
            rows=sum(tables[m].num_rows for m in range(last + 1)),
            is_sample=False,
            simulated=[f"answers known at the start of the next {source.unit}"],
            model=name,
            config={"candidate": name, "seeds": list(SEEDS), "capacity": CAPACITY},
            seed=SEEDS[0],
            threads=THREADS,
        )
        with registry.run(plan) as outcome:
            rows: list[dict[str, float]] = []
            for seed in SEEDS:
                months = data[seed][:last]
                if name == "all three":
                    joined = months
                    for extra in kept[seed]:
                        joined = add_model(joined, extra)
                else:
                    scores = []
                    for month in range(1, last + 1):
                        train = pa.concat_tables([tables[m] for m in range(month)])
                        encoder = source.encode(train)
                        newest = train[source.time].to_numpy() == month - 1
                        x, later = encoder.transform(train), encoder.transform(tables[month])
                        config = replace(tuned, seed=seed)
                        scores.append(
                            forecast(name, x, source.labels(train), newest, later, config)
                        )
                    kept[seed].append(scores)
                    joined = add_model(months, scores)
                for month in CHOICE_MONTHS:
                    now = joined[month - 1]
                    rows.append(
                        {
                            "seed": seed,
                            "month": month,
                            "trees_alone": cost(trees, months, month),
                            "stacking_before": cost(stacking, months, month),
                            "stacking_with": cost(stacking, joined, month),
                            "pr_auc": float(average_precision_score(now.labels, now.scores[:, -1])),
                        }
                    )
            means = {
                month: {
                    key: float(np.mean([r[key] for r in rows if r["month"] == month]))
                    for key in ("trees_alone", "stacking_before", "stacking_with", "pr_auc")
                }
                for month in CHOICE_MONTHS
            }
            helps = all(m["stacking_with"] < m["trees_alone"] for m in means.values())
            outcome.metrics = {"rows": rows, "means": {str(k): v for k, v in means.items()}}
            outcome.decision = "investigate" if helps else "reject"
            outcome.finding = "Helps on both months." if helps else "Does not help on both months."
        shown = {m: {k: round(v, 4) for k, v in row.items()} for m, row in means.items()}
        print(name, shown, outcome.finding, flush=True)
