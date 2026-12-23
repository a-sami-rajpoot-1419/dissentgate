"""Writes docs/results/stage-2.md from the experiment record. It reads no data and fits nothing."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np

from dissentgate.datasets import BAF
from dissentgate.models import MODEL_NAMES
from dissentgate.recorder import publishable
from dissentgate.stage2 import (
    AGES,
    CAPACITIES,
    GRIDS,
    SEEDS,
    TRAIN_STAGE,
    TRIES,
    TUNE_STAGE,
    VARIANTS,
)

Entry = dict[str, Any]
TITLES = dict(
    zip(MODEL_NAMES, ("Boosted trees", "Logistic regression", "Neural network"), strict=True)
)


def _runs(entries: list[Entry], variant: str) -> list[Entry]:
    """The completed runs of one version, one per seed. Raises if any may not be published."""
    runs = [
        e
        for e in entries
        if e["stage"] == TRAIN_STAGE
        and e["config"]["variant"] == variant
        and e["status"] == "completed"
    ]
    if [e["seed"] for e in runs] != list(VARIANTS[variant].seeds):
        raise RuntimeError(f"{variant}: the record does not hold exactly one run per seed")
    for entry in runs:
        if reasons := publishable(entry):
            raise RuntimeError(f"{entry['run_id']} cannot be published: {', '.join(reasons)}")
    return runs


def _values(runs: list[Entry], read: Callable[[Entry], float]) -> np.ndarray[Any, Any]:
    return np.array([read(run) for run in runs], dtype=np.float64)


def _spread(values: np.ndarray[Any, Any], style: str) -> str:
    low, high = format(values.min(), style), format(values.max(), style)
    middle = format(values.mean(), style)
    return middle if low == high else f"{middle} ({low} to {high})"


def _pr_auc(period: str, model: str) -> Callable[[Entry], float]:
    return lambda e: float(e["metrics"][period][model]["pr_auc"])


def _measure(model: str, name: str) -> Callable[[Entry], float]:
    return lambda e: float(e["metrics"]["calibrate"][model][name])


def _overlap(runs: list[Entry], group: str) -> float:
    """Average share of all fraud caught by exactly this group of models."""
    found = [e["metrics"]["month_4_detail"]["fraud_overlap"][group] for e in runs]
    return float(np.mean(found))


def _cost(model: str, capacity: float) -> Callable[[Entry], float]:
    return lambda e: float(e["metrics"]["calibrate"][model]["cost_per_1000"][str(capacity)])


def _group(model: str, group: str, field: str) -> Callable[[Entry], float]:
    return lambda e: float(e["metrics"]["month_4_detail"]["groups"][model][group][field])


def _table(head: list[str], rows: list[list[str]]) -> list[str]:
    return [
        f"| {' | '.join(head)} |",
        "|" + "---|" * len(head),
        *(f"| {' | '.join(row)} |" for row in rows),
        "",
    ]


def _largest_difference(a: Any, b: Any) -> float:
    if isinstance(a, dict):
        return max((_largest_difference(a[k], b[k]) for k in a), default=0.0)
    return abs(float(a) - float(b))


def verdicts(entries: list[Entry]) -> dict[str, tuple[bool, str]]:
    """Whether each expectation, written down before the runs, came true."""
    main, light = _runs(entries, "main"), _runs(entries, "without_velocity")
    full, again = _runs(entries, "with_sensitive"), _runs(entries, "repeat")
    detail = main[0]["metrics"]["month_4_detail"]
    trees, *others = MODEL_NAMES

    ranges = detail["intervals"]
    clearly_best = all(ranges[f"{m}/pr_auc"]["minus_trees"][1] < 0 for m in others)
    extra = {m: _overlap(main, m) for m in others}
    drop = {
        m: _values(light, _pr_auc("tune", m)).mean() - _values(main, _pr_auc("tune", m)).mean()
        for m in MODEL_NAMES
    }
    blocked = _group(trees, "50 and over", "honest_blocked")
    old = [_values(runs, blocked).mean() for runs in (main, full)]
    caught = [_values(runs, _pr_auc("calibrate", trees)).mean() for runs in (main, full)]
    gap = max(
        _largest_difference(main[0]["metrics"][p], again[0]["metrics"][p])
        for p in ("train", "tune", "calibrate")
    )
    return {
        "main": (
            clearly_best and min(extra.values()) > 0,
            "Fraud caught by only one of the other models: "
            + ", ".join(f"{TITLES[m].lower()} {v:.1%}" for m, v in extra.items())
            + " of all fraud.",
        ),
        "without_velocity": (
            min(drop.values()) >= 0,
            "Change in month 3 PR-AUC: "
            + ", ".join(f"{TITLES[m].lower()} {v:+.4f}" for m, v in drop.items())
            + ".",
        ),
        "with_sensitive": (
            caught[1] > caught[0] and old[1] > old[0],
            f"Boosted trees: PR-AUC {caught[0]:.4f} without, {caught[1]:.4f} with. Honest people "
            f"aged 50 and over blocked: {old[0]:.2%} without, {old[1]:.2%} with.",
        ),
        "repeat": (gap < 1e-9, f"Largest difference in any measure: {gap:.1g}."),
    }


def _at_the_edge(entry: Entry) -> list[str]:
    """Chosen settings that sit at either end of what was tried."""
    return [
        name
        for grid in GRIDS.values()
        for name, tried in grid.items()
        if entry["config"][name] in (min(tried), max(tried))
    ]


def _summary(main: list[Entry], full: list[Entry]) -> list[str]:
    trees, *others = MODEL_NAMES
    groups = main[0]["metrics"]["month_4_detail"]["fraud_overlap"]
    missed = sum(_overlap(main, g) for g in groups if g != "none" and trees not in g.split("+"))
    young, old = (
        _values(main, _group(trees, age, "honest_blocked")).mean()
        for age in ("under 30", "50 and over")
    )
    score, score_with = (_values(r, _pr_auc("calibrate", trees)).mean() for r in (main, full))
    cost = {m: _values(main, _cost(m, 0.05)).mean() for m in MODEL_NAMES}
    return [
        "## In short",
        "",
        f"- **{TITLES[trees]} are the best single model.** With 5% reviewed they cost "
        f"{cost[trees]:.0f} per 1,000 cases, against "
        + " and ".join(f"{cost[m]:.0f} for the {TITLES[m].lower()}" for m in others)
        + ".",
        f"- **There is limited room for consensus.** The other two models catch {missed:.1%} of "
        f"all fraud that the trees miss, and all three miss {_overlap(main, 'none'):.1%}.",
        f"- **Leaving out age does not make the result even.** Honest people aged 50 and over are "
        f"blocked {old / young:.1f} times as often as those under 30 ({old:.2%} against "
        f"{young:.2%}). Fraud is also more common at higher ages in this data, and other columns "
        "can hint at age.",
        f"- **Price of leaving out age, income and employment:** PR-AUC of {score:.4f} instead of "
        f"{score_with:.4f} for the trees.",
        "",
    ]


def write_report(entries: list[Entry]) -> str:
    entries = BAF.runs(entries)
    main, full = _runs(entries, "main"), _runs(entries, "with_sensitive")
    light = _runs(entries, "without_velocity")
    first = main[0]
    month_4 = first["metrics"]["calibrate"]
    ranges = first["metrics"]["month_4_detail"]["intervals"]
    recorded = [e for e in entries if e["stage"] in (TUNE_STAGE, TRAIN_STAGE)]
    unfinished = sum(e["status"] != "completed" for e in recorded)

    lines = [
        "# Stage 2 results: three models, one at a time",
        "",
        "Generated by `dissentgate baf-models-report` from `experiments/registry.jsonl`. "
        "Do not edit by hand.",
        "",
        "**Data:** [BAF](../data/baf.md), generated by its authors from real applications. "
        "**Trained** on months 0 to 2, **settings chosen** on month 3, **judged** on month 4. "
        "The test months have not been read.",
        "",
        f"**Runs:** {len(recorded)} recorded, {unfinished} of them unfinished. Each model got "
        f"{TRIES} tries, then {len(SEEDS)} seeds.",
        "",
        *_summary(main, full),
        "## Month 4 results",
        "",
        "Average over seeds, with the lowest and highest seed in brackets when they differ.",
        "",
        *_table(
            ["Model", "PR-AUC", "Fraud caught at 1% false alarms", "At 5% false alarms"],
            [
                [
                    TITLES[m],
                    _spread(_values(main, _pr_auc("calibrate", m)), ".4f"),
                    *(
                        _spread(
                            _values(main, _measure(m, k)),
                            ".1%",
                        )
                        for k in ("recall_at_1pct_false_alarms", "recall_at_5pct_false_alarms")
                    ),
                ]
                for m in MODEL_NAMES
            ],
        ),
        "PR-AUC of random guessing equals the fraud rate, "
        f"{month_4['approve_everything_cost'] / 100_000:.4f}.",
        "",
        "**How sure are we?** 95% ranges from resampling the cases of month 4 (seed 0). They cover "
        "chance in the cases, not change over time: one month cannot show that.",
        "",
        *_table(
            ["Model", "PR-AUC range", "Gap to trees", "Cost range, 5% reviewed", "Gap to trees"],
            [
                [
                    TITLES[m],
                    *(
                        cell
                        for name, style in (("pr_auc", ".4f"), ("cost_at_5pct_review", ".0f"))
                        for cell in (
                            " to ".join(format(v, style) for v in ranges[f"{m}/{name}"]["range"]),
                            "–"
                            if m == MODEL_NAMES[0]
                            else " to ".join(
                                format(v, "+" + style) for v in ranges[f"{m}/{name}"]["minus_trees"]
                            ),
                        )
                    ),
                ]
                for m in MODEL_NAMES
            ],
        ),
        "## Cost per 1,000 cases",
        "",
        "Missed fraud 100, wrong block 10, review 2. Each model sends its least certain cases to a "
        "person, who is assumed to be always right (**simulated**). Approving everything costs "
        f"{month_4['approve_everything_cost']:.0f}.",
        "",
        *_table(
            ["Model", *(f"{c:.0%} reviewed" for c in CAPACITIES)],
            [
                [TITLES[m], *(_spread(_values(main, _cost(m, c)), ".0f") for c in CAPACITIES)]
                for m in MODEL_NAMES
            ],
        ),
        "## Is it overfitting, and does it fade?",
        "",
        "PR-AUC in each month. Months 0 to 2 were trained on. Month 3 chose the settings.",
        "",
        *_table(
            ["Model", *(f"Month {p['month']}" for p in first["per_period"])],
            [
                [
                    TITLES[m],
                    *(
                        f"{np.mean([run['per_period'][i][m] for run in main]):.4f}"
                        for i in range(len(first["per_period"]))
                    ),
                ]
                for m in MODEL_NAMES
            ],
        ),
        "## Are the scores honest?",
        "",
        "Scores were adjusted on month 3 and checked on month 4. Calibration error is the average "
        "gap between predicted and real fraud.",
        "",
        *_table(
            ["Model", "Calibration error", "Brier score"],
            [
                [
                    TITLES[m],
                    *(
                        _spread(
                            _values(main, _measure(m, k)),
                            ".5f",
                        )
                        for k in ("calibration_error", "brier")
                    ),
                ]
                for m in MODEL_NAMES
            ],
        ),
        "## Do the models make different mistakes?",
        "",
        "Each model flags its top 5% of month 4. Share of all fraud caught by exactly this group:",
        "",
        *_table(
            ["Caught by", "Share of fraud"],
            [
                [
                    " + ".join(TITLES.get(name, "No model") for name in group.split("+")),
                    f"{_overlap(main, group):.1%}",
                ]
                for group in first["metrics"]["month_4_detail"]["fraud_overlap"]
            ],
        ),
        "## Who gets wrongly blocked?",
        "",
        "Share of honest applicants blocked in month 4 when nobody reviews. **Main** models do not "
        "see age, income or employment status. **With** is the comparison version that does.",
        "",
        *_table(
            ["Group", *(f"{TITLES[m]}: {v}" for m in MODEL_NAMES for v in ("main", "with"))],
            [
                [
                    group,
                    *(
                        f"{_values(runs, _group(m, group, 'honest_blocked')).mean():.2%}"
                        for m in MODEL_NAMES
                        for runs in (main, full)
                    ),
                ]
                for group in (*AGES, "no previous address", "previous address known")
            ],
        ),
        "Share of fraud blocked, same settings:",
        "",
        *_table(
            ["Group", *(f"{TITLES[m]}: {v}" for m in MODEL_NAMES for v in ("main", "with"))],
            [
                [
                    group,
                    *(
                        f"{_values(runs, _group(m, group, 'fraud_blocked')).mean():.1%}"
                        for m in MODEL_NAMES
                        for runs in (main, full)
                    ),
                ]
                for group in (*AGES, "no previous address", "previous address known")
            ],
        ),
        "## Versions compared",
        "",
        "Settings were chosen for the main version and not tuned again for the others.",
        "",
        *_table(
            ["Version", *(f"{TITLES[m]}, month {n}" for m in MODEL_NAMES for n in (3, 4))],
            [
                [
                    name,
                    *(
                        f"{_values(runs, _pr_auc(period, m)).mean():.4f}"
                        for m in MODEL_NAMES
                        for period in ("tune", "calibrate")
                    ),
                ]
                for name, runs in (
                    ("Main", main),
                    ("Without the 3 drifting columns", light),
                    ("With age, income, employment", full),
                )
            ],
        ),
        "## What we expected, and what happened",
        "",
        *_table(
            ["Expectation, written before the runs", "Came true?", "Evidence"],
            [
                [VARIANTS[name].hypothesis, "Yes" if held else "**No**", evidence]
                for name, (held, evidence) in verdicts(entries).items()
            ],
        ),
        "## Chosen settings",
        "",
        *_table(
            ["Setting", "Value"],
            [
                [f"`{k}`", f"{v:g}"]
                for k, v in first["config"].items()
                if k not in ("variant", "leave_out", "seed", "threads")
            ],
        ),
        "These sit at the end of the range that was tried, so better values may lie beyond it: "
        + ", ".join(f"`{name}`" for name in _at_the_edge(first))
        + ".",
        "",
        "## Cost of running it",
        "",
        f"One full run (three models plus measuring) took {min(e['seconds'] for e in main):.0f} to "
        f"{max(e['seconds'] for e in main):.0f} seconds and at most "
        f"{max(e['peak_memory_mb'] for e in recorded) / 1024:.1f} GB of memory on a laptop, "
        f"{first['threads']} threads, no GPU. "
        f"Tuning took {sum(e['seconds'] for e in recorded if e['stage'] == TUNE_STAGE) / 60:.0f} "
        "minutes.",
        "",
        "## Runs behind these numbers",
        "",
        *(
            f"- {name}: " + ", ".join(f"`{e['run_id']}`" for e in _runs(entries, name))
            for name in VARIANTS
        ),
        "",
    ]
    return "\n".join(lines)
