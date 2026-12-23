"""Writes docs/results/stage-3-cards.md from the record. It reads no data and fits nothing.

The verdict is worked out from the numbers with the rule written down before the runs.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from dissentgate import rolling
from dissentgate.datasets import BAF, CARDS
from dissentgate.models import MODEL_NAMES
from dissentgate.recorder import publishable
from dissentgate.stage2 import ROUNDS_STAGE, TRIES, TUNE_STAGE
from dissentgate.stage3 import (
    CEILING_STAGE,
    CHOICE_MONTHS,
    CONFIRM_STAGE,
    FAMILIES,
    SCALING_STAGE,
    SEARCH_STAGE,
    SEEDS,
    winners,
)
from dissentgate.stage3_report import NAMES, _best, _review_pairs, _table

Entry = dict[str, Any]
STAGES = (TUNE_STAGE, ROUNDS_STAGE, rolling.STAGE, SEARCH_STAGE, CEILING_STAGE, SCALING_STAGE)
TITLES = dict(
    zip(MODEL_NAMES, ("Boosted trees", "Logistic regression", "Neural network"), strict=True)
)


def _costs(entry: Entry, period: int) -> list[float]:
    """One cost per seed."""
    return list(entry["metrics"]["cost_per_1000"][str(period)])


def trees_alone(entries: list[Entry]) -> Entry:
    """The best setting of the boosted trees without the other models."""
    return min(
        (
            e
            for e in entries
            if e["stage"] == SEARCH_STAGE and e["config"]["method"]["model"] == MODEL_NAMES[0]
        ),
        key=lambda e: e["metrics"]["average"],
    )


def saving(entries: list[Entry], family: str, period: int) -> float:
    """Percent cheaper than the trees alone, averaged over seeds."""
    cost, trees = _best(entries, family), trees_alone(entries)
    return float(100 * (1 - np.mean(_costs(cost, period)) / np.mean(_costs(trees, period))))


def passed(entries: list[Entry]) -> list[str]:
    """Methods that meet the rule written before the runs: cheaper on both periods."""
    return [
        family
        for family in ("stacking", "ours")
        if all(saving(entries, family, p) > 0 for p in CHOICE_MONTHS)
    ]


def _scores(entries: list[Entry], name: str, period: int) -> list[float]:
    return [
        e["metrics"]["pr_auc"][name]
        for e in entries
        if e["stage"] == rolling.STAGE
        and e["config"]["month"] == period
        and name in e["metrics"]["pr_auc"]
    ]


def write_report(recorded: list[Entry]) -> str:
    entries = [e for e in CARDS.runs(recorded) if e["stage"] in STAGES]
    for entry in entries:
        if reasons := publishable(entry):
            raise RuntimeError(f"{entry['run_id']} cannot be published: {', '.join(reasons)}")
    if any(e["stage"] == CONFIRM_STAGE for e in CARDS.runs(recorded)):
        raise RuntimeError("period 4 was used; this page describes the time before that")
    winners(entries, CARDS)  # raises if the search is incomplete
    trees, good = trees_alone(entries), passed(entries)
    [limit] = [e["metrics"] for e in entries if e["stage"] == CEILING_STAGE]
    [other] = [e["metrics"] for e in BAF.runs(recorded) if e["stage"] == CEILING_STAGE]
    [longer] = [e for e in entries if e["stage"] == ROUNDS_STAGE]
    first = max(
        e["metrics"]["tune"]["pr_auc"]
        for e in entries
        if e["stage"] == TUNE_STAGE and e["model"] == MODEL_NAMES[0]
    )
    pairs = _review_pairs(entries)
    worse = sum(partly > by_cost for _, by_cost, partly in pairs)
    alike = limit["rank_correlation_on_fraud"], other["rank_correlation_on_fraud"]
    most = {k: max(m["saving_percent"].values()) for k, m in (("c", limit), ("b", other))}
    cheapest = min(FAMILIES, key=lambda f: _best(entries, f)["metrics"]["average"])
    [check] = [e["metrics"] for e in entries if e["stage"] == SCALING_STAGE]
    real = [f for f in good if f in check["still_cheaper"]]
    named = " and ".join(NAMES[f].removesuffix(", round 1").lower() for f in good)
    if not good:
        verdict = (
            "**The rule was not met.** Neither stacking nor our method was cheaper than the "
            "boosted trees alone on both periods."
        )
    elif not real:
        verdict = (
            f"**No real gain.** On paper the rule was met by {named}. But the trees they were "
            "compared with were badly scaled. When the trees keep their own scores, neither "
            "method is cheaper on both periods. We count this round as failed and left period 4 "
            "unused."
        )
    else:
        verdict = f"**The rule was met** by {named}, also against trees that keep their own scores."
    scaled = check["methods"]
    raw = scaled["trees, as they are"]

    def beats(name: str, period: int) -> str:
        """Saving against the uncorrected trees, and in how many seeds."""
        a, b = scaled[name]["cost_per_1000"][str(period)], raw["cost_per_1000"][str(period)]
        won = sum(x < y for x, y in zip(a, b, strict=True))
        return f"{100 * (1 - np.mean(a) / np.mean(b)):+.1f}% ({won} of {len(b)})"

    return "\n".join(
        [
            "# Stage 3, round 3: does combining help on real card payments?",
            "",
            "Generated by `dissentgate cards-consensus-report` from `experiments/registry.jsonl`. "
            "Do not edit by hand.",
            "",
            f"{verdict} The rule, written before any model saw this data: stacking or our method "
            "must cost less than the boosted trees alone on both periods 2 and 3, averaged over "
            f"{len(SEEDS)} seeds. No period 4 or test result has been seen.",
            "",
            "**Data:** [IEEE-CIS card payments](../data/cards.md), real payments in periods of 26 "
            "days. For each period, models trained on earlier periods only. **Measure:** cost per "
            "1,000 payments with 5% reviewed. Missed fraud 100, wrong block 10, review 2.",
            "",
            "**Simulated:** reviewers are always right, and answers are known at the start of the "
            "next period.",
            "",
            "## Ways of combining",
            "",
            "Best setting of each method, chosen on these same periods, so all numbers are "
            "slightly flattering. **Seeds** counts how often the method beat the trees, out of "
            f"{len(SEEDS)} seeds on each period.",
            "",
            *_table(
                [
                    "Method",
                    *(f"Period {p}" for p in CHOICE_MONTHS),
                    "Average",
                    *(f"Saving, period {p}" for p in CHOICE_MONTHS),
                    "Seeds",
                ],
                [
                    [
                        name,
                        *(f"{np.mean(_costs(entry, p)):.1f}" for p in CHOICE_MONTHS),
                        f"{entry['metrics']['average']:.1f}",
                        *(
                            ["–", "–", "–"]
                            if entry is trees
                            else [
                                *(f"{saving(entries, f, p):+.2f}%" for p in CHOICE_MONTHS),
                                ", ".join(
                                    str(
                                        sum(
                                            a < b
                                            for a, b in zip(
                                                _costs(entry, p), _costs(trees, p), strict=True
                                            )
                                        )
                                    )
                                    for p in CHOICE_MONTHS
                                ),
                            ]
                        ),
                    ]
                    for f, name, entry in [
                        ("single", "Boosted trees alone", trees),
                        *(
                            (f, NAMES[f].removesuffix(", round 1"), _best(entries, f))
                            for f in FAMILIES
                            if f != "single"
                        ),
                    ]
                ],
            ),
            f"Cheapest overall: {NAMES[cheapest].removesuffix(', round 1')}.",
            "",
            "## Why that is not a real gain",
            "",
            "Every method except DAUNT corrects the scores using how past forecasts turned out. "
            "Those forecasts came from models trained on fewer periods, so the correction can fit "
            "the next, better trained model badly. Trees on their own suffer most: after "
            "correction they expect "
            f"{np.mean(scaled['trees, corrected']['predicted_over_actual']['2']):.1f} times the "
            "real amount of fraud on period 2.",
            "",
            "So we also judged the trees on their own scores, without any correction. This check "
            "was added after seeing the first results. **Saving** is against those uncorrected "
            "trees, with the number of seeds that were cheaper.",
            "",
            *_table(
                [
                    "Method",
                    *(f"Period {p}" for p in CHOICE_MONTHS),
                    *(f"Saving, period {p}" for p in CHOICE_MONTHS),
                    *(f"Best scaling, period {p}" for p in CHOICE_MONTHS),
                ],
                [
                    [
                        NAMES.get(name, name.capitalize()).removesuffix(", round 1"),
                        *(f"{np.mean(row['cost_per_1000'][str(p)]):.1f}" for p in CHOICE_MONTHS),
                        *(
                            "–" if name == "trees, as they are" else beats(name, p)
                            for p in CHOICE_MONTHS
                        ),
                        *(f"{np.mean(row['with_answers'][str(p)]):.1f}" for p in CHOICE_MONTHS),
                    ]
                    for name, row in sorted(
                        scaled.items(), key=lambda i: (not i[0].startswith("trees"), i[0])
                    )
                ],
            ),
            "**Best scaling** is not a result: it uses the answers to scale each score perfectly, "
            "so only the order of the payments counts.",
            "",
            f"Against uncorrected trees, DAUNT saved {beats('daunt', 2)} on period 2 and "
            f"{beats('daunt', 3)} on period 3. The rule did not name it, and it is a published "
            "method, not ours.",
            "",
            "## How reviews are chosen",
            "",
            f"Disagreement chose reviews worse than expected cost did in {worse} of {len(pairs)} "
            "comparisons that changed nothing else. On BAF it was 25 of 25.",
            "",
            "## The models one by one",
            "",
            f"PR-AUC, average of {len(SEEDS)} seeds.",
            "",
            *_table(
                ["Model", *(f"Period {p}" for p in (1, *CHOICE_MONTHS))],
                [
                    [
                        TITLES.get(name, "DAUNT score"),
                        *(
                            f"{np.mean(values):.4f}"
                            if (values := _scores(entries, name, p))
                            else "–"
                            for p in (1, *CHOICE_MONTHS)
                        ),
                    ]
                    for name in (*MODEL_NAMES, "daunt")
                ],
            ),
            f"Each model got {TRIES} tries, chosen on period 3. The best tree setting that was "
            f"still improving at {CARDS.trees} rounds got one longer run. It reached a period 3 "
            f"PR-AUC of {longer['metrics']['tune']['pr_auc']:.4f} at "
            f"{longer['metrics']['chosen']['trees']} rounds, against {first:.4f} for the best of "
            "the first tries. The better one is used.",
            "",
            "## The most that weighting could save",
            "",
            "**These are not results.** Here each method learns from the very period it is judged "
            "on, to see how much room there is.",
            "",
            *_table(
                ["Weights that see the answers", "Card payments", "BAF"],
                [
                    [name, f"{value:.1f}%", f"{other['saving_percent'][name]:.1f}%"]
                    for name, value in limit["saving_percent"].items()
                ],
            ),
            f"The most is {most['c']:.1f}% here and {most['b']:.1f}% on BAF. Do not read the card "
            "numbers as room for combining: scaling the trees alone perfectly already saves "
            f"{limit['saving_percent']['trees alone']:.1f}% here, against "
            f"{other['saving_percent']['trees alone']:.1f}% on BAF. So bad scaling did not shape "
            "the BAF results. The models rank fraud with a correlation of "
            f"{min(alike[0]):.2f} to {max(alike[0]):.2f} here, "
            f"against {min(alike[1]):.2f} to {max(alike[1]):.2f} on BAF.",
            "",
            "## Limits of these results",
            "",
            "- Periods 2 and 3 were used to choose, and period 3 also chose the model settings.",
            "- The network failed on period 3 in some seeds: its PR-AUC ranged from "
            f"{min(_scores(entries, 'neural_network', 3)):.2f} to "
            f"{max(_scores(entries, 'neural_network', 3)):.2f}. We have not found out why.",
            "- DAUNT was rebuilt from its paper with our three models instead of its five.",
            "- Late answers and imperfect reviewers are not tested yet. That is stage 4.",
            "- The data has no age or income, so fairness cannot be checked here.",
            "",
            "## Runs behind these numbers",
            "",
            f"{len(entries)} recorded runs on {entries[0]['hardware']}.",
            "",
            *(
                f"- {title}: `{runs[0]['run_id']}` to `{runs[-1]['run_id']}` ({len(runs)})"
                for title, stage in (
                    ("Tuning", TUNE_STAGE),
                    ("Longer trees", ROUNDS_STAGE),
                    ("Base scores", rolling.STAGE),
                    ("Ways of combining", SEARCH_STAGE),
                    ("Weighting limit", CEILING_STAGE),
                    ("Scaling check", SCALING_STAGE),
                )
                if (runs := [e for e in entries if e["stage"] == stage])
            ),
            "",
        ]
    )
