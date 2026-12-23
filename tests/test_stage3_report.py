"""The published stage 3 page must say exactly what the record says."""

import copy
from pathlib import Path
from typing import Any

import pytest

from dissentgate.recorder import AppendOnlyLog
from dissentgate.stage3_report import STAGES, write_report

ROOT = Path(__file__).parent.parent


@pytest.fixture(scope="module")
def entries() -> list[dict[str, Any]]:
    recorded = AppendOnlyLog(ROOT / "experiments/registry.jsonl").verify()
    return [entry for entry in recorded if entry["stage"] in STAGES]


def test_the_page_matches_the_record(entries: list[dict[str, Any]]) -> None:
    assert (ROOT / "docs/results/stage-3.md").read_text() == write_report(entries)


def test_no_consensus_choice_used_month_4(entries: list[dict[str, Any]]) -> None:
    for entry in entries:
        if entry["stage"] == "3-search":
            assert set(entry["metrics"]["cost_per_1000"]) == {"2", "3"}
        assert entry["stage"] != "3-confirm"


def test_the_page_changes_when_a_result_changes(entries: list[dict[str, Any]]) -> None:
    changed = copy.deepcopy(entries)
    for entry in changed:
        if entry["stage"] == "3-members" and entry["model"] == "random forest":
            entry["decision"] = "investigate"
    assert "on both months for: random forest" in write_report(changed)
    changed[0]["uncommitted_changes"] = True
    with pytest.raises(RuntimeError, match="not committed"):
        write_report(changed)
