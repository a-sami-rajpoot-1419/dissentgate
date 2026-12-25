"""The published page on first frauds must say exactly what the record says."""

import copy
from pathlib import Path
from typing import Any

import pytest

from dissentgate import first_frauds
from dissentgate.first_frauds_results import write_report
from dissentgate.recorder import AppendOnlyLog

ROOT = Path(__file__).parent.parent


@pytest.fixture(scope="module")
def entries() -> list[dict[str, Any]]:
    return AppendOnlyLog(ROOT / "experiments/registry.jsonl").verify()


def test_the_page_matches_the_record(entries: list[dict[str, Any]]) -> None:
    page = (ROOT / "docs/results/first-frauds.md").read_text()
    assert page == write_report(entries)
    assert "{" not in page and "nan" not in page


def test_the_answers_follow_the_record(entries: list[dict[str, Any]]) -> None:
    changed = copy.deepcopy(entries)
    study = next(e for e in changed if e["stage"] == first_frauds.STUDY_STAGE)
    for period in study["metrics"]["periods"].values():
        for groups in period["groups"]:
            groups["true frauds"]["device"] = [0.25, 0.07]
            groups["suspicious payments"]["device"] = [0.25, 0.1]
        for row in period["reviews"]:
            row["cost_per_1000"] = 1000 + row["capacity"]
    page = write_report(changed)
    assert "in groups?** Yes, by device.\n" in page  # but not visible in time
    assert "pay?** No" in page


def test_missing_or_unclean_runs_cannot_be_published(entries: list[dict[str, Any]]) -> None:
    scores = [e for e in entries if e["stage"] == first_frauds.SCORES_STAGE]
    with pytest.raises(RuntimeError, match="missing or repeated"):
        write_report([e for e in entries if e is not scores[0]])
    changed = copy.deepcopy(entries)
    study = next(e for e in changed if e["stage"] == first_frauds.STUDY_STAGE)
    study["uncommitted_changes"] = True
    with pytest.raises(RuntimeError, match="cannot be published"):
        write_report(changed)
