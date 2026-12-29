# ruff: noqa: E501 - the page is one text, and its lines are its paragraphs
"""Would a different kind of model help our trees, or does it miss the same fraud?

The benchmark publishes its models' scores for the validation payments, so nothing new is trained
except our own trees. Three more copies of our trees are the control: any partner must help more
than they do. The rules were written in docs/DECISIONS.md before the run.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from dissentgate import history, history_files, ideas, signal_check
from dissentgate.history import Floats, Ints, Marks, Payments
from dissentgate.recorder import Registry
from dissentgate.signal_check import GAIN, SEEDS, SPLIT_SEED, caught, draws, interval, spread, zone

STAGE = "second-opinion"
TWIN_SEEDS = (5, 6, 7)
NETWORK, TWIN = "best network", "more copies of our trees"
PARTNERS = {  # name on the page: start of the published file names
    NETWORK: "teacher-5m",
    "small network": "student-0.4m",
    "published trees": "xgboost-geo",
}


def ranks(score: Floats) -> Floats:
    """Log of the place in the queue, so models with different scales can be averaged."""
    _, group, size = np.unique(-score, return_inverse=True, return_counts=True)
    return np.asarray(-np.log(np.cumsum(size)[group]))


def together(models: list[Floats]) -> Floats:
    return np.asarray(np.mean([ranks(m) for m in models], axis=0))


def compare(
    ours: list[Floats], partners: dict[str, list[Floats]], y: Ints, person: Ints, pattern: Ints
) -> dict[str, Any]:
    """Each partner joined to our trees with half the say, and whose misses it repairs."""
    alone, times = together(ours), draws(person)
    base = spread([alone], y, person, times)
    half = np.random.default_rng(SPLIT_SEED).permutation(int(person.max()) + 1)[person] % 2

    def found(score: Floats) -> Marks:
        return np.asarray((score >= caught(score, y)[1]) & (y == 1))

    mine = found(alone)
    result: dict[str, Any] = {
        "alone": caught(alone, y)[0],
        "frauds": int(y.sum()),
        "missed": int((y == 1).sum() - mine.sum()),
        "partners": {},
    }
    moved = {}
    for name, models in partners.items():
        other = together(models)
        joined = (alone + other) / 2
        moved[name] = spread([joined], y, person, times) - base
        band = interval(moved[name])
        halves = [
            caught(joined[half == h], y[half == h])[0] - caught(alone[half == h], y[half == h])[0]
            for h in (0, 1)
        ]
        theirs = found(other)
        repaired = theirs & ~mine
        result["partners"][name] = {
            "alone": caught(other, y)[0],
            "joined": caught(joined, y)[0],
            "gain": caught(joined, y)[0] - result["alone"],
            "halves": halves,
            "range": band,
            "verdict": zone(halves, band),
            "repairs": int(repaired.sum()),
            "misses we catch": int((mine & ~theirs).sum()),
            "repairs by kind": {
                text: int((repaired & (pattern == code)).sum())
                for code, text in history.PATTERNS.items()
                if (repaired & (pattern == code)).any()
            },
        }
    for name in partners:
        if name != TWIN:
            result["partners"][name]["over the copies"] = interval(moved[name] - moved[TWIN])
    return result


def verdict(result: dict[str, Any]) -> str:
    """The written rule: the network must help clearly, and more than copies of our trees."""
    network = result["partners"][NETWORK]
    found = str(network["verdict"])
    if found == "clear signal" and network["over the copies"][0] <= 0:
        return "unclear"
    return found


def our_trees(
    pay: Payments, judge: Marks, judged: Marks, end: str = "2017-12-01"
) -> tuple[list[Floats], list[Floats]]:
    """Scores of our five trees and of the three extra copies."""
    case, full = signal_check.whole_case(pay, judge, end)
    answers, weight, asked = pay.fraud[case.train], case.weight[case.train], full[judged]
    told = full[case.train]
    scores = [
        ideas.chance(ideas.trees(told, answers, weight, seed), asked)
        for seed in (*SEEDS, *TWIN_SEEDS)
    ]
    return scores[: len(SEEDS)], scores[len(SEEDS) :]


def run(registry: Registry, prepared: Path, given: Path) -> None:
    pay, held_out = history_files.load(prepared)
    plan = signal_check.make_plan(
        STAGE,
        f"The best network adds at least {GAIN:.0%} of the fraud to our trees, beyond luck and "
        "more than extra copies of our own trees do.",
        prepared,
        int(held_out.sum()),
        {"judge": "the benchmark's validation set", "copies": list(TWIN_SEEDS), "say": "half each"},
    )
    with registry.run(plan) as outcome:
        judged = held_out & signal_check.counted(pay)
        given_scores = signal_check.published(given, pay.row[judged])
        ours, copies = our_trees(pay, held_out, judged)
        partners = {
            name: [s for k, s in given_scores.items() if k.startswith(start)]
            for name, start in PARTNERS.items()
        }
        outcome.metrics = compare(
            ours,
            {**partners, TWIN: copies},
            pay.fraud[judged],
            pay.person[judged],
            pay.pattern[judged],
        )
        outcome.metrics["verdict"] = verdict(outcome.metrics)
        gain = outcome.metrics["partners"][NETWORK]["gain"]
        outcome.finding = (
            f"Joined with the best network our trees catch {100 * gain:+.1f} points: "
            f"{outcome.metrics['verdict']}."
        )
    print(outcome.metrics, outcome.finding, flush=True)


def write_report(entries: list[dict[str, Any]]) -> str:
    done = [e for e in entries if e["stage"] == STAGE and e["status"] == "completed"]
    if not done:
        raise ValueError("The comparison has not been run")
    m = done[-1]["metrics"]
    network, twin = m["partners"][NETWORK], m["partners"][TWIN]

    def band(values: list[float]) -> str:
        return " to ".join(f"{100 * v:+.1f}" for v in values)

    rows = [
        f"| {name} | {p['alone']:.1%} | {p['joined']:.1%} | {100 * p['gain']:+.1f} | "
        f"{band(p['range'])} | {p['repairs']} | {p['misses we catch']} |"
        for name, p in m["partners"].items()
    ]
    kinds = ", ".join(f"{k} {v}" for k, v in network["repairs by kind"].items()) or "none"
    return f"""# Second opinion: does a different model help our trees?

Generated by `dissentgate history-report`. Do not edit by hand.

**Quick test on {m["frauds"]} simulated frauds. A hint, not proof. The test years were not used.**

## Answer

**{m["verdict"].capitalize()}.** Joined with the best network, our trees catch
{100 * network["gain"]:+.1f} points of fraud, 95% range {band(network["range"])}.
Joined with more copies of themselves they catch {100 * twin["gain"]:+.1f} points.
The network's gain minus the copies' gain has a range of {band(network["over the copies"])}.

The rules were written in [DECISIONS.md](../DECISIONS.md) before the run.

## Results

Our trees alone catch {m["alone"]:.1%} and miss {m["missed"]} of {m["frauds"]} frauds, at five false
alarms per catch. Every partner gets half the say, by its place in the queue. No weight was tuned.

| Partner | Alone | Joined with ours | Gain, points | 95% range | Our misses it catches | Its misses we catch |
|---|---|---|---|---|---|---|
{chr(10).join(rows)}

"Our misses it catches" compares each side at its own alert line.
Kinds of fraud the best network catches and we miss: {kinds}.

## Limits

- The network's scores are published by [Toloka](https://huggingface.co/datasets/toloka/CardHistory-Fraud); we did not train it.
- The benchmark offers these payments for picking models, so its models may look a little better here.
- Our trees also know earlier confirmed frauds on the card, 30 days late. The network does not get them.
- The network trained on other cards up to June 2018, the same months it is judged on. Our trees stopped in November 2017. Part of what it adds may be fresher data and not a different way of learning.
- Payments and fraud are simulated, and one set of {m["frauds"]} frauds gives wide ranges.
"""
