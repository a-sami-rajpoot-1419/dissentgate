"""The published page on reviews and attention must say exactly what the record says."""

import copy
from pathlib import Path
from typing import Any

import pytest

from dissentgate import attention
from dissentgate.attention_results import write_report
from dissentgate.recorder import AppendOnlyLog

ROOT = Path(__file__).parent.parent


@pytest.fixture(scope="module")
def entries() -> list[dict[str, Any]]:
    return AppendOnlyLog(ROOT / "experiments/registry.jsonl").verify()


def test_the_page_matches_the_record(entries: list[dict[str, Any]]) -> None:
    page = (ROOT / "docs/results/reviews-and-attention.md").read_text()
    assert page == write_report(entries)
    assert "{" not in page and "nan" not in page


def test_the_verdict_follows_the_record(entries: list[dict[str, Any]]) -> None:
    changed = copy.deepcopy(entries)
    found = next(e for e in changed if e["stage"] == attention.COMPARE_STAGE)["metrics"]
    found["goes_on"], found["limit_zones"]["90%"] = True, "mixed"
    page = write_report(changed)
    assert "90 of 100 cases: mixed.**" in page
    assert "one confirmation on period 4" in page


def test_missing_or_unclean_runs_cannot_be_published(entries: list[dict[str, Any]]) -> None:
    scores = [e for e in entries if e["stage"] == attention.SCORES_STAGE]
    with pytest.raises(RuntimeError, match="missing or repeated"):
        write_report([e for e in entries if e is not scores[0]])
    changed = copy.deepcopy(entries)
    next(e for e in changed if e["stage"] == attention.COMPARE_STAGE)["uncommitted_changes"] = True
    with pytest.raises(RuntimeError, match="cannot be published"):
        write_report(changed)
