"""When should the live model ask a person? Set once, on 2017, with the rehearsal model.

The scores are those of the practice exam, which already judged 2017. Nothing is trained and the
sealed years are not touched. The rules are in docs/DECISIONS.md.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from dissentgate import history_files, signal_check
from dissentgate.baf import DataError
from dissentgate.final_exam import LATE_ANSWERS, PAPERS, STAGE
from dissentgate.history import Floats, Ints, Marks, minutes
from dissentgate.policy import Costs, saved_by_review
from dissentgate.recorder import Registry, file_hash

REVIEW_STAGE = "review-line"
SHARE = 0.005  # at most this share of payments goes to a person
CAREFUL = (1.0, 0.9, 0.7)  # how often reviewers are right


def line(chance: Floats, share: float = SHARE) -> float:
    """The smallest expected saving that sends at most `share` of the payments to a person."""
    saving = np.sort(saved_by_review(chance))[::-1]
    allowed = int(share * len(saving))
    return max(0.0, float(saving[allowed]))


def outcome_of(chance: Floats, y: Ints, asked: Marks, right: float) -> dict[str, float]:
    """Cost per 1,000 payments and fraud caught, with reviewers who are right this often."""
    cost = Costs()
    block = chance >= cost.block_line
    wrong = np.where(y == 1, cost.missed_fraud * ~block, cost.wrong_block * block)
    slip = (1 - right) * np.where(y == 1, cost.missed_fraud, cost.wrong_block)
    paid = np.where(asked, cost.review + slip, wrong)
    stopped = np.where(asked, right, block)
    return {"cost per 1,000": float(1000 * paid.mean()), "caught": float(stopped[y == 1].mean())}


def run(registry: Registry, prepared: Path, scores: Path) -> None:
    pay, _ = history_files.load(prepared)
    paper = PAPERS["practice"]
    now = pay.take((pay.minute >= minutes(paper.start)) & (pay.minute < minutes(paper.stop)))
    plan = signal_check.make_plan(
        REVIEW_STAGE,
        "Asking a person about at most 0.5% of payments costs less than asking nobody, also when "
        "reviewers are right in 90 of 100 cases.",
        prepared,
        len(now),
        {"judge": [paper.start, paper.stop], "share": SHARE, "scores": file_hash(scores)},
    )
    with registry.run(plan) as outcome:
        with np.load(scores, allow_pickle=False) as stored:
            row, chance = stored["row"], stored["late"]
        counts = signal_check.counted(now)
        practice = next(
            e["metrics"]["results"][LATE_ANSWERS]["caught"]
            for e in registry.log.verify()
            if e["stage"] == STAGE and e["metrics"].get("step") == "practice"
        )
        if not np.array_equal(row, now.row) or not np.isclose(
            signal_check.caught(chance[counts], now.fraud[counts])[0], practice
        ):
            raise DataError(f"{scores} does not hold the recorded scores of 2017")
        over = line(chance)
        asked = saved_by_review(chance) > over
        p, y, sent = chance[counts], now.fraud[counts], asked[counts]
        results: dict[str, Any] = {
            "nobody asked": outcome_of(p, y, np.zeros(len(p), dtype=bool), 1.0),
            **{f"reviewers right {r:.0%}": outcome_of(p, y, sent, r) for r in CAREFUL},
        }
        outcome.metrics = {
            "ask when a review saves more than": over,
            "chance asked, lowest": float(chance[asked].min()),
            "chance asked, highest": float(chance[asked].max()),
            "share asked": float(asked.mean()),
            "share worth asking": float((saved_by_review(chance) > 0).mean()),
            "frauds counted": int(y.sum()),
            "results": results,
        }
        outcome.finding = f"A person is asked when a review saves more than {over:.3f} points."
    print(json.dumps(outcome.metrics, indent=1), outcome.finding, flush=True)
