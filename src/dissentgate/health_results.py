"""Writes docs/results/health-check.md from the record. It reads no data and fits nothing."""

from __future__ import annotations

from typing import Any

import numpy as np

from dissentgate import bottleneck, health
from dissentgate.datasets import BAF, CARDS
from dissentgate.models import MODEL_NAMES
from dissentgate.recorder import publishable
from dissentgate.stage3 import CONFIRM_STAGE, SEEDS
from dissentgate.stage3_report import _table

Entry = dict[str, Any]
Values = dict[str, list[float]]
TREES, _, NET = MODEL_NAMES
FATES = {
    "Stopped": "stopped",
    "Approved, but some model stopped it": "approved, but some model stopped it",
    "Approved by every model": "approved by every model",
    "Stopped, trees missed it": "stopped, although the trees approved it",
    "Approved, trees stopped it": "approved, although the trees stopped it",
}
NAMES = {
    "boosted_trees": "Boosted trees",
    "logistic": "Logistic regression",
    "neural_network": "Neural network",
    "average": "equal average",
    "stacking": "stacking",
    "daunt": "DAUNT",
    "ours": "our method",
}
STAGES = (
    health.FIT_STAGE,
    health.ROUNDS_STAGE,
    health.LIMIT_STAGE,
    health.SAVED_STAGE,
    bottleneck.REPAIR_STAGE,
    bottleneck.SPLIT_STAGE,
)
STEPS = 3  # seeds used for the runs with different numbers of trees


def _seeds(chosen: list[Entry], wanted: list[int], what: str) -> list[Entry]:
    chosen = sorted(chosen, key=lambda e: e["seed"])
    if [e["seed"] for e in chosen] != wanted:
        raise RuntimeError(f"{what}: some health check runs are missing or repeated")
    return chosen


def fitted(runs: list[Entry], variant: str, where: str) -> Values:
    """PR-AUC per model, one value per seed in seed order."""
    chosen = _seeds(
        [e for e in runs if e["stage"] == health.FIT_STAGE and e["config"]["variant"] == variant],
        list(health.VARIANTS[variant].seeds),
        variant,
    )
    return {m: [e["metrics"][where][m]["pr_auc"] for e in chosen] for m in MODEL_NAMES}


def tree_steps(runs: list[Entry]) -> Values:
    """PR-AUC of the trees on period 3, per share of the chosen number of trees."""
    chosen = _seeds(
        [e for e in runs if e["stage"] == health.ROUNDS_STAGE], list(range(STEPS)), "tree counts"
    )
    return {
        str(s): [e["metrics"]["steps"][str(s)]["judged_on"]["pr_auc"] for e in chosen]
        for s in health.ROUND_STEPS
    }


def limits(runs: list[Entry], period: int, where: str) -> list[float]:
    """PR-AUC of the neural network, with or without the limit on extreme inputs."""
    chosen = _seeds(
        [e for e in runs if e["stage"] == health.LIMIT_STAGE and e["config"]["month"] == period],
        list(SEEDS),
        "input limit",
    )
    return [e["metrics"][where][NET]["pr_auc"] for e in chosen]


def limit_repairs(runs: list[Entry]) -> bool:
    """Rule 4: good enough on period 3 in every seed, and nearly nothing lost on period 2."""
    lost = np.mean(limits(runs, 2, "without")) - np.mean(limits(runs, 2, "with_limit"))
    enough = min(limits(runs, health.TARGET, "with_limit")) >= health.LIMIT_FIXES
    return bool(enough and lost <= health.LIMIT_COSTS)


def beats_chance(runs: list[Entry]) -> bool:
    """Rule 3 broken: some model learned from meaningless answers."""
    [run] = [
        e
        for e in runs
        if e["stage"] == health.FIT_STAGE and e["config"]["variant"] == "shuffled answers"
    ]
    most = health.CHANCE * run["metrics"]["fraud_rate_judged"]
    return any(run["metrics"]["judged_on"][m]["pr_auc"] >= most for m in MODEL_NAMES)


def cost_run(runs: list[Entry], repaired: bool = False) -> Entry:
    found = [
        e
        for e in runs
        if e["stage"] == bottleneck.SPLIT_STAGE and e["config"]["repaired"] == repaired
    ]
    replaced = {e["corrects"] for e in found}
    current = [e for e in found if e["run_id"] not in replaced]
    if len(current) != 1:
        raise RuntimeError("expected exactly one current cost split of each kind")
    return current[0]


def average(costs: Values) -> float:
    return float(np.mean([np.mean(v) for v in costs.values()]))


def helped(costs: dict[str, Values]) -> list[str]:
    """Rule 6: cheaper than every form of the trees, on both periods."""
    return [
        name
        for name in bottleneck.LEARNED
        if all(
            np.mean(costs[name][p]) < np.mean(costs[trees][p])
            for trees in bottleneck.TREES
            for p in costs[name]
        )
    ]


def margin(costs: dict[str, Values], method: str, period: str) -> str:
    """Percent cheaper than the strongest trees, and in how many seeds."""
    a, b = costs[method][period], costs[bottleneck.STRONGEST][period]
    cheaper = sum(x < y for x, y in zip(a, b, strict=True))
    saving = 100 * (1 - np.mean(a) / np.mean(b))
    return f"{saving:+.2f}% on period {period} ({cheaper} of {len(a)} seeds)"


def fate(run: Entry, method: str) -> dict[str, float]:
    rows = [f for f in run["metrics"]["fates"] if f["method"] == method]
    return {title: float(np.mean([r[k] for r in rows])) for title, k in FATES.items()}


def prevented(run: Entry, group: str, period: int) -> tuple[float, float] | None:
    """Fraud rate of the group, and the share of its loss that the trees prevent."""
    rows = [
        r for r in run["metrics"]["loss_prevented"] if r["group"] == group and r["period"] == period
    ]
    values = [r[bottleneck.PLAIN] for r in rows if r[bottleneck.PLAIN] is not None]
    return (rows[0]["fraud_rate"], float(np.mean(values))) if values else None


def _change(new: list[float], old: list[float]) -> str:
    return f"{100 * (np.mean(new) / np.mean(old) - 1):+.1f}%"


def _span(values: list[float]) -> str:
    low, high = f"{min(values):.3f}", f"{max(values):.3f}"
    return f"{np.mean(values):.3f}" + ("" if low == high else f" ({low} to {high})")


def _yes(value: bool) -> str:
    return "yes" if value else "no"


def write_report(recorded: list[Entry]) -> str:
    runs = {s.name: [e for e in s.runs(recorded) if e["stage"] in STAGES] for s in (CARDS, BAF)}
    everything = [e for s in runs.values() for e in s]
    for entry in everything:
        if reasons := publishable(entry):
            raise RuntimeError(f"{entry['run_id']} cannot be published: {', '.join(reasons)}")
    if any(e["stage"] == CONFIRM_STAGE for e in recorded):
        raise RuntimeError("period 4 was used; this page describes the time before that")
    cards, baf = runs[CARDS.name], runs[BAF.name]
    splits = {
        "Card payments": cost_run(cards),
        "Card payments, network repaired": cost_run(cards, repaired=True),
        "Account applications": cost_run(baf),
    }
    larger = {
        max(s, key=lambda k: s[k])
        for s in (e["metrics"]["share_of_avoidable_cost"] for e in splits.values())
    }
    if len(larger) == 1:
        [guilty] = larger
        verdict = f"**The {guilty}, on both datasets.**"
    else:
        verdict = "**It depends on the data.**"
    repaired = splits["Card payments, network repaired"]["metrics"]["cost_per_1000"]
    won = helped(repaired)
    retest = (
        f"With the network repaired, {' and '.join(NAMES[w] for w in won)} cost less than the "
        "trees on both periods, which meets the rule. Saving against the strongest trees: "
        + "; ".join(
            f"{NAMES[w]} {' and '.join(margin(repaired, w, p) for p in repaired[w])}" for w in won
        )
        + ". That is a reason for a new round, not a confirmed result."
        if won
        else "With the network repaired, neither stacking nor our method cost less than the trees "
        "on both periods."
    )

    def cost_row(name: str, entry: Entry) -> list[str]:
        m = entry["metrics"]
        costs, best, shares = m["cost_per_1000"], m["best_consensus"], m["share_of_avoidable_cost"]
        ideal = min(
            average(costs[best]), *(average(m["same_period"][k]) for k in ("stacking", "ours"))
        )
        return [
            name,
            f"{average(costs[bottleneck.PLAIN]):.1f}",
            f"{average(costs[bottleneck.STRONGEST]):.1f}",
            f"{average(costs[best]):.1f} ({NAMES[best]})",
            f"{ideal:.1f}",
            f"{shares['consensus']:.1%}",
            f"{shares['models']:.1%}",
        ]

    def fate_row(name: str, entry: Entry) -> list[str]:
        best = entry["metrics"]["best_consensus"]
        return [f"{name} ({NAMES[best]})", *(f"{v:.1%}" for v in fate(entry, best).values())]

    def retest_rows() -> list[list[str]]:
        before, after = (
            splits[k]["metrics"]["cost_per_1000"]
            for k in ("Card payments", "Card payments, network repaired")
        )
        names = {
            bottleneck.PLAIN: "Boosted trees, as they are",
            TREES: "Boosted trees, simplest correction",
            bottleneck.ALONE: "Boosted trees, best correction, no use of other models",
            bottleneck.STRONGEST: "Boosted trees, best correction and reviews",
        }
        names |= {k: NAMES[k][0].upper() + NAMES[k][1:] for k in bottleneck.CONSENSUS}
        names |= {m: f"{NAMES[m]} alone, corrected" for m in MODEL_NAMES[1:]}
        return [
            [label, *(f"{np.mean(c[k][p]):.1f}" for p in before[k] for c in (before, after))]
            for k, label in names.items()
        ]

    def group_row(group: str) -> list[str]:
        found = [prevented(splits["Card payments"], group, p) for p in bottleneck.PERIODS]
        return [group, *(f"{f[1]:.0%} (fraud {f[0]:.1%})" if f else "–" for f in found)]

    fits = {
        name: {v: fitted(r, v, "judged_on") for v in health.VARIANTS}
        for name, r in (("Card payments", cards), ("Account applications", baf))
    }
    seen = {
        "Card payments": fitted(cards, "all rows", "trained_on"),
        "Account applications": fitted(baf, "all rows", "trained_on"),
    }
    steps = {"Card payments": tree_steps(cards), "Account applications": tree_steps(baf)}
    learned = [n for n, r in (("card payments", cards), ("applications", baf)) if beats_chance(r)]
    groups = list(
        dict.fromkeys(r["group"] for r in splits["Card payments"]["metrics"]["loss_prevented"])
    )
    weeks = [g for g in groups if g.startswith("week")]
    broken, fixed = (limits(cards, health.TARGET, w) for w in ("without", "with_limit"))
    return "\n".join(
        [
            "# Health check: is it the models or the consensus?",
            "",
            "Generated by `dissentgate health-report` from `experiments/registry.jsonl`. "
            "Do not edit by hand.",
            "",
            f"Which one holds our decisions back? {verdict} {retest}",
            "",
            "The [rules](../DECISIONS.md) were written before the runs they judge. Data: "
            "[card payments](../data/cards.md) (IEEE-CIS) and [account applications]"
            "(../data/baf.md) (BAF). Period 4 and the test periods were not used.",
            "",
            "## Where the cost comes from",
            "",
            "Cost per 1,000 decisions with 5% reviewed, average of periods 2 and 3 and "
            f"{len(SEEDS)} seeds. Missed fraud 100, wrong block 10, review 2. Reviews alone cost "
            f"{bottleneck.FLOOR:.0f}, so only the cost above can be avoided. **Ideal weights** are "
            "learned from other cases of the same period, which is impossible in real use. "
            "What they save is the consensus's part. What remains is the models' part.",
            "",
            *_table(
                [
                    "Data",
                    "Trees as they are",
                    "Strongest trees",
                    "Best consensus",
                    "With ideal weights",
                    "Consensus's part",
                    "Models' part",
                ],
                [cost_row(k, v) for k, v in splits.items()],
            ),
            "The models' part is not all removable: no one knows how much of this fraud can be "
            "told apart from honest payments with the information in the data.",
            "",
            "## What happened to each fraud",
            "",
            "Share of all fraud, under the best consensus, compared with what each model would "
            "have done alone. Every model alone has its own blocks and its own 5% of reviews, so "
            "catching everything any model stops would need more reviews and wrong blocks.",
            "",
            *_table(
                [
                    "Data",
                    "Stopped",
                    "Approved, but some model stopped it",
                    "Approved by every model",
                    "Stopped, trees missed it",
                    "Approved, trees stopped it",
                ],
                [fate_row(k, v) for k, v in splits.items()],
            ),
            "## The neural network was broken, and is repaired",
            "",
            'On card payments, rare "value missing" columns became extreme inputs. Capping '
            f"rescaled inputs at {health.LIMIT:.0f} changed its PR-AUC on period 3 from "
            f"{_span(broken)} to {_span(fixed)}. Repaired by the rule: "
            f"{_yes(limit_repairs(cards))}. Cost per 1,000 before and after, with the recorded "
            "settings and no new tuning:",
            "",
            *_table(
                ["Method"]
                + [f"Period {p}, {w}" for p in bottleneck.PERIODS for w in ("before", "after")],
                retest_rows(),
            ),
            "## Are the models overfitted?",
            "",
            "PR-AUC of the trees: 1 is perfect. By the rule, overfitting is harmful if half as "
            "many trees do at least as well on period 3. The change shows how much fewer trees "
            "would gain.",
            "",
            *_table(
                [
                    "Data",
                    "Rows it trained on",
                    "Period 3",
                    "Half as many trees",
                    "Twice as many",
                    "Harmful by the rule",
                ],
                [
                    [
                        name,
                        _span(seen[name][TREES]),
                        _span(fits[name]["all rows"][TREES]),
                        f"{_span(s['0.5'])}, {_change(s['0.5'], s['1.0'])}",
                        f"{_span(s['2.0'])}, {_change(s['2.0'], s['1.0'])}",
                        _yes(health.overfitting_harms(s["1.0"], s["0.5"])),
                    ]
                    for name, s in steps.items()
                ],
            ),
            "Trained on shuffled answers, "
            + (
                f"some model still beat chance on {' and '.join(learned)}, which points to a leak."
                if learned
                else "no model beat chance on either dataset, so the answers do not leak in."
            ),
            "",
            "## Would more data help?",
            "",
            "PR-AUC on period 3 after training on less. By the rule, rows help if going from half "
            f"to all of them adds at least {health.ROWS_HELP:.0%} on average and something in "
            "every seed.",
            "",
            *_table(
                [
                    "Data",
                    "Model",
                    "An eighth",
                    "A quarter",
                    "Half",
                    "All",
                    "Gain from half to all",
                    "More rows help",
                ],
                [
                    [
                        name,
                        NAMES[m],
                        *(
                            f"{np.mean(f[v][m]):.3f}"
                            for v in ("an eighth", "a quarter", "half of the rows", "all rows")
                        ),
                        _change(f["all rows"][m][:STEPS], f["half of the rows"][m]),
                        _yes(health.rows_help(f["all rows"][m], f["half of the rows"][m])),
                    ]
                    for name, f in fits.items()
                    for m in MODEL_NAMES
                ],
            ),
            "The gain compares the same three seeds. On card payments the two weaker models were "
            "trained without the cap, so their rows are not reliable.",
            "",
            "Age matters too. PR-AUC of the trees on period 3 when trained on:",
            "",
            *_table(
                ["Data", "Oldest period", "Latest period", "Two latest", "All three"],
                [
                    [
                        name,
                        *(
                            f"{np.mean(f[v][TREES]):.3f}"
                            for v in (
                                "oldest period only",
                                "latest period only",
                                "two latest periods",
                                "all rows",
                            )
                        ),
                    ]
                    for name, f in fits.items()
                ],
            ),
            "## Where money is lost on card payments",
            "",
            "Share of the fraud loss that the trees prevent, after the cost of reviews and wrong "
            "blocks. 100% is perfect, 0% is no better than approving everything.",
            "",
            *_table(
                ["Payments", *(f"Period {p}" for p in bottleneck.PERIODS)],
                [group_row(g) for g in [*weeks, *(g for g in groups if g not in weeks)]],
            ),
            "## Limits of these results",
            "",
            "- Periods 2 and 3 were used in earlier rounds, and period 3 also chose the model "
            "settings, so these numbers are slightly flattering.",
            "- The split covers rules that weight our three scores. A model with new information "
            "is outside it.",
            "- The rule for the cap was written after an unrecorded look at input sizes.",
            "- **Simulated:** reviewers are always right, and answers are known at the start of "
            "the next period.",
            "",
            "## Runs behind these numbers",
            "",
            f"{len(everything)} recorded runs on {everything[0]['hardware']}.",
            "",
            *(
                f"- {name}, `{stage}`: {len(found)}, from `{found[0]['run_id']}` to "
                f"`{found[-1]['run_id']}`"
                for name, r in runs.items()
                for stage in STAGES
                if (found := [e for e in r if e["stage"] == stage])
            ),
            "",
        ]
    )
