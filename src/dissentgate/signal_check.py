"""Does an idea catch fraud that the trees miss, at the same number of false alarms?

First our trees must be a fair rival. Then each idea adds its one number to them, once on each half
of the people. The rules were written in docs/DECISIONS.md before the first run. The benchmark's
test years are never loaded.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pyarrow.parquet as pq

from dissentgate import history, ideas
from dissentgate.baf import DataError
from dissentgate.history import Floats, Ints, Marks, Payments, Small, minutes
from dissentgate.ideas import KEEP, Case
from dissentgate.recorder import Registry, RunPlan, file_hash

FAIR_STAGE, WHY_STAGE, CHECK_STAGE = "signal-fair-rival", "signal-why-better", "signal-check"
SEEDS = (0, 1, 2, 3, 4)
SPLIT_SEED = 2026  # which people are in which half
RATIO = 5  # honest payments flagged for each fraud caught
RESAMPLES = 1000
TOP = 20_000  # payments kept per model for the ranges; the alert line always falls far inside

# Rules, written before any run.
FAIR = 0.03  # our trees may catch at most this much less than the benchmark's boosted trees
GAIN = 0.01  # extra share of fraud caught that counts as a clear signal
SAVING = 0.03  # for Loss Ahead, which is judged by cost

PLAIN, PLACEBO, ALL = "trees", "random number", "all ideas together"
LOSS, SPEED, SUM = "Loss Ahead", "Dissent sets the speed", "Card Verdict, several members"
LIMITS = np.geomspace(0.001, 0.9, 80)


def caught(score: Floats, y: Ints, weight: Floats | None = None) -> tuple[float, float]:
    """Share of fraud caught at five false alarms per catch, and the alert line.

    The same definition as the benchmark: the lowest line that keeps the promise, ties together.
    """
    order = np.argsort(-score, kind="stable")
    s, w = score[order], np.ones(len(score)) if weight is None else weight[order]
    hits, alarms = np.cumsum(w * y[order]), np.cumsum(w * (1 - y[order]))
    fits = np.r_[s[1:] != s[:-1], True] & (hits > 0) & (alarms <= RATIO * hits)
    last = np.flatnonzero(fits)
    total = float((y if weight is None else y * weight).sum())
    return (float(hits[last[-1]]) / total, float(s[last[-1]])) if len(last) else (0.0, np.inf)


def counted(pay: Payments) -> Marks:
    """Payments the benchmark judges: every honest one, and the frauds that count."""
    return np.asarray((pay.fraud == 0) | np.isin(pay.pattern, history.COUNTED))


def draws(person: Ints, seed: int = 0) -> Floats:
    """How often each person is drawn in each resample. Whole people, as their payments go
    together."""
    people = np.unique(person)
    rng = np.random.default_rng(seed)
    times = rng.multinomial(len(people), np.full(len(people), 1 / len(people)), RESAMPLES)
    return times.astype(np.float64)


def spread(scores: list[Floats], y: Ints, person: Ints, times: Floats) -> Floats:
    """Fraud caught in every resample, averaged over seeds."""
    who, total = np.unique(person, return_inverse=True)[1], np.zeros(len(times))
    frauds = times @ np.bincount(who, y, minlength=times.shape[1])
    for score in scores:
        top = np.argsort(-score, kind="stable")[:TOP]
        s, yes, w = score[top], y[top], who[top]
        ends = np.r_[s[1:] != s[:-1], True]
        for i, drawn in enumerate(times):
            count = drawn[w]
            hits, alarms = np.cumsum(count * yes), np.cumsum(count * (1 - yes))
            fits = np.flatnonzero(ends & (hits > 0) & (alarms <= RATIO * hits))
            total[i] += hits[fits[-1]] / frauds[i] if len(fits) else 0
    return np.asarray(total / len(scores))


def interval(values: Floats) -> list[float]:
    return [float(v) for v in np.percentile(values, [2.5, 97.5])]


def zone(gains: list[float], band: list[float], needed: float = GAIN) -> str:
    """The written rule. `gains` holds each half of the people, `band` the range of the average."""
    gain = float(np.mean(gains))
    if gain <= 0 or band[1] < needed:
        return "no signal"
    if gain >= needed and band[0] > 0 and min(gains) > 0:
        return "clear signal"
    return "unclear"


def _sample(pay: Payments, start: str, end: str, seed: int) -> Marks:
    """Training rows: every fraud and a tenth of the honest payments."""
    rng = np.random.default_rng(seed)
    inside = (pay.minute >= minutes(start)) & (pay.minute < minutes(end))
    return np.asarray(inside & ((pay.fraud == 1) | (rng.random(len(pay)) < KEEP)))


def _plan(
    stage: str,
    hypothesis: str,
    prepared: Path,
    rows: int,
    config: dict[str, Any],
    corrects: str | None = None,
) -> RunPlan:
    return RunPlan(
        stage=stage,
        hypothesis=hypothesis,
        dataset=history.NAME,
        dataset_hash=file_hash(prepared),
        split_id="cardhistory-development-to-2018-06",
        rows=rows,
        is_sample=True,
        simulated=[
            "the payments and the fraud",
            f"fraud confirmed {history.LATE // history.DAY} days late in facts about a card",
            "no reviewers",
        ],
        model="boosted trees",
        corrects=corrects,
        config={**config, "seeds": list(SEEDS), "version": history.VERSION},
        seed=SEEDS[0],
        threads=ideas.THREADS,
    )


def _with_memory(case: Case, wanted: Marks) -> tuple[Small, Floats]:
    """The rival: facts plus a memory of how suspicious the card's earlier payments looked."""
    suspicion = ideas.kept_out(case, case.x, case.pay.fraud, wanted)
    return np.column_stack([case.x, history.memory(case.pay, suspicion)]), suspicion


def _facts(pay: Payments, prepared: Path, folder: Path) -> tuple[Small, list[str]]:
    """Facts for all cards, saved once and reused for as long as data and code are the same."""
    code = file_hash(Path(history.__file__))[:12]
    path = folder / f"facts-{file_hash(prepared)[:12]}-{code}.npy"
    names = history.facts(pay.take(np.arange(2)))[1]
    if not path.exists():
        folder.mkdir(parents=True, exist_ok=True)
        np.save(path, history.facts(pay)[0])
    x = np.load(path, mmap_mode="r", allow_pickle=False)
    if x.shape != (len(pay), len(names)):
        raise DataError(f"{path} does not fit the data")
    return x, names


def fair_rival(registry: Registry, prepared: Path, folder: Path, given: Path) -> None:
    """Compare our trees with the benchmark's published scores, on its own validation cards."""
    pay, held_out = history.load(prepared)
    x, names = _facts(pay, prepared, folder)
    plan = _plan(
        FAIR_STAGE,
        f"Our trees catch at most {FAIR:.0%} less than the benchmark's boosted trees.",
        prepared,
        int(held_out.sum()),
        {"train": ["2014-01-01", "2017-12-01"], "judge": "the benchmark's validation set"},
    )
    with registry.run(plan) as outcome:
        train = _sample(pay, "2014-01-01", "2017-12-01", 0)
        recent = (pay.minute >= minutes("2013-12-01")) & (train | _near(pay, train | held_out))
        case = Case(pay, x, names, train, held_out, 0)
        full, _ = _with_memory(case, recent)
        judged = held_out & counted(pay)
        y, row = pay.fraud[judged], pay.row[judged]
        ours = []
        for seed in SEEDS:
            model = ideas.trees(full[train], pay.fraud[train], case.weight[train], seed)
            ours.append(caught(ideas.chance(model, full[judged]), y)[0])
        theirs = {}
        for path in sorted(given.glob("*.parquet")):
            table = pq.read_table(path)
            ids, score = table["row_id"].to_numpy(), table["score"].to_numpy()
            order = np.argsort(ids)
            at = np.searchsorted(ids[order], row)
            if not np.array_equal(ids[order][at], row):
                raise DataError(f"{path} does not score every validation payment")
            theirs[path.stem] = caught(score[order][at].astype(np.float64), y)[0]
        rival = theirs["xgboost-geo"]
        outcome.metrics = {
            "ours": ours,
            "published": theirs,
            "frauds": int(y.sum()),
            "fair": bool(np.mean(ours) >= rival - FAIR),
        }
        outcome.finding = f"Our trees caught {np.mean(ours):.1%}, the published trees {rival:.1%}."
    print(outcome.metrics, outcome.finding, flush=True)


WITHOUT = {  # groups of facts that the published models may not have, removed to find the reason
    "all facts": (),
    "no confirmed fraud": ("confirmed fraud",),
    "no facts about the shop's other cards": history.SHOP,
    "neither, so only the card's own payments": ("confirmed fraud", *history.SHOP),
}
SHUFFLED = "shuffled answers"


def why_better(registry: Registry, prepared: Path, folder: Path) -> None:
    """Our trees beat the published ones by far. Look for a leak before believing it."""
    pay, held_out = history.load(prepared)
    x, names = _facts(pay, prepared, folder)
    judged = held_out & counted(pay)
    now, y = pay.take(judged), pay.fraud[judged]
    train = _sample(pay, "2014-01-01", "2017-12-01", 0)
    for name in (*WITHOUT, SHUFFLED):
        plan = _plan(
            WHY_STAGE,
            "The lead comes from facts the published models lack, and shuffled answers teach "
            "nothing. If not, there may be a leak.",
            prepared,
            int(held_out.sum()),
            {"arm": name, "left out": list(WITHOUT.get(name, ()))},
        )
        with registry.run(plan) as outcome:
            keep = [i for i, n in enumerate(names) if n not in WITHOUT.get(name, ())]
            used = np.flatnonzero(train | judged)
            facts, told, asked = x[used][:, keep], train[used], judged[used]
            answers = pay.fraud[used][told]
            weight = np.where(answers == 1, 1.0, 1 / KEEP)
            if name == SHUFFLED:
                order = np.random.default_rng(0).permutation(len(answers))
                answers, weight = answers[order], weight[order]
            model = ideas.trees(facts[told], answers, weight, 0)
            score = ideas.chance(model, facts[asked])
            detail = _detail(now, [score], y)
            outcome.metrics = {"caught": caught(score, y)[0], "detail": detail}
            outcome.finding = f"{name}: {outcome.metrics['caught']:.1%} caught, without memory."
        shown = {k: round(v, 3) for k, v in detail.items() if k in history.PATTERNS.values()}
        print(outcome.finding, shown, flush=True)


def _near(pay: Payments, wanted: Marks, back: int = 20) -> Marks:
    """The rows whose suspicion is needed: up to 20 earlier payments of every wanted row."""
    result = np.zeros(len(pay), dtype=bool)
    rows = np.flatnonzero(wanted)
    for lag in range(1, back + 1):
        old = rows[rows >= lag] - lag
        ok = (pay.card[old] == pay.card[old + lag]) & (
            pay.minute[old + lag] - pay.minute[old] <= ideas.WEEK
        )
        result[old[ok]] = True
    return result


def numbers(case: Case, suspicion: Floats, leak: Floats) -> dict[str, Floats]:
    """One number per idea for every training and judged payment."""
    wanted = case.train | case.judge
    recent = np.isfinite(suspicion)
    pay = case.pay
    trip = ideas.practice(case, ideas.weave, recent)
    questions = ideas.different_questions(case, recent)
    script = ideas.script(case)
    members = dict(zip(ideas.MEMBERS, (suspicion, trip, questions, script), strict=True))
    steps = np.column_stack([ideas.evidence(case, m) for m in members.values()])
    risk = ideas.hazard(case)

    def follow(step: Floats) -> Floats:
        return ideas.belief(pay.card, pay.minute, step, risk)

    return {
        "Trip or Theft": trip,
        "Impostor School": ideas.practice(case, ideas.swap, wanted),
        "Different Questions": questions,
        "Thief's Script": script,
        "Card Verdict": follow(steps[:, 0]),
        "Owner or Thief": ideas.owner_or_thief(case),
        "Trace the Leak": leak,
        "Second Look": ideas.second_look(case, np.nan_to_num(suspicion), wanted),
        SUM: follow(steps.sum(axis=1)),
        SPEED: follow(ideas.dissent(steps)),
        PLACEBO: ideas.stream(case.seed, 3).random(len(pay)),
    }


def _loss(case: Case, full: Small, plain: list[Floats], judged: Marks) -> dict[str, Any]:
    """Loss Ahead against the trees. Both get their own best limit, found on training people."""
    pay, train = case.pay, case.train
    fold = case.fold
    seen = np.empty((len(pay), 2))
    for k in range(ideas.FOLDS):
        inside, asked = train & (fold != k), train & (fold == k)
        model = ideas.trees(full[inside], pay.fraud[inside], case.weight[inside], case.seed)
        seen[asked, 0] = ideas.chance(model, full[asked])
        seen[asked, 1] = ideas.chance(ideas.loss_model(case, full, inside, case.seed), full[asked])
    learn = pay.take(train)
    limits = []
    for column in range(2):
        cost = [
            (ideas.replay_cost(learn, seen[train, column] >= v) * case.weight[train]).sum()
            for v in LIMITS
        ]
        limits.append(float(LIMITS[int(np.argmin(cost))]))
    now = pay.take(judged)
    names = (PLAIN, "trees, fixed limit", LOSS, f"{LOSS}, fixed limit", "stop nothing")
    never = np.zeros(len(now), dtype=bool)
    total = {name: np.zeros(len(now)) for name in names}
    for seed, chance in zip(SEEDS, plain, strict=True):
        score = ideas.chance(ideas.loss_model(case, full, train, seed), full[judged])
        fixed = 10 / 110  # stop when the expected loss is larger than the harm
        rules = (chance >= limits[0], chance >= fixed, score >= limits[1], score >= fixed, never)
        for name, stop in zip(names, rules, strict=True):
            total[name] += ideas.replay_cost(now, stop) / len(SEEDS)
    who = np.unique(now.person, return_inverse=True)[1]
    each = {k: np.bincount(who, v) for k, v in total.items()}
    times = draws(now.person, case.seed)
    saved = 1 - (times @ each[LOSS]) / (times @ each[PLAIN])
    return {
        "limits": dict(zip((PLAIN, LOSS), limits, strict=True)),
        "cost_per_1000": {k: float(1000 * v.mean()) for k, v in total.items()},
        "saving": float(1 - each[LOSS].sum() / each[PLAIN].sum()),
        "range": interval(saved),
        "resampled": [round(float(v), 5) for v in saved],
    }


def _detail(pay: Payments, scores: list[Floats], y: Ints) -> dict[str, Any]:
    """Shares flagged at each model's own alert line, by pattern, averaged over seeds."""
    first = history.before(pay.card, pay.minute, y * 1.0, 30 * history.DAY) == 0
    flags = np.mean([s >= caught(s, y)[1] for s in scores], axis=0)
    result = {
        n: float(flags[pay.pattern == k].mean())
        for k, n in history.PATTERNS.items()
        if (pay.pattern == k).any()
    }
    return {
        **result,
        "first fraud on a card": float(flags[(y == 1) & first].mean()),
        "later frauds": float(flags[(y == 1) & ~first].mean()),
        "honest": float(flags[y == 0].mean()),
    }


def ranks(high: Floats, low: Floats) -> float:
    """How often a value of the first group is above one of the second; 0.5 is chance."""
    high, low = high[np.isfinite(high)], np.sort(low[np.isfinite(low)])
    places = np.searchsorted(low, high) + np.searchsorted(low, high, "right")
    return float(places.mean() / (2 * len(low)))


def check(registry: Registry, prepared: Path, folder: Path, half: int) -> None:
    """One round: train and judge on one half of the people, whom the other half never meets."""
    entries = registry.log.verify()
    fair = [e for e in entries if e["stage"] == FAIR_STAGE and e["status"] == "completed"]
    if not fair or not fair[-1]["metrics"]["fair"]:
        raise DataError("our trees are not yet a fair rival, so no idea may be judged")
    everyone, _ = history.load(prepared)
    x, names = _facts(everyone, prepared, folder)
    people = np.random.default_rng(SPLIT_SEED).permutation(int(everyone.person.max()) + 1) % 2
    mine = (people[everyone.person] == half) & (everyone.minute < minutes("2018-01-01"))
    leak = ideas.trace(everyone)[mine]
    pay = everyone.take(mine)
    judge = pay.minute >= minutes("2017-01-01")
    train = _sample(pay, "2014-01-01", "2016-12-01", half)
    case = Case(pay, np.asarray(x[mine]), names, train, judge, half)
    old = [
        e["run_id"] for e in entries if e["stage"] == CHECK_STAGE and e["config"]["half"] == half
    ]
    plan = _plan(
        CHECK_STAGE,
        "At least one idea catches fraud that the trees miss, at five false alarms per catch.",
        prepared,
        int(mine.sum()),
        {"half": half, "train": ["2014-01-01", "2016-12-01"], "judge": "2017", "keep": KEEP},
        old[-1] if old else None,
    )
    with registry.run(plan) as outcome:
        # Beliefs follow a card without gaps, so every payment since the start gets a suspicion.
        full, suspicion = _with_memory(case, pay.minute >= minutes("2013-12-01"))
        added = numbers(case, suspicion, leak)
        print("numbers ready", flush=True)
        judged = judge & counted(pay)
        now = pay.take(judged)
        y, times = now.fraud, draws(now.person, half)
        arms: dict[str, list[Floats]] = {PLAIN: [], **{n: [np.empty(0)] for n in added}, ALL: []}
        for name in arms:
            extra = {PLAIN: [], ALL: [v for k, v in added.items() if k != PLACEBO]}.get(
                name, [added[name]] if name in added else []
            )
            use = np.column_stack([full, *extra]).astype(np.float32) if extra else full
            told, asked = use[train], use[judged]
            arms[name] = [
                ideas.chance(ideas.trees(told, pay.fraud[train], case.weight[train], seed), asked)
                for seed in SEEDS
            ]
            print(name, np.mean([caught(s, y)[0] for s in arms[name]]).round(4), flush=True)
        drawn = {name: spread(scores, y, now.person, times) for name, scores in arms.items()}
        rows: dict[str, Any] = {}
        trips, thefts = np.isin(now.pattern, history.TRIPS), now.fraud == 1
        for name, scores in arms.items():
            each = [caught(s, y)[0] for s in scores]
            rival = SUM if name == SPEED else PLAIN
            gain = drawn[name] - drawn[rival]
            rows[name] = {
                "caught": float(np.mean(each)),
                "by_seed": each,
                "against": rival,
                "gain": float(np.mean(each) - np.mean([caught(s, y)[0] for s in arms[rival]])),
                "range": interval(gain),
                "resampled_gain": [round(float(g), 5) for g in gain],
                "detail": _detail(now, scores, y),
            }
            alone = added[name][judged] if name in added else np.mean(scores, axis=0)
            rows[name]["alone"] = {
                "theft above trip": ranks(alone[thefts], alone[trips]),
                "theft above any honest payment": ranks(alone[thefts], alone[y == 0]),
            }
        loss = _loss(case, full, arms[PLAIN], judged)
        outcome.metrics = {
            "frauds": int(y.sum()),
            "payments": len(y),
            "people": len(np.unique(now.person)),
            "ideas": rows,
            "loss": loss,
        }
        best = max(added, key=lambda n: rows[n]["gain"])
        outcome.finding = f"Largest gain on this half: {best}, {rows[best]['gain']:+.1%}."
    for name, row in rows.items():
        print(f"{name}: {row['gain']:+.2%} {row['range']}", flush=True)
    print({k: v for k, v in loss.items() if k != "resampled"}, flush=True)


def check_placebo(gains: list[float]) -> None:
    """A random number must change nothing. If it does, the round itself is broken."""
    if abs(float(np.mean(gains))) >= GAIN:
        raise DataError("a random number moved the result, so this round proves nothing")


def combined(entries: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """The verdict on each idea from the latest completed run on each half of the people."""
    runs: dict[int, dict[str, Any]] = {}
    for e in entries:
        if e["stage"] == CHECK_STAGE and e["status"] == "completed":
            runs[e["config"]["half"]] = e["metrics"]
    if set(runs) != {0, 1}:
        raise DataError("both halves of the people are needed for a verdict")

    def verdict(gains: list[float], resampled: list[list[float]], needed: float) -> dict[str, Any]:
        # The halves are different people, so their resamples are independent.
        band = interval(np.mean(resampled, axis=0))
        return {"gains": gains, "range": band, "verdict": zone(gains, band, needed)}

    halves = [runs[0], runs[1]]
    result = {}
    for name in halves[0]["ideas"]:
        rows = [h["ideas"][name] for h in halves]
        result[name] = verdict([r["gain"] for r in rows], [r["resampled_gain"] for r in rows], GAIN)
    check_placebo(result[PLACEBO]["gains"])
    losses = [h["loss"] for h in halves]
    result[LOSS] = verdict([v["saving"] for v in losses], [v["resampled"] for v in losses], SAVING)
    return result
