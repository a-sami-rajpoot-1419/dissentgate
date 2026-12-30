"""The numbers shown on the website, taken from the experiment record.

Nothing on the site is typed in by hand except the scores in `COPIED`, which other sites measured.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from dissentgate import benchmarks, research_story
from dissentgate.final_exam import LATE_ANSWERS, NETWORK, NO_ANSWERS, TREES
from dissentgate.history import PAGE
from dissentgate.policy import Costs

SITE_FILE = Path("web/data/results.json")
COPIED = {
    "kaggle": {
        "withMemory": {"score": 0.8951, "place": 4549},
        "withoutMemory": {"score": 0.9111, "place": 3153},
        "teams": 6351,
        "source": "https://www.kaggle.com/competitions/ieee-fraud-detection/leaderboard",
        "copiedOn": "2026-12-29",
    },
    "published": {
        "network": NETWORK,
        "trees": TREES,
        "source": PAGE,
        "copiedOn": "2026-12-28",
    },
}


def _last(entries: list[dict[str, Any]], stage: str) -> dict[str, Any]:
    done = [e for e in entries if e["stage"] == stage and e["status"] == "completed"]
    return done[-1]


def collect(entries: list[dict[str, Any]]) -> dict[str, Any]:
    exam, vote, ask = (_last(entries, s) for s in ("final-exam", "final-try", "review-line"))
    results = exam["metrics"]["results"]
    strict, late = results[NO_ANSWERS], results[LATE_ANSWERS]
    halves = list(late["by half year"].values())
    partner = vote["metrics"]["partners"]["best network"]
    line = ask["metrics"]
    return {
        "runs": len(entries),
        "exam": {
            "run": exam["run_id"],
            "caught": strict["caught"],
            "range": strict["range"],
            "caughtWithAnswers": late["caught"],
            "rangeWithAnswers": late["range"],
            "payments": exam["metrics"]["payments"],
            "frauds": exam["metrics"]["frauds"],
            "typicalMs": exam["metrics"]["live"]["typical ms"],
            "firstHalfYear": halves[0]["caught"],
            "lastHalfYear": halves[-1]["caught"],
            "breachedShops": strict["by pattern"]["breached shop"]["caught"],
        },
        "voting": {
            "run": vote["run_id"],
            "alone": vote["metrics"]["alone"],
            "joined": partner["joined"],
        },
        "gate": {
            "run": ask["run_id"],
            "askFrom": line["chance asked, lowest"],
            "askTo": line["chance asked, highest"],
            "blockLineWithoutPeople": Costs().block_line,
            "shareAsked": line["share asked"],
        },
        "copiedByHand": COPIED,
    }


def files(entries: list[dict[str, Any]]) -> dict[Path, str]:
    """Everything the website and the generated documents take from the record."""
    site = collect(entries)
    story = research_story.collect(entries, COPIED)
    numbers = benchmarks.collect(site)
    return {
        SITE_FILE: json.dumps(site, indent=2) + "\n",
        research_story.SITE_FILE: json.dumps(story, indent=2) + "\n",
        research_story.METHODS_PAGE: research_story.methods_page(story),
        benchmarks.SITE_FILE: json.dumps(numbers, indent=2) + "\n",
        benchmarks.PAGE: benchmarks.page(site, numbers),
    }
