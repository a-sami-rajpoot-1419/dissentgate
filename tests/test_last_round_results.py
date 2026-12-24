"""The published page of the last round must say exactly what the record says."""

import copy
from pathlib import Path
from typing import Any

import pytest

from dissentgate.last_round_results import write_report
from dissentgate.recorder import AppendOnlyLog

ROOT = Path(__file__).parent.parent


@pytest.fixture(scope="module")
def entries() -> list[dict[str, Any]]:
    return AppendOnlyLog(ROOT / "experiments/registry.jsonl").verify()


def test_the_page_matches_the_record(entries: list[dict[str, Any]]) -> None:
    page = (ROOT / "docs/results/stage-3-last-round.md").read_text()
    assert page == write_report(entries)
    assert "{" not in page


def test_the_verdict_follows_the_numbers(entries: list[dict[str, Any]]) -> None:
    assert "**The rule was not met.**" in write_report(entries)
    changed = copy.deepcopy(entries)
    for e in changed:
        if e["stage"] == "3-last-search" and e["config"]["family"] == "ours":
            e["metrics"]["cost_per_1000"]["3"] = [1.0] * 5
    assert "**The rule was met** by our method" in write_report(changed)


def test_uncommitted_runs_and_a_used_period_4_are_refused(entries: list[dict[str, Any]]) -> None:
    changed = copy.deepcopy(entries)
    next(e for e in changed if e["stage"] == "3-last-search")["uncommitted_changes"] = True
    with pytest.raises(RuntimeError, match="not committed"):
        write_report(changed)
    [check] = [e for e in entries if e["stage"] == "3-scaling"]
    with pytest.raises(RuntimeError, match="period 4 was used"):
        write_report([*entries, {**check, "stage": "3-confirm"}])
