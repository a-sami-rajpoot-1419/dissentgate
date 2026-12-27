"""The published card results page must say exactly what the record says."""

import copy
from pathlib import Path

import pytest

from dissentgate.cards_results import write_report
from dissentgate.recorder import AppendOnlyLog

ROOT = Path(__file__).parent.parent


@pytest.fixture(scope="module")
def entries() -> list[dict[str, object]]:
    return AppendOnlyLog(ROOT / "experiments/registry.jsonl").verify()


def test_the_page_matches_the_record(entries: list[dict[str, object]]) -> None:
    page = (ROOT / "docs/results/stage-3-cards.md").read_text()
    assert page == write_report(entries)
    assert "{" not in page


def test_the_verdict_follows_the_numbers(entries: list[dict[str, object]]) -> None:
    assert "**No real gain.**" in write_report(entries)
    changed = copy.deepcopy(entries)
    [check] = [e for e in changed if e["stage"] == "3-scaling"]
    check["metrics"]["still_cheaper"] = ["stacking"]  # type: ignore[index]
    assert "**The rule was met**" in write_report(changed)
    for e in changed:
        if e["dataset"] == "ieee-cis" and e["stage"] == "3-search":
            if e["config"]["family"] in ("stacking", "ours"):  # type: ignore[index]
                e["metrics"]["cost_per_1000"]["3"] = [9999.0] * 5  # type: ignore[index]
    assert "**The rule was not met.**" in write_report(changed)


def test_uncommitted_runs_and_a_used_period_4_are_refused(
    entries: list[dict[str, object]],
) -> None:
    changed = copy.deepcopy(entries)
    [check] = [e for e in changed if e["stage"] == "3-scaling"]
    check["uncommitted_changes"] = True
    with pytest.raises(RuntimeError, match="not committed"):
        write_report(changed)
    on_cards = [e for e in entries if e["dataset"] == "ieee-cis"][-1]
    used = [*entries, {**on_cards, "stage": "3-confirm"}]
    with pytest.raises(RuntimeError, match="period 4 was used"):
        write_report(used)
