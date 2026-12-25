"""Two questions on the card data. Do the trees recognise cards? Does remembering a card help?

Step 1 keeps whole cards out of training and compares that with a plain random split, in the same
weeks and in the next period. Step 2 removes the columns that work like a card's name and adds
what is known about the card's own past. Rules were written before the first run. Period 4 and
the test periods are never used. The data has no card number, so every card here is a guess.
"""

from __future__ import annotations

from collections import deque
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
from numpy.typing import NDArray
from sklearn.model_selection import StratifiedKFold
from threadpoolctl import threadpool_limits

from dissentgate import bottleneck, cards, last_round, rolling, stage3
from dissentgate.baf import DataError
from dissentgate.cards_report import card_ids
from dissentgate.consensus import Method, case_costs, decide
from dissentgate.datasets import CARDS
from dissentgate.health import CHANCE, FLAGGED, quality
from dissentgate.metrics import actions_with_review
from dissentgate.models import MODEL_NAMES, TrainingConfig, fit_trees
from dissentgate.policy import Action, Costs
from dissentgate.recorder import Registry, file_hash
from dissentgate.stage2 import RESAMPLES, flagged

Floats = NDArray[np.float64]
Ints = NDArray[np.int64]
Marks = NDArray[np.bool_]
Entry = dict[str, Any]

CAUSE_STAGE, MEMORY_STAGE, COST_STAGE = "cause-check", "memory-scores", "memory-cost"
PERIODS = stage3.CHOICE_MONTHS
FOLDS = rolling.FOLDS

# Rules, written before any run.
MAIN_CAUSE = 0.5  # recognising cards must explain more than this share of the fall, in every seed
SAVING = 0.03  # clean facts plus memory must cost this much less than the best trees, both periods

# Columns that work like a name: the card's number range, bank and home area. Their raw values,
# yes/no columns and counts all go. card3 and addr2 stand for whole countries, so they stay.
NAMES_A_CARD = ("card1", "card2", "card5", "addr1")
MEMORY = (
    "payments in the last 26 days",
    "payments in the last day",
    "payments in the last hour",
    "days since the last payment",
    "highest suspicion in the last 7 days",
    "suspicion of the last payment",
    "confirmed fraud on this card in the period before",
    "confirmed fraud on this card group in the period before",
)
MAIN = "clean facts and memory"
ARMS = {  # which facts, and whether memory is added
    MAIN: (True, True),
    "all facts and memory": (False, True),
    "clean facts only": (True, False),
}
SHUFFLED = "shuffled answers"


def finer_cards(table: pa.Table) -> Ints:
    """A closer guess at one card: the card group, split by the day the card was first used.

    D1 appears to count the days since then. This way of finding cards became known in the
    Kaggle competition. Payments without D1 stay together per card group.
    """
    first = cards.numbers(table, "D1")
    today = (table[cards.SECONDS].to_numpy() // cards.DAY).astype(np.float64)
    start = np.where(np.isnan(first), -1e6, today - first)
    pairs = np.column_stack([card_ids(table).astype(np.float64), start])
    return np.asarray(np.unique(pairs, axis=0, return_inverse=True)[1], dtype=np.int64).ravel()


def clean_columns(names: list[str]) -> Marks:
    """True for every column that does not work like a card's name."""
    base = [n.split("=")[0].removesuffix(" seen before") for n in names]
    return np.array([b not in NAMES_A_CARD for b in base])


def remember(card: Ints, seconds: Ints, suspicion: Floats) -> Floats:
    """The first six memory columns. Rows must be in time order; only earlier rows are used."""
    result = np.full((len(card), 6), np.nan)
    result[:, :3] = 0
    past: dict[int, deque[tuple[float, float]]] = {}
    days = seconds / cards.DAY
    for i, (key, now) in enumerate(zip(card.tolist(), days.tolist(), strict=True)):
        history = past.setdefault(key, deque())
        while history and now - history[0][0] > cards.PERIOD_DAYS:
            history.popleft()
        if history:
            result[i, 0] = len(history)
            result[i, 3] = now - history[-1][0]
            result[i, 5] = history[-1][1]
            highest = -np.inf
            for when, score in reversed(history):
                age = now - when
                if age > 7:
                    break
                highest = max(highest, score)
                result[i, 1] += age <= 1
                result[i, 2] += age <= 1 / 24
            if highest > -np.inf:
                result[i, 4] = highest
        history.append((now, float(suspicion[i])))
    return result


def confirmed(card: Ints, period: Ints, y: Ints) -> Floats:
    """Frauds on the same card in the period before. Unknown, so empty, for the first period.

    Answers arrive at the start of the next period, so nothing newer may be used.
    """
    result = np.full(len(card), np.nan)
    for p in range(int(period.min()) + 1, int(period.max()) + 1):
        now = period == p
        counts = np.bincount(card[(period == p - 1) & (y == 1)], minlength=int(card.max()) + 1)
        result[now] = counts[card[now]]
    return result


def fold_scores(x: Floats, y: Ints, fold: Ints, config: TrainingConfig) -> Floats:
    """Score every row, also later ones, with trees that were not trained on its fold.

    `y` holds the answers of the training rows, which come first in `x`.
    """
    scores = np.empty(len(x))
    train = np.arange(len(x)) < len(y)
    for k in range(FOLDS):
        inside, asked = train & (fold != k), fold == k
        scores[asked] = _trees(x[inside], y[inside[: len(y)]], x[asked], config)
    return scores


def _trees(
    x: Floats, y: Ints, later: Floats, config: TrainingConfig, weights: Floats | None = None
) -> Floats:
    model = fit_trees(x, y, config, weights)
    with threadpool_limits(config.threads):
        return np.asarray(model.predict_proba(later)[:, 1], dtype=np.float64)


def cause_share(values: dict[str, float]) -> float:
    """Part of the fall from the easiest to the hardest case that knowing the card explains.

    The effect of the card is measured in the same weeks and in the next period, then averaged.
    """
    known, unknown = values["same weeks, card known"], values["same weeks, card kept out"]
    later, hardest = values["next period, card known"], values["next period, card kept out"]
    return ((known - unknown) + (later - hardest)) / (2 * (known - hardest))


def _tables(parts: dict[str, pa.Table], period: int) -> tuple[pa.Table, pa.Table]:
    """Every row up to `period`, and the training rows before it."""
    tables = rolling.by_month(parts, CARDS)
    train = pa.concat_tables([tables[p] for p in range(period)])
    return pa.concat_tables([train, tables[period]]), train


def _path(folder: Path, seed: int, period: int, name: str) -> Path:
    return folder / f"seed{seed}-{name.replace(' ', '-')}{period}.npz"


def cause(
    registry: Registry, parts: dict[str, pa.Table], tuned: TrainingConfig, folder: Path
) -> None:
    """Step 1. All four scores come from trees with the same number of training rows."""
    entries = registry.log.verify()
    for period in PERIODS:
        whole, train = _tables(parts, period)
        x, y = CARDS.encode(train).transform(whole), CARDS.labels(train)
        answers, card = CARDS.labels(whole)[len(y) :], card_ids(whole)
        for seed in stage3.SEEDS:
            config = replace(tuned, seed=seed)
            plan = stage3._plan(
                entries,
                CAUSE_STAGE,
                "Recognising cards explains more than half of the fall in PR-AUC between new "
                "rows of the same weeks and the next period with the card unknown.",
                {**asdict(config), "month": period, "folds": FOLDS},
                CARDS,
            )
            with registry.run(replace(plan, seed=seed, model=MODEL_NAMES[0])) as outcome:
                rng = np.random.default_rng(seed)
                by_row = rng.permutation(len(x)) % FOLDS
                by_card = (rng.permutation(int(card.max()) + 1) % FOLDS)[card]
                known = fold_scores(x, y, by_row, config)
                unknown = fold_scores(x, y, by_card, config)
                measured = {
                    "same weeks, card known": quality(y, known[: len(y)]),
                    "same weeks, card kept out": quality(y, unknown[: len(y)]),
                    "next period, card known": quality(answers, known[len(y) :]),
                    "next period, card kept out": quality(answers, unknown[len(y) :]),
                }
                path = _path(folder, seed, period, "kept-out")
                # Step 2 uses these as suspicion: no answer of a card ever shaped its own scores.
                np.savez(path, scores=unknown)
                share = {
                    m: cause_share({k: v[m] for k, v in measured.items()})
                    for m in ("pr_auc", "roc_auc")
                }
                outcome.metrics = {
                    "measured": measured,
                    "share_explained_by_cards": share,
                    "fraud_rate": {"same weeks": float(y.mean()), "next": float(answers.mean())},
                    "file_sha256": file_hash(path),
                }
                outcome.finding = f"Knowing the card explains {share['pr_auc']:.0%} of the fall."
            print(
                f"seed {seed} period {period}:",
                {k: round(v["pr_auc"], 3) for k, v in measured.items()},
                outcome.finding,
                flush=True,
            )


def _saved(entries: list[Entry], stage: str, path: Path, **wanted: Any) -> dict[str, Floats]:
    """A saved file, only if it is the one in the record."""
    hashes = [
        e["metrics"]["file_sha256"]
        for e in CARDS.runs(entries)
        if e["stage"] == stage
        and e["status"] == "completed"
        and all((e["seed"] if k == "seed" else e["config"][k]) == v for k, v in wanted.items())
    ]
    if not hashes or not path.exists() or file_hash(path) != hashes[-1]:
        raise DataError(f"{path} is missing or differs from the record")
    with np.load(path, allow_pickle=False) as stored:
        return {name: stored[name] for name in stored.files}


def memory_scores(
    registry: Registry, parts: dict[str, pa.Table], tuned: TrainingConfig, folder: Path
) -> None:
    """Step 2. Train the trees again on other facts, with the recorded settings."""
    entries = registry.log.verify()
    for period in PERIODS:
        whole, train = _tables(parts, period)
        encoder = CARDS.encode(train)
        x, y = encoder.transform(whole), CARDS.labels(train)
        labels, group, card = CARDS.labels(whole), card_ids(whole), finer_cards(whole)
        answers, keep = labels[len(y) :], clean_columns(encoder.names)
        when, seconds = whole[cards.TIME].to_numpy(), whole[cards.SECONDS].to_numpy()
        for seed in stage3.SEEDS:
            config = replace(tuned, seed=seed)
            suspicion = _saved(
                entries,
                CAUSE_STAGE,
                _path(folder, seed, period, "kept-out"),
                seed=seed,
                month=period,
            )["scores"]
            recent = remember(card, seconds, suspicion)
            extra = [(SHUFFLED, ARMS[MAIN])] if seed == 0 and period == max(PERIODS) else []
            for arm, (clean, memory) in [*ARMS.items(), *extra]:
                plan = stage3._plan(
                    entries,
                    MEMORY_STAGE,
                    "Without facts that name a card and with a memory of its past, the trees "
                    f"cost at least {SAVING:.0%} less on both periods. With shuffled answers "
                    "they learn nothing.",
                    {
                        **asdict(config),
                        "month": period,
                        "arm": arm,
                        "clean": clean,
                        "memory": list(MEMORY) if memory else [],
                    },
                    CARDS,
                )
                with registry.run(replace(plan, seed=seed, model=MODEL_NAMES[0])) as outcome:
                    learned = labels.copy()
                    if arm == SHUFFLED:
                        learned[: len(y)] = np.random.default_rng(seed).permutation(y)
                    used = x[:, keep] if clean else x
                    if memory:
                        old = [confirmed(k, when, learned) for k in (card, group)]
                        used = np.column_stack([used, recent, *old])
                    seen, later = used[: len(y)], used[len(y) :]
                    told = learned[: len(y)]
                    scores = _trees(seen, told, later, config)
                    saved = {"scores": scores, "labels": answers}
                    if arm == MAIN:
                        # Corrections are learned as for the recorded trees, from the same folds.
                        unseen = np.empty(len(y))
                        folds = StratifiedKFold(FOLDS, shuffle=True, random_state=seed)
                        for inside, outside in folds.split(seen, told):
                            unseen[outside] = _trees(
                                seen[inside], told[inside], seen[outside], config
                            )
                        saved["unseen"] = unseen
                    path = _path(folder, seed, period, arm)
                    np.savez(path, **saved)  # type: ignore[arg-type]
                    outcome.metrics = {
                        **quality(answers, scores),
                        "fraud_rate": float(answers.mean()),
                        "columns": used.shape[1],
                        "file_sha256": file_hash(path),
                    }
                    if arm == SHUFFLED:
                        learns = outcome.metrics["pr_auc"] >= CHANCE * answers.mean()
                        outcome.finding = "It learned something!" if learns else "At chance level."
                    else:
                        outcome.finding = "Scores saved."
                shown = round(outcome.metrics["pr_auc"], 4)
                print(f"seed {seed} period {period} {arm}: {shown}", flush=True)


def first_or_repeat(group: Ints, y: Ints) -> tuple[Marks, Marks]:
    """Frauds with no earlier fraud on the same card group, and the others. In time order."""
    seen: set[int] = set()
    repeat = np.zeros(len(y), dtype=bool)
    for i in np.flatnonzero(y == 1):
        repeat[i] = int(group[i]) in seen
        seen.add(int(group[i]))
    return (y == 1) & ~repeat, repeat


def _share(marked: Marks) -> float | None:
    return float(marked.mean()) if len(marked) else None


def saving_range(before: Floats, after: Floats, card: Ints) -> list[float]:
    """95% range of the share saved, drawing whole card groups again and again."""
    _, place = np.unique(card, return_inverse=True)
    totals = np.column_stack([np.bincount(place, w) for w in (before, after)])
    rng, savings = np.random.default_rng(0), []
    for _ in range(RESAMPLES):
        drawn = rng.multinomial(len(totals), np.full(len(totals), 1 / len(totals)))
        old, new = drawn @ totals
        savings.append(1 - new / old)
    return [float(v) for v in np.quantile(savings, [0.025, 0.975])]


def passed(before: dict[str, list[float]], after: dict[str, list[float]]) -> bool:
    """The rule: at least 3% cheaper on both periods, averaged over the seeds."""
    return all(np.mean(after[p]) <= (1 - SAVING) * np.mean(before[p]) for p in before)


def costs(registry: Registry, parts: dict[str, pa.Table], folder: Path) -> None:
    """What each version costs, with the settings the best recorded trees already had."""
    entries = registry.log.verify()
    method = Method(**last_round.best_costs(entries)["trees"]["config"]["method"])
    data = bottleneck.load_repaired(entries, parts, folder)
    recorded = [
        e
        for e in CARDS.runs(entries)
        if e["stage"] == bottleneck.SPLIT_STAGE and e["config"]["repaired"]
    ][-1]["metrics"]["cost_per_1000"][bottleneck.STRONGEST]
    plan = stage3._plan(
        entries,
        COST_STAGE,
        f"Clean facts and memory cost at least {SAVING:.0%} less than the best recorded trees on "
        "both periods, with the same correction and the same reviews.",
        {"method": asdict(method), "arms": list(ARMS), "capacity": stage3.CAPACITY},
        CARDS,
    )
    with registry.run(plan) as outcome, threadpool_limits(stage3.THREADS):
        versions = ("all facts", *ARMS)
        plain: dict[str, dict[str, list[float]]] = {
            v: {str(p): [] for p in PERIODS} for v in versions
        }
        best: dict[str, dict[str, list[float]]] = {
            v: {str(p): [] for p in PERIODS} for v in ("all facts", MAIN)
        }
        caught: list[dict[str, Any]] = []
        ranges: dict[str, list[float]] = {}
        blocked: dict[str, dict[str, list[float]]] = {
            str(p): {v: [] for v in best} for p in PERIODS
        }
        for period in PERIODS:
            whole, train = _tables(parts, period)
            y, group = CARDS.labels(whole), card_ids(whole)
            new = np.arange(len(y)) >= len(train)
            first, repeat = (m[new] for m in first_or_repeat(group, y))
            totals = {v: np.zeros(int(new.sum())) for v in best}
            for seed in stage3.SEEDS:
                past, now = data[seed, period]
                files = {
                    arm: _saved(
                        entries,
                        MEMORY_STAGE,
                        _path(folder, seed, period, arm),
                        seed=seed,
                        month=period,
                        arm=arm,
                    )
                    for arm in ARMS
                }
                if any(not np.array_equal(f["labels"], now.labels) for f in files.values()):
                    raise DataError(f"period {period}: scores and data are not in the same order")
                scores = {
                    "all facts": now.scores[:, 0],
                    **{arm: f["scores"] for arm, f in files.items()},
                }
                for name, p in scores.items():
                    actions = actions_with_review(p, stage3.CAPACITY, Costs())
                    plain[name][str(period)].append(bottleneck._cost(now.labels, actions))
                    marked = flagged(p, FLAGGED)
                    caught.append(
                        {
                            "version": name,
                            "period": period,
                            "seed": seed,
                            "pr_auc": quality(now.labels, p)["pr_auc"],
                            "first fraud on a card": _share(marked[first]),
                            "repeat fraud on a card": _share(marked[repeat]),
                        }
                    )
                ends = np.cumsum([len(m.labels) for m in past])[:-1]
                before = np.split(files[MAIN]["unseen"], ends)
                trees_only = {
                    "all facts": (past, now),
                    MAIN: (
                        [
                            replace(m, scores=np.column_stack([s, m.scores[:, 1:]]))
                            for m, s in zip(past, before, strict=True)
                        ],
                        replace(
                            now,
                            scores=np.column_stack([files[MAIN]["scores"], now.scores[:, 1:]]),
                        ),
                    ),
                }
                for name, (earlier, current) in trees_only.items():
                    actions = decide(method, earlier, current, stage3.CAPACITY)
                    each = case_costs(now.labels, actions)
                    best[name][str(period)].append(float(1000 * each.mean()))
                    totals[name] += each
                    wrong = (actions == Action.BLOCK) & (now.labels == 0)
                    blocked[str(period)][name].append(float(wrong.sum() / (now.labels == 0).sum()))
            if not np.allclose(best["all facts"][str(period)], recorded[str(period)]):
                raise DataError("the recorded cost of the best trees was not repeated")
            ranges[str(period)] = saving_range(totals["all facts"], totals[MAIN], group[new])
        outcome.metrics = {
            "cost_per_1000": best,
            "cost_as_they_are": plain,
            "saving_range": ranges,
            "honest_blocked": blocked,
            "caught": caught,
            "first_frauds_and_repeats": "by card group, from the start of the data",
        }
        held = passed(best["all facts"], best[MAIN])
        outcome.decision = "keep" if held else "reject"
        outcome.finding = (
            f"At least {SAVING:.0%} cheaper on both periods: {'yes' if held else 'no'}."
        )
    for table in (best, plain):
        print({v: {p: round(float(np.mean(c)), 1) for p, c in t.items()} for v, t in table.items()})
    print(ranges, outcome.finding, flush=True)
