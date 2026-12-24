"""Stage 3, round 4, card data only: learn every correction from equally strong models.

Rounds 1 to 3 learned corrections and weights from past forecasts. Those came from models trained
on fewer periods, so the corrections fitted the next model badly. Here they are learned from
training rows that each model had not seen, as DAUNT does. Nothing else changes.
"""

from __future__ import annotations

from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
from numpy.typing import NDArray
from sklearn.linear_model import LogisticRegression
from threadpoolctl import threadpool_limits

from dissentgate import rolling, stage3
from dissentgate.baf import DataError
from dissentgate.consensus import Method, Month, case_costs, decide
from dissentgate.datasets import CARDS, Dataset
from dissentgate.models import MODEL_NAMES, TrainingConfig
from dissentgate.recorder import Registry, file_hash

Floats = NDArray[np.float64]
Entry = dict[str, Any]

SCORES_STAGE, SEARCH_STAGE = "3-unseen-scores", "3-last-search"
PERIODS = stage3.CHOICE_MONTHS
FAMILIES = ("raw", *stage3.FAMILIES)


def candidates(family: str, stacking: Method | None = None) -> list[Method]:
    """The same tries as before, plus the trees exactly as they are."""
    if family == "raw":
        return [Method("raw", model=MODEL_NAMES[0])]
    return stage3.candidates(family, stacking)


def _path(folder: Path, seed: int, period: int) -> Path:
    return folder / f"seed{seed}-unseen{period}.npz"


def make_unseen(
    registry: Registry,
    parts: dict[str, pa.Table],
    tuned: TrainingConfig,
    folder: Path,
    source: Dataset = CARDS,
) -> None:
    """Score the training rows of periods 2 and 3 with models that had not seen them."""
    entries = registry.log.verify()
    tables = rolling.by_month(parts, source)
    months = stage3.load_months(entries, parts, folder, last=max(PERIODS), source=source)
    for seed in stage3.SEEDS:
        for period in PERIODS:
            config = replace(tuned, seed=seed)
            train = pa.concat_tables([tables[m] for m in range(period)])
            x, y = source.encode(train).transform(train), source.labels(train)
            plan = stage3._plan(
                entries,
                SCORES_STAGE,
                f"Scores for the training rows of {source.unit} {period}, from models that had "
                "not seen them. They must rebuild the recorded DAUNT score.",
                {**asdict(config), "month": period, "folds": rolling.FOLDS},
                source,
            )
            with registry.run(replace(plan, seed=seed)) as outcome:
                unseen = rolling.unseen_scores(x, y, config)
                now = months[seed][period - 1]
                rebuilt = LogisticRegression().fit(unseen, y).predict_proba(now.scores)[:, 1]
                if now.daunt is None:
                    raise DataError(f"{source.unit} {period} has no DAUNT score to rebuild")
                gap = float(np.abs(rebuilt - now.daunt).max())
                if gap > 1e-6:
                    raise DataError(f"DAUNT was not rebuilt: largest difference {gap:.2g}")
                path = _path(folder, seed, period)
                np.savez(path, unseen=unseen, labels=y)
                outcome.metrics = {"file_sha256": file_hash(path), "largest_daunt_gap": gap}
                outcome.finding, outcome.decision = "Scores saved; DAUNT rebuilt.", "keep"
            print(f"seed {seed} {source.unit} {period}: DAUNT gap {gap:.1g}", flush=True)


def load_unseen(
    entries: list[Entry], parts: dict[str, pa.Table], folder: Path, source: Dataset = CARDS
) -> dict[tuple[int, int], tuple[list[Month], Month]]:
    """For each seed and period: the training rows per period, and the period to decide on."""
    tables = rolling.by_month(parts, source)
    encoder = source.encode(tables[0])
    context = {m: encoder.transform(tables[m]) for m in range(max(PERIODS))}
    months = stage3.load_months(entries, parts, folder, last=max(PERIODS), source=source)
    hashes = {
        (e["seed"], e["config"]["month"]): e["metrics"]["file_sha256"]
        for e in source.runs(entries)
        if e["stage"] == SCORES_STAGE and e["status"] == "completed"
    }
    result = {}
    for seed in stage3.SEEDS:
        for period in PERIODS:
            path = _path(folder, seed, period)
            if not path.exists() or file_hash(path) != hashes.get((seed, period)):
                raise DataError(f"{path} is missing or differs from the record")
            with np.load(path, allow_pickle=False) as stored:
                unseen, labels = stored["unseen"], stored["labels"].astype(np.int64)
            past, start = [], 0
            for m in range(period):
                rows = slice(start, start + len(tables[m]))
                if not np.array_equal(labels[rows], source.labels(tables[m])):
                    raise DataError(f"{path}: scores and data are not in the same order")
                past.append(Month(unseen[rows], labels[rows], context[m]))
                start = rows.stop
            result[seed, period] = (past, months[seed][period - 1])
    return result


def passed(costs: dict[str, dict[str, list[float]]]) -> list[str]:
    """The rule written before the runs: cheaper than the trees with and without correction, on
    both periods, averaged over seeds."""
    mean = {k: {p: np.mean(v[str(p)]) for p in PERIODS} for k, v in costs.items()}
    return [
        family
        for family in ("stacking", "ours")
        if all(mean[family][p] < min(mean["raw"][p], mean["trees"][p]) for p in PERIODS)
    ]


def best_costs(entries: list[Entry], source: Dataset = CARDS) -> dict[str, Entry]:
    """The best recorded try of each family, and of the corrected trees. Raises if incomplete."""
    done = [
        e for e in source.runs(entries) if e["stage"] == SEARCH_STAGE and e["status"] == "completed"
    ]
    best: dict[str, Entry] = {}
    for family in FAMILIES:
        tries = [e for e in done if e["config"]["family"] == family]
        chosen = Method(**best["stacking"]["config"]["method"]) if "stacking" in best else None
        if len(tries) != len(candidates(family, chosen)):
            raise RuntimeError(f"{family}: the search is incomplete ({len(tries)} tries)")
        best[family] = min(tries, key=lambda e: e["metrics"]["average"])
        if family == "single":
            trees = [e for e in tries if e["config"]["method"]["model"] == MODEL_NAMES[0]]
            best["trees"] = min(trees, key=lambda e: e["metrics"]["average"])
    return best


def search(
    registry: Registry, parts: dict[str, pa.Table], folder: Path, source: Dataset = CARDS
) -> None:
    """Try every setting on periods 2 and 3 and apply the rule. Period 4 is not loaded."""
    entries = registry.log.verify()
    data = load_unseen(entries, parts, folder, source)
    chosen: dict[str, Method] = {}
    for family in FAMILIES:
        tries = candidates(family, chosen.get("stacking"))
        best = np.inf
        for number, method in enumerate(tries, 1):
            plan = stage3._plan(
                entries,
                SEARCH_STAGE,
                f"{family}, setting {number} of {len(tries)}, with corrections learned from "
                "unseen training rows. Lowest average cost with 5% reviewed wins.",
                {"family": family, "method": asdict(method), "capacity": stage3.CAPACITY},
                source,
            )
            with registry.run(plan) as outcome, threadpool_limits(stage3.THREADS):
                costs: dict[str, list[float]] = {str(p): [] for p in PERIODS}
                for (_, period), (past, now) in data.items():
                    actions = decide(method, past, now, stage3.CAPACITY)
                    costs[str(period)].append(float(1000 * case_costs(now.labels, actions).mean()))
                average = float(np.mean(list(costs.values())))
                outcome.metrics = {"cost_per_1000": costs, "average": average}
                outcome.decision = "keep" if average < best else "reject"
                outcome.finding = "Best so far." if average < best else "Not better."
            if average < best:
                best, chosen[family] = average, method
            shown = {p: round(float(np.mean(c)), 1) for p, c in costs.items()}
            print(f"{family} {number}/{len(tries)}: {average:.1f} {shown}", flush=True)
    found = best_costs(registry.log.verify(), source)
    held = passed({k: e["metrics"]["cost_per_1000"] for k, e in found.items()})
    print(f"Rule met by: {held or 'none'}", flush=True)
