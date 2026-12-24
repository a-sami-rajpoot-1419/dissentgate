"""The published health check must say exactly what the record says."""

import copy
from pathlib import Path
from typing import Any

import pytest

from dissentgate import bottleneck
from dissentgate.health_results import fate, helped, write_report
from dissentgate.recorder import AppendOnlyLog

ROOT = Path(__file__).parent.parent
SPLIT = "health-cost-split"


@pytest.fixture(scope="module")
def entries() -> list[dict[str, Any]]:
    return AppendOnlyLog(ROOT / "experiments/registry.jsonl").verify()


def test_the_page_matches_the_record(entries: list[dict[str, Any]]) -> None:
    page = (ROOT / "docs/results/health-check.md").read_text()
    assert page == write_report(entries)
    assert "{" not in page and "nan" not in page


def test_the_verdict_follows_the_numbers(entries: list[dict[str, Any]]) -> None:
    changed = copy.deepcopy(entries)
    for e in changed:
        if e["stage"] == SPLIT:
            e["metrics"]["share_of_avoidable_cost"] = {"consensus": 0.9, "models": 0.1}
    assert "**The consensus, on both datasets.**" in write_report(changed)
    current = [e for e in changed if e["stage"] == SPLIT][-1]
    current["metrics"]["share_of_avoidable_cost"] = {
        "consensus": 0.1,
        "models": 0.9,
    }
    assert "**It depends on the data.**" in write_report(changed)


def test_consensus_helps_only_if_cheaper_than_every_form_of_the_trees() -> None:
    trees = {name: {"2": [10.0], "3": [10.0]} for name in bottleneck.TREES}
    cheap = {"2": [8.0], "3": [8.0]}
    assert helped({**trees, "stacking": cheap, "ours": {"2": [8.0], "3": [10.5]}}) == ["stacking"]
    for name in bottleneck.TREES:
        stronger = {**trees, name: {"2": [10.0], "3": [7.0]}}
        assert helped({**stronger, "stacking": cheap, "ours": cheap}) == []


def test_every_fraud_is_counted_once(entries: list[dict[str, Any]]) -> None:
    for e in entries:
        if e["stage"] == SPLIT:
            for method in bottleneck.CONSENSUS:
                found = fate(e, method)
                parts = (
                    "Stopped",
                    "Approved, but some model stopped it",
                    "Approved by every model",
                )
                assert sum(found[k] for k in parts) == pytest.approx(1)


def test_unfit_records_are_refused(entries: list[dict[str, Any]]) -> None:
    changed = copy.deepcopy(entries)
    next(e for e in changed if e["stage"] == SPLIT)["uncommitted_changes"] = True
    with pytest.raises(RuntimeError, match="not committed"):
        write_report(changed)
    with pytest.raises(RuntimeError, match="exactly one current cost split"):
        write_report([e for e in entries if e["stage"] != SPLIT])
    with pytest.raises(RuntimeError, match="period 4 was used"):
        write_report([*entries, {**entries[-1], "stage": "3-confirm"}])
