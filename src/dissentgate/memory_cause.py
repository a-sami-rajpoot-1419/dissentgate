"""Why did card memory win in our own tests and lose on Kaggle?

Three things differed: fresh fraud answers, facts that name a card, and a month without data before
the test. Every mix of the three is tried on the same payments, so each can be put back alone.
Rules were written before the run, in docs/DECISIONS.md. This explains a known loss on data already
used. It is not a new test of the model.
"""

from __future__ import annotations

from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
from numpy.typing import NDArray
from sklearn.metrics import roc_auc_score
from threadpoolctl import threadpool_limits

from dissentgate import cards, rolling
from dissentgate.baf import DataError
from dissentgate.card_memory import (
    FOLDS,
    clean_columns,
    confirmed,
    finer_cards,
    fold_scores,
    remember,
)
from dissentgate.cards_report import card_ids
from dissentgate.datasets import CARDS
from dissentgate.health import quality
from dissentgate.models import MODEL_NAMES, TrainingConfig, fit_trees
from dissentgate.recorder import Registry, RunPlan, file_hash

Floats = NDArray[np.float64]
Ints = NDArray[np.int64]
Entry = dict[str, Any]

SCORES_STAGE, VERDICT_STAGE = "memory-cause-scores", "memory-cause"
SEEDS = (0, 1, 2)
RESAMPLES = 300
PLAIN = "no memory"
ENTRY, EARLIER = "clean", "clean + answers"
ARMS = {  # which facts, whether memory is added, whether it knows last period's confirmed fraud
    PLAIN: (False, False, False),
    ENTRY: (True, True, False),
    EARLIER: (True, True, True),
    "all": (False, True, False),
    "all + answers": (False, True, True),
}
# Periods learned from, then the periods judged. A judged period right after them has no gap.
CASES = {2: (3,), 3: (3, 4), 4: (4,)}
JUDGED = (3, 4)
PARTS = ("fresh fraud answers", "facts that name a card", "no gap")


def _name(arm: str, gap: bool) -> str:
    return f"{arm} | {'gap' if gap else 'no gap'}"


def make_scores(whole: pa.Table, learned: int, config: TrainingConfig) -> dict[str, Floats]:
    """Log-odds of every arm, for each period judged after learning from the first periods."""
    period = whole[cards.TIME].to_numpy()
    answers = CARDS.labels(whole)
    first = period < learned
    y = answers[first]
    encoder = cards.Encoder.fit(whole.slice(0, len(y)))
    x, keep = encoder.transform(whole), clean_columns(encoder.names)
    group, card = card_ids(whole), finer_cards(whole)
    seconds = np.asarray(whole[cards.SECONDS].to_numpy(), dtype=np.int64)
    told = np.column_stack([confirmed(k, period, answers) for k in (card, group)])
    rng = np.random.default_rng(config.seed)
    fold = (rng.permutation(int(group.max()) + 1) % FOLDS)[group]
    suspicion = fold_scores(x, y, fold, config)
    result = {}
    # As on Kaggle, the payments of a skipped period are unknown to the memory.
    known = {p: first | (period == p) for p in CASES[learned]}
    memory = {p: remember(card[k], seconds[k], suspicion[k]) for p, k in known.items()}
    for arm, (clean, remembers, fresh) in ARMS.items():
        model = None
        for judged, rows in known.items():
            columns = [x[rows][:, keep] if clean else x[rows]]
            columns += [memory[judged]] if remembers else []
            columns += [told[rows]] if fresh else []
            facts = np.column_stack(columns)
            # The learning rows come first and are the same for every judged period.
            model = model or fit_trees(facts[: len(y)], y, config)
            with threadpool_limits(config.threads):
                result[f"{judged} {_name(arm, judged > learned)}"] = np.asarray(
                    model.decision_function(facts[len(y) :]), dtype=np.float64
                )
    return result


def effects(auc: dict[str, float]) -> dict[str, float]:
    """Gains over the trees without memory, and what each part gives back to the Kaggle entry."""
    gain = {
        _name(arm, gap): auc[_name(arm, gap)] - auc[_name(PLAIN, gap)]
        for arm in ARMS
        if arm != PLAIN
        for gap in (True, False)
    }
    entry = gain[_name(ENTRY, True)]
    return {
        **{f"gain: {name}": value for name, value in gain.items()},
        PARTS[0]: gain[_name(EARLIER, True)] - entry,
        PARTS[1]: gain[_name("all", True)] - entry,
        PARTS[2]: gain[_name(ENTRY, False)] - entry,
    }


def with_ranges(y: Ints, scores: dict[str, Floats], card: Ints) -> dict[str, dict[str, Any]]:
    """Each effect with its 95% range, drawing whole card groups again and again."""
    _, place = np.unique(card, return_inverse=True)
    count, rng, drawn = int(place.max()) + 1, np.random.default_rng(0), []
    point = effects({k: float(roc_auc_score(y, s)) for k, s in scores.items()})
    for _ in range(RESAMPLES):
        times = np.bincount(rng.integers(count, size=count), minlength=count)[place]
        drawn.append(
            effects({k: float(roc_auc_score(y, s, sample_weight=times)) for k, s in scores.items()})
        )
    return {
        name: {
            "value": value,
            "range": [float(v) for v in np.quantile([d[name] for d in drawn], [0.025, 0.975])],
        }
        for name, value in point.items()
    }


def verdict(found: dict[str, dict[str, dict[str, Any]]]) -> dict[str, Any]:
    """The written rules, applied to the effects of both periods."""

    def everywhere(name: str) -> bool:
        return all(f[name]["range"][0] > 0 for f in found.values())

    alone = dict(
        zip(
            PARTS,
            (_name(EARLIER, True), _name("all", True), _name(ENTRY, False)),
            strict=True,
        )
    )
    return {
        "loss repeated": all(f[f"gain: {_name(ENTRY, True)}"]["value"] < 0 for f in found.values()),
        "win repeated": all(
            f[f"gain: {_name(EARLIER, False)}"]["value"] > 0 for f in found.values()
        ),
        "causes": [p for p in PARTS if everywhere(p)],
        "enough alone": [p for p in PARTS if everywhere(f"gain: {alone[p]}")],
        "largest": max(PARTS, key=lambda p: np.mean([f[p]["value"] for f in found.values()])),
    }


def _plan(stage: str, config: dict[str, Any], rows: int, tuned: TrainingConfig) -> RunPlan:
    return RunPlan(
        stage=stage,
        hypothesis="Card memory lost on Kaggle because it had no fresh fraud answers.",
        dataset=CARDS.name,
        dataset_hash=CARDS.sha256,
        split_id=CARDS.rolling_id,
        rows=rows,
        is_sample=False,
        simulated=["answers known at the start of the next period"],
        model=MODEL_NAMES[0],
        config={**asdict(tuned), **config},
        seed=tuned.seed,
        threads=tuned.threads,
    )


def run(
    registry: Registry, parts: dict[str, pa.Table], tuned: TrainingConfig, folder: Path
) -> None:
    tables = rolling.by_month(parts, CARDS)
    if set(tables) != set(range(5)):
        raise DataError("this test needs periods 0 to 4 and nothing else")
    folder.mkdir(parents=True, exist_ok=True)
    total: dict[str, Floats] = {}
    for learned, judged in CASES.items():
        whole = pa.concat_tables([tables[p] for p in range(max(judged) + 1)]).combine_chunks()
        for seed in SEEDS:
            config = replace(tuned, seed=seed)
            plan = _plan(SCORES_STAGE, {"learned": learned}, whole.num_rows, config)
            with registry.run(plan) as outcome:
                made = make_scores(whole, learned, config)
                path = folder / f"cause-seed{seed}-learned{learned}.npz"
                np.savez(path, **made)  # type: ignore[arg-type]
                outcome.metrics = {
                    "quality": {
                        k: quality(CARDS.labels(tables[int(k[0])]), s) for k, s in made.items()
                    },
                    "file_sha256": file_hash(path),
                }
                outcome.finding = "Scores saved."
            for name, scores in made.items():
                total[name] = total.get(name, np.zeros(len(scores))) + scores / len(SEEDS)
            print(f"learned from {learned} periods, seed {seed}: done", flush=True)
    rows = sum(tables[p].num_rows for p in JUDGED)
    plan = _plan(VERDICT_STAGE, {"seeds": list(SEEDS), "resamples": RESAMPLES}, rows, tuned)
    with registry.run(plan) as outcome:
        found, measured = {}, {}
        for p in JUDGED:
            y = CARDS.labels(tables[p])
            joined = {k[2:]: s for k, s in total.items() if k.startswith(f"{p} ")}
            measured[str(p)] = {k: quality(y, s) for k, s in joined.items()}
            found[str(p)] = with_ranges(y, joined, card_ids(tables[p]))
        decided = verdict(found)
        outcome.metrics = {"quality": measured, "effects": found, "verdict": decided}
        outcome.finding = f"Causes by the rule: {', '.join(decided['causes']) or 'none'}."
    for key, table in found.items():
        for name, e in table.items():
            low, high = e["range"]
            print(f"period {key} {name}: {e['value']:+.4f} ({low:+.4f} to {high:+.4f})")
    print(decided, flush=True)
