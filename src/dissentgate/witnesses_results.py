"""Writes docs/results/witnesses.md from the record. It reads no data and fits nothing."""

from __future__ import annotations

from typing import Any

import numpy as np

from dissentgate import witness_gate, witnesses
from dissentgate.datasets import CARDS
from dissentgate.health import CHANCE
from dissentgate.recorder import publishable
from dissentgate.stage3 import CONFIRM_STAGE
from dissentgate.stage3_report import _table
from dissentgate.witnesses import (
    APPROACHES,
    BEST,
    COMBINED,
    ONE,
    PERIODS,
    SEEDS,
    SHUFFLED,
    TRUST,
)

Entry = dict[str, Any]
ALL = (*APPROACHES, *COMBINED)
FIRST, REPEAT = "first fraud on a card", "repeat fraud on a card"
NO_PAST = "fraud on a card without a past"


def comparison(runs: list[Entry]) -> dict[str, Any]:
    """Metrics of the one comparison, after checking that no run behind it is missing."""
    [final] = [e for e in runs if e["stage"] == witnesses.COMPARE_STAGE]
    scored = [e for e in runs if e["stage"] == witnesses.SCORES_STAGE]
    found = sorted((e["config"]["month"], e["seed"]) for e in scored if e["config"]["arm"] == "all")
    if found != [(p, s) for p in PERIODS for s in SEEDS]:
        raise RuntimeError("some witness scores are missing or repeated")
    metrics: dict[str, Any] = final["metrics"]
    return metrics


def cost(metrics: dict[str, Any], name: str, period: int) -> float:
    """Average over seeds of the cost per 1,000 payments."""
    values = [
        r["cost_per_1000"]
        for r in metrics["rows"]
        if r["approach"] == name and r["period"] == period
    ]
    return float(np.mean(values))


def share(metrics: dict[str, Any], name: str, period: int, group: str, action: str) -> float:
    """Average over seeds of how many in 100 payments of a group got this action."""
    values = [
        r["outcomes"][group][action]
        for r in metrics["rows"]
        if r["approach"] == name and r["period"] == period
    ]
    return float(100 * np.mean(values))


def against_best(metrics: dict[str, Any], name: str, period: int) -> float:
    return 1 - cost(metrics, name, period) / cost(metrics, BEST, period)


def leaks(runs: list[Entry]) -> bool:
    [run] = [
        e for e in runs if e["stage"] == witnesses.SCORES_STAGE and e["config"]["arm"] == SHUFFLED
    ]
    return bool(run["metrics"]["pr_auc"] >= CHANCE * run["metrics"]["fraud_rate"])


def _title(name: str) -> str:
    return name[0].upper() + name[1:]


def last_round(final: Entry) -> list[str]:
    """The section on the last round: the card witness only where fraud is already confirmed."""
    m = final["metrics"]
    main, control = witness_gate.MAIN, witness_gate.CONTROL
    keys = [f"{main} / {b}" for b in (BEST, control)]
    saved = [[m["savings"][k][str(p)]["saving"] for p in PERIODS] for k in keys]
    cause = min(saved[1]) > 0

    def pair_of(form: str, values: list[float]) -> str:
        return " / ".join(format(v, form) for v in values)

    def row(name: str) -> list[str]:
        cells = [
            pair_of(form, [share(m, name, p, group, action) for p in PERIODS])
            for group, action, form in (
                ("fraud", "approve", ".1f"),
                (FIRST, "approve", ".1f"),
                (REPEAT, "approve", ".1f"),
                ("fraud on a card with confirmed fraud", "approve", ".1f"),
                ("honest", "block", ".2f"),
            )
        ]
        return [_title(name), *cells, pair_of(".0f", [cost(m, name, p) for p in PERIODS])]

    def saving_cells(key: str) -> list[str]:
        return [
            f"{v['saving']:+.1%} ({v['range'][0]:+.1%} to {v['range'][1]:+.1%})"
            for v in (m["savings"][key][str(p)] for p in PERIODS)
        ]

    gates = [m["gates"][str(p)] for p in PERIODS]
    return [
        "## Last round: the card witness speaks only after confirmed fraud",
        "",
        f"- **Zone against the best trees: {m['zone']}.** "
        + (
            "By the rules, the owner is asked about one confirmation on period 4."
            if m["goes_on"]
            else "By the rules, combining models ends on this data."
        ),
        "- **Is the second model the cause of any saving?** "
        + (
            "Yes, the control is dearer on both periods."
            if cause
            else "Not shown. The control, which has no second model, is not dearer on both periods."
        ),
        "- Payments on cards with fraud confirmed in an earlier period: "
        f"{pair_of('.1%', [g['share_of_payments'] for g in gates])} of all payments, with "
        f"{pair_of('.0%', [g['share_of_frauds'] for g in gates])} of all frauds.",
        "",
        "Out of 100, period 2 / period 3. The last column is the cost per 1,000 payments.",
        "",
        *_table(
            [
                "Version",
                "Frauds missed",
                "First frauds missed",
                "Repeat frauds missed",
                "Missed on cards with confirmed fraud",
                "Honest payments blocked",
                "Cost",
            ],
            [row(n) for n in witness_gate.NAMES],
        ),
        "Saving of the card witness version, with the 95% range.",
        "",
        *_table(
            ["Compared with", *(f"Period {p}" for p in PERIODS)],
            [[_title(k.split(" / ")[1]), *saving_cells(k)] for k in keys],
        ),
    ]


def write_report(recorded: list[Entry]) -> str:
    stages = (witnesses.SCORES_STAGE, witnesses.COMPARE_STAGE, witness_gate.STAGE)
    runs = [e for e in CARDS.runs(recorded) if e["stage"] in stages]
    for entry in runs:
        if reasons := publishable(entry):
            raise RuntimeError(f"{entry['run_id']} cannot be published: {', '.join(reasons)}")
    if any(e["stage"] == CONFIRM_STAGE for e in CARDS.runs(recorded)):
        raise RuntimeError("period 4 was used; this page describes the time before that")
    m = comparison(runs)
    [final] = [e for e in runs if e["stage"] == witness_gate.STAGE]
    main = f"{TRUST} / {ONE}"
    beaten = [n for n in ALL if n != BEST and all(against_best(m, n, p) > 0 for p in PERIODS)]

    def pair_of(form: str, values: list[float]) -> str:
        return " / ".join(format(v, form) for v in values)

    def people_row(name: str) -> list[str]:
        cells = [
            pair_of(".0f", [share(m, name, p, group, action) for p in PERIODS])
            for group, action in (
                ("fraud", "approve"),
                (FIRST, "approve"),
                (REPEAT, "approve"),
                (NO_PAST, "approve"),
            )
        ]
        blocked = pair_of(".1f", [share(m, name, p, "honest", "block") for p in PERIODS])
        return [_title(name), *cells, blocked]

    def cost_row(name: str) -> list[str]:
        change = (
            "" if name == BEST else pair_of("+.1%", [against_best(m, name, p) for p in PERIODS])
        )
        return [_title(name), *(f"{cost(m, name, p):.0f}" for p in PERIODS), change]

    def zone_row(key: str) -> list[str]:
        new, old = key.split(" / ")
        cells = []
        for p in PERIODS:
            found = m["savings"][key][str(p)]
            low, high = found["range"]
            cells.append(f"{found['saving']:+.1%} ({low:+.1%} to {high:+.1%})")
        return [_title(new), old, *cells, f"**{m['zones'][key]}**"]

    def context(kind: str, key: str, period: int) -> list[Any]:
        rows = [r for r in m["rows"] if r["approach"] == "context" and r["period"] == period]
        return [r[kind][key] for r in rows]

    def rescue_row(key: str) -> list[str]:
        return [
            _title(key),
            *(f"{np.mean([v for v in context('rescue', key, p)]):.0%}" for p in PERIODS),
        ]

    def reputation_rows(kind: str) -> list[list[str]]:
        return [
            [f"{_title(kind)}, period {p}"]
            + [f"{v:.0%}" for v in np.mean(context("reputation", kind, p), axis=0)]
            for p in PERIODS
        ]

    return "\n".join(
        [
            "# Do witnesses with separate evidence beat one model?",
            "",
            "Generated by `dissentgate witnesses-report` from `experiments/registry.jsonl`. "
            "Do not edit by hand.",
            "",
            f"- **Zone of the main approach, {TRUST}: {m['zones'][main]}.** It is compared with "
            "one model that sees all the evidence.",
            "- **Cheaper than the best trees so far on both periods:** "
            + (", ".join(beaten) if beaten else "none of the approaches")
            + ".",
            "",
            "The zones and what follows from them were [written before the runs]"
            "(../DECISIONS.md). Data: [card payments](../data/cards.md) (IEEE-CIS), boosted trees "
            f"with their recorded settings, {len(SEEDS)} seeds. Period 4 and the test period were "
            "not used.",
            "",
            "- **Payment witness:** sees this payment only.",
            "- **Card witness:** sees the card's past and how unusual this payment is for it.",
            "- **Crowd witness:** sees other cards that share a device, area, email provider, "
            "amount or number range.",
            "",
            "## Out of 100",
            "",
            "Every cell shows period 2 / period 3. Missed means approved: neither blocked nor sent "
            "to a person. Every approach may send 5% of payments to a person.",
            "",
            *_table(
                [
                    "Approach",
                    "Frauds missed",
                    "First frauds missed",
                    "Repeat frauds missed",
                    "Frauds missed, card without a past",
                    "Honest payments blocked",
                ],
                [people_row(n) for n in ALL],
            ),
            "## Cost per 1,000 payments",
            "",
            "Missed fraud 100, wrong block 10, review 2. The last column was not part of the "
            "zones. It is shown because the best trees turned out to be the strongest rival.",
            "",
            *_table(
                [
                    "Approach",
                    *(f"Period {p}" for p in PERIODS),
                    "Saving against the best trees so far",
                ],
                [cost_row(n) for n in ALL],
            ),
            "## Zones",
            "",
            "Saving, with the 95% range from drawing whole card groups again and again.",
            "",
            *_table(
                ["Approach", "Compared with", *(f"Period {p}" for p in PERIODS), "Zone"],
                [zone_row(k) for k in m["zones"]],
            ),
            "## Do the witnesses catch what one model misses?",
            "",
            "Frauds that the model with all evidence approved, and how often such an alarm is "
            f"right. Blocking pays off from about {10 / 110:.0%}.",
            "",
            *_table(
                ["", *(f"Period {p}" for p in PERIODS)],
                [
                    rescue_row(k)
                    for k in next(r for r in m["rows"] if r["approach"] == "context")["rescue"]
                ],
            ),
            "## Who earned a reputation?",
            "",
            "Share of the say in *confidence and reputation*, averaged over seeds. A witness whose "
            "mistakes outweigh its hits has none.",
            "",
            *_table(
                ["", *(_title(w) for w in witnesses.WITNESSES)],
                [
                    row
                    for k in ("card with a past", "card without a past")
                    for row in reputation_rows(k)
                ],
            ),
            *last_round(final),
            "## Limits of these results",
            "",
            "- Trained on shuffled answers, the model with all evidence "
            + (
                "still beat chance, which points to a leak." if leaks(runs) else "stayed at chance."
            ),
            "- Periods 2 and 3 have been used many times. Nothing here is confirmed on unused "
            "data.",
            "- The data has no card number, so cards are guessed. A first fraud is the first on "
            "such a guessed card.",
            "- All models use settings chosen for the older trees. Other settings could suit the "
            "witnesses better; this was not tried.",
            "- **Simulated:** reviewers are always right, and answers are known at the start of "
            "the next period.",
            "",
            "## Runs behind these numbers",
            "",
            f"{len(runs)} recorded runs on {runs[0]['hardware']}, from `{runs[0]['run_id']}` to "
            f"`{runs[-1]['run_id']}`.",
            "",
        ]
    )
