"""The published page on the witnesses must say exactly what the record says."""

import copy
from pathlib import Path
from typing import Any

import pytest

from dissentgate import witness_gate, witnesses
from dissentgate.recorder import AppendOnlyLog
from dissentgate.witnesses_results import write_report

ROOT = Path(__file__).parent.parent


@pytest.fixture(scope="module")
def entries() -> list[dict[str, Any]]:
    return AppendOnlyLog(ROOT / "experiments/registry.jsonl").verify()


def test_the_page_matches_the_record(entries: list[dict[str, Any]]) -> None:
    page = (ROOT / "docs/results/witnesses.md").read_text()
    assert page == write_report(entries)
    assert "{" not in page and "nan" not in page


def test_the_verdict_follows_the_costs(entries: list[dict[str, Any]]) -> None:
    changed = copy.deepcopy(entries)
    found = next(e for e in changed if e["stage"] == witnesses.COMPARE_STAGE)["metrics"]
    for row in found["rows"]:
        if row["approach"] == witnesses.TRUST:
            row["cost_per_1000"] = 1000.0
    found["zones"][f"{witnesses.TRUST} / {witnesses.ONE}"] = "clear yes"
    page = write_report(changed)
    assert "learned trust: clear yes.**" in page
    assert "on both periods:** learned trust." in page


def test_the_last_round_follows_the_record(entries: list[dict[str, Any]]) -> None:
    changed = copy.deepcopy(entries)
    found = next(e for e in changed if e["stage"] == witness_gate.STAGE)["metrics"]
    found["goes_on"] = True
    for periods in found["savings"].values():
        for value in periods.values():
            value["saving"] = 0.04
    page = write_report(changed)
    assert "one confirmation on period 4" in page
    assert "the control is dearer on both periods" in page


def test_missing_or_unclean_runs_cannot_be_published(entries: list[dict[str, Any]]) -> None:
    kept = [
        e
        for e in entries
        if not (e["stage"] == witnesses.SCORES_STAGE and e["seed"] == max(witnesses.SEEDS))
    ]
    with pytest.raises(RuntimeError, match="missing or repeated"):
        write_report(kept)
    changed = copy.deepcopy(entries)
    next(e for e in changed if e["stage"] == witnesses.COMPARE_STAGE)["uncommitted_changes"] = True
    with pytest.raises(RuntimeError, match="cannot be published"):
        write_report(changed)
