"""The published page on card memory must say exactly what the record says."""

import copy
from pathlib import Path
from typing import Any

import pytest

from dissentgate import card_memory
from dissentgate.card_memory_results import write_report
from dissentgate.recorder import AppendOnlyLog

ROOT = Path(__file__).parent.parent


@pytest.fixture(scope="module")
def entries() -> list[dict[str, Any]]:
    return AppendOnlyLog(ROOT / "experiments/registry.jsonl").verify()


def test_the_page_matches_the_record(entries: list[dict[str, Any]]) -> None:
    page = (ROOT / "docs/results/card-memory.md").read_text()
    assert page == write_report(entries)
    assert "{" not in page and "nan" not in page


@pytest.mark.parametrize(("factor", "word"), [(0.96, "passed"), (0.98, "failed")])
def test_the_verdict_follows_the_costs(
    entries: list[dict[str, Any]], factor: float, word: str
) -> None:
    changed = copy.deepcopy(entries)
    cost = next(e for e in changed if e["stage"] == card_memory.COST_STAGE)["metrics"][
        "cost_per_1000"
    ]
    cost[card_memory.MAIN] = {p: [factor * c for c in v] for p, v in cost["all facts"].items()}
    assert f"card memory:** {word}." in write_report(changed)


def test_one_seed_below_half_breaks_the_cause_rule(entries: list[dict[str, Any]]) -> None:
    changed = copy.deepcopy(entries)
    runs = [e for e in changed if e["stage"] == card_memory.CAUSE_STAGE]
    for e in runs:
        e["metrics"]["share_explained_by_cards"]["pr_auc"] = 0.6
    assert "the cause:** confirmed" in write_report(changed)
    runs[-1]["metrics"]["share_explained_by_cards"]["pr_auc"] = 0.5
    assert "the cause:** not confirmed" in write_report(changed)


def test_an_unclean_run_cannot_be_published(entries: list[dict[str, Any]]) -> None:
    changed = copy.deepcopy(entries)
    next(e for e in changed if e["stage"] == card_memory.COST_STAGE)["uncommitted_changes"] = True
    with pytest.raises(RuntimeError, match="cannot be published"):
        write_report(changed)
