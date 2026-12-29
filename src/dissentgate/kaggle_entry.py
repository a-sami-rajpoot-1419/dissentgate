"""A late entry for the IEEE-CIS competition: boosted trees with card memory, nothing tuned.

`rehearse` copies the shape of the competition inside the labelled file: learn, skip a month, then
judge later payments once. `enter` learns from every labelled payment and writes the file for
Kaggle. It uploads nothing. The rules are in docs/DECISIONS.md. No row is printed or logged.
"""

from __future__ import annotations

import csv
import io
import zipfile
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
from numpy.typing import NDArray
from sklearn.metrics import roc_auc_score
from threadpoolctl import threadpool_limits

from dissentgate import cards, stage2
from dissentgate.baf import DataError
from dissentgate.card_memory import MEMORY, clean_columns, finer_cards, fold_scores, remember
from dissentgate.cards_report import card_ids
from dissentgate.datasets import CARDS
from dissentgate.health import quality
from dissentgate.models import MODEL_NAMES, TrainingConfig, fit_trees
from dissentgate.recorder import Registry, RunPlan, TestLooks, file_hash
from dissentgate.trees import sigmoid

Floats = NDArray[np.float64]
Ints = NDArray[np.int64]

STAGE = "kaggle-entry"
SEEDS = (0, 1, 2, 3, 4)
LEARN, JUDGE = (0, 1, 2, 3), (5, 6)  # rehearsal; period 4 is the skipped month
FLOOR = 0.85  # a ROC AUC below this in the rehearsal means a fault, not a weak model
RESAMPLES = 300
# Kaggle gives no answers for its own payments, so the two facts about confirmed fraud are left out.
USED_MEMORY = MEMORY[:6]
PLAIN, WITH_MEMORY = "all facts, no memory", "clean facts and memory"
FILES = {WITH_MEMORY: "entry.csv", PLAIN: "entry-without-memory.csv"}  # the first is the agreed one

TEST = cards.Source(
    {
        "test_transaction.csv": cards.Member(
            "2a8e51f1d335a86025d2b7f45beb9b78d0ab1edd726ef531d8b71a8a0065c011", 613_194_934
        ),
        "test_identity.csv": cards.Member(
            "3e5978cb13ca5e72f52babc4349ae0125e14b87ca8bfabe952ab67bb4ff1e10b", 25_797_161
        ),
        "sample_submission.csv": cards.Member(
            "50d7e0d6fcfc6e498efc297001f252101512ccdcb34aefbde6db98f8242a3626", 6_080_314
        ),
    },
    rows=506_691,
)


def read_test(raw: Path, source: cards.Source = TEST) -> tuple[pa.Table, Ints]:
    """Kaggle's own payments in time order, and the payment numbers in the order Kaggle wants."""
    cards.check_file(raw, source)
    with zipfile.ZipFile(raw) as archive:
        payments, identity, wanted = (cards._read_csv(archive, name) for name in source.members)
    # The two files spell these columns differently.
    identity = identity.rename_columns([n.replace("id-", "id_") for n in identity.column_names])
    table = payments.join(identity, keys=cards.KEY, join_type="left outer")
    table = table.sort_by([(cards.SECONDS, "ascending"), (cards.KEY, "ascending")])
    order = np.asarray(wanted[cards.KEY].to_numpy(), dtype=np.int64)
    if table.num_rows != source.rows or not np.array_equal(
        np.sort(table[cards.KEY].to_numpy()), np.sort(order)
    ):
        raise DataError("the payments and the sample entry do not match")
    return table, order


def make_scores(train: pa.Table, later: pa.Table, tuned: TrainingConfig) -> dict[str, Floats]:
    """Chance of fraud for the later payments: the average log-odds of the five seeds."""
    drop = [n for n in (cards.LABEL, cards.TIME, cards.KEY) if n in later.column_names]
    y = CARDS.labels(train)
    known = train.drop_columns([cards.LABEL, cards.TIME])
    whole = pa.concat_tables([known, later.drop_columns(drop)], promote_options="permissive")
    whole = whole.combine_chunks()
    seconds = np.asarray(whole[cards.SECONDS].to_numpy(), dtype=np.int64)
    if (np.diff(seconds) < 0).any():
        raise DataError("the payments are not in time order")
    encoder = cards.Encoder.fit(whole.slice(0, len(y)))
    x = encoder.transform(whole)
    keep, group, card = clean_columns(encoder.names), card_ids(whole), finer_cards(whole)
    del whole  # as large as the facts themselves
    total = {name: np.zeros(len(x) - len(y)) for name in (WITH_MEMORY, PLAIN)}
    for seed in SEEDS:
        config = replace(tuned, seed=seed)
        # The same folds as in the recorded study: whole cards are kept out of their own suspicion.
        fold = (np.random.default_rng(seed).permutation(int(group.max()) + 1) % 3)[group]
        recent = remember(card, seconds, fold_scores(x, y, fold, config))
        for name in total:
            facts = x if name == PLAIN else np.column_stack([x[:, keep], recent])
            model = fit_trees(facts[: len(y)], y, config)
            with threadpool_limits(config.threads):
                total[name] += model.decision_function(facts[len(y) :]) / len(SEEDS)
        print(f"seed {seed} done", flush=True)
    return {name: sigmoid(values) for name, values in total.items()}


def gain_range(y: Ints, before: Floats, after: Floats, card: Ints) -> list[float]:
    """95% range of the gain in ROC AUC, drawing whole card groups again and again."""
    _, place = np.unique(card, return_inverse=True)
    cards_seen, rng, gains = int(place.max()) + 1, np.random.default_rng(0), []
    for _ in range(RESAMPLES):
        times = np.bincount(rng.integers(cards_seen, size=cards_seen), minlength=cards_seen)[place]
        gains.append(
            roc_auc_score(y, after, sample_weight=times)
            - roc_auc_score(y, before, sample_weight=times)
        )
    return [float(v) for v in np.quantile(gains, [0.025, 0.975])]


def entry_file(numbers: Ints, chance: Floats, order: Ints) -> str:
    """The file Kaggle expects, in the order of its own sample."""
    if not (np.isfinite(chance).all() and (chance >= 0).all() and (chance <= 1).all()):
        raise DataError("a chance of fraud is missing or outside 0 to 1")
    at = np.argsort(numbers)
    sorted_numbers = numbers[at]
    place = np.minimum(np.searchsorted(sorted_numbers, order), len(at) - 1)
    if len(numbers) != len(order) or not np.array_equal(sorted_numbers[place], order):
        raise DataError("the entry does not cover Kaggle's payments")
    text = io.StringIO()
    writer = csv.writer(text, lineterminator="\n")
    writer.writerow([cards.KEY, cards.LABEL])
    writer.writerows(zip(order.tolist(), chance[at][place].tolist(), strict=True))
    return text.getvalue()


def run(
    registry: Registry,
    looks: TestLooks,
    prepared: Path,
    raw: Path,
    folder: Path,
    step: str,
    approved_by: str,
    source: cards.Source = cards.BASE,
    test: cards.Source = TEST,
) -> None:
    entries = registry.log.verify()
    tuned = stage2.tuned_config(entries, source=CARDS)
    if step == "enter" and not any(
        e["stage"] == STAGE and e["status"] == "completed" and e["metrics"].get("sound")
        for e in entries
    ):
        raise DataError("rehearse first; the rehearsal must be sound")
    plan = RunPlan(
        stage=STAGE,
        hypothesis="Trees with card memory, untuned, hold up on later payments after a month "
        "without answers, and beat the same trees without memory.",
        dataset=CARDS.name,
        dataset_hash=CARDS.sha256,
        split_id=f"cards-kaggle-{step}",
        rows=source.rows + (test.rows if step == "enter" else 0),
        is_sample=False,
        simulated=[],
        model=MODEL_NAMES[0],
        config={**asdict(tuned), "step": step, "seeds": list(SEEDS), "memory": list(USED_MEMORY)},
        seed=SEEDS[0],
        threads=tuned.threads,
    )
    version = "trees with card memory, recorded settings"
    parts = cards.load_everything(
        prepared,
        looks,
        approved_by=approved_by,
        reason=f"late Kaggle entry: {step}",
        version=version,
        source=source,
    )
    with registry.run(plan) as outcome:
        metrics: dict[str, Any] = {"step": step}
        if step == "rehearse":
            train = pa.concat_tables([parts[p] for p in LEARN])
            later = pa.concat_tables([parts[p] for p in JUDGE])
            made, y = make_scores(train, later, tuned), CARDS.labels(later)
            when, group = later[cards.TIME].to_numpy(), card_ids(later)
            metrics["results"] = {
                name: {
                    "all": quality(y, p),
                    **{f"period {k}": quality(y[when == k], p[when == k]) for k in JUDGE},
                }
                for name, p in made.items()
            }
            metrics["fraud_rate"] = float(y.mean())
            metrics["gain_range"] = gain_range(y, made[PLAIN], made[WITH_MEMORY], group)
            reached = metrics["results"][WITH_MEMORY]["all"]["roc_auc"]
            metrics["sound"] = bool(reached >= FLOOR)
            outcome.finding = f"Rehearsal ROC AUC {reached:.4f} with memory."
        else:
            table, order = read_test(raw, test)
            train = pa.concat_tables([parts[p] for p in sorted(parts)])
            made = make_scores(train, table, tuned)
            numbers = np.asarray(table[cards.KEY].to_numpy(), dtype=np.int64)
            folder.mkdir(parents=True, exist_ok=True)
            metrics["payments"], metrics["files"] = len(order), {}
            for name, chance in made.items():
                path = folder / FILES[name]
                path.write_text(entry_file(numbers, chance, order))
                path.chmod(0o600)
                metrics["files"][FILES[name]] = {
                    "model": name,
                    "average chance": float(chance.mean()),
                    "file_sha256": file_hash(path),
                }
            outcome.finding = "Entry files written. Nothing was uploaded."
        outcome.metrics = metrics
    print(outcome.metrics, outcome.finding, flush=True)
