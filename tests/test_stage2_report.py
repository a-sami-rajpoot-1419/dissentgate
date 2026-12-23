"""The published stage 2 page must say exactly what the record says."""

import copy
from pathlib import Path

import pytest

from dissentgate.recorder import AppendOnlyLog
from dissentgate.stage2_report import verdicts, write_report

ROOT = Path(__file__).parent.parent
STAGES = ("2-tuning", "2-models")


@pytest.fixture(scope="module")
def entries() -> list[dict[str, object]]:
    recorded = AppendOnlyLog(ROOT / "experiments/registry.jsonl").verify()
    return [e for e in recorded if e["stage"] in STAGES and e["dataset"] == "baf-base"]


def test_the_page_matches_the_record(entries: list[dict[str, object]]) -> None:
    assert (ROOT / "docs/results/stage-2.md").read_text() == write_report(entries)


def test_no_test_month_was_measured(entries: list[dict[str, object]]) -> None:
    for entry in entries:
        assert "test" not in entry["metrics"]  # type: ignore[operator]
        assert all(p["month"] <= 4 for p in entry["per_period"])  # type: ignore[attr-defined]


def test_runs_that_may_not_be_published_are_refused(entries: list[dict[str, object]]) -> None:
    changed = copy.deepcopy(entries)
    changed[-1]["uncommitted_changes"] = True
    with pytest.raises(RuntimeError, match="not committed"):
        write_report(changed)
    with pytest.raises(RuntimeError, match="one run per seed"):
        write_report(entries[:-1])


def test_a_verdict_can_be_no(entries: list[dict[str, object]]) -> None:
    changed = copy.deepcopy(entries)
    changed[-1]["metrics"]["calibrate"]["logistic"]["pr_auc"] += 0.1  # type: ignore[index]
    assert verdicts(entries)["repeat"][0]
    assert not verdicts(changed)["repeat"][0]
