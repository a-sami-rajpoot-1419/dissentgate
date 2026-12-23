"""Stage 3 rules, on small made-up tables with the BAF columns."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from dissentgate import baf, consensus, rolling, stage3
from dissentgate.consensus import Method, automatic_errors, decide, review_needed
from dissentgate.policy import Action
from dissentgate.recorder import RecordError, Registry
from test_consensus import make_month
from test_stage2 import SMALL, make_parts


def test_search_never_loads_month_4_and_confirmation_runs_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(stage3, "SEEDS", range(1))
    monkeypatch.setattr(stage3, "RESAMPLES", 20)
    monkeypatch.setattr(stage3, "SHARES", (0.1, 0.5))
    # Two tries per family keep this quick. The full lists are checked in the next test.
    full = stage3.candidates
    monkeypatch.setattr(stage3, "candidates", lambda *a: full(*a)[-2:])
    parts = make_parts(2500)
    registry = Registry(tmp_path / "registry.jsonl", tmp_path)
    for seed in stage3.SEEDS:
        config = replace(SMALL, trees=10, seed=seed)
        rolling.make_scores(registry, parts, config, tmp_path)

    month_4 = [rolling.score_path(tmp_path, seed, 4) for seed in stage3.SEEDS]
    hidden = [path.rename(path.with_suffix(".hidden")) for path in month_4]
    stage3.search(registry, parts, tmp_path)
    stage3.ceiling(registry, parts, tmp_path)
    assert registry.log.verify()[-1]["config"]["sees_the_answers"]
    for path in hidden:
        path.rename(path.with_suffix(".npz"))

    stage3.confirm(registry, parts, tmp_path)
    last = registry.log.verify()[-1]
    assert {"ours", *stage3.BASELINES} <= set(last["metrics"]["methods"])
    strongest = last["metrics"]["strongest_baseline"]
    cost = {b: last["metrics"]["methods"][b]["cost_at_5%"]["mean"] for b in stage3.BASELINES}
    assert cost[strongest] == min(cost.values())
    with pytest.raises(RecordError, match="already used"):
        stage3.confirm(registry, parts, tmp_path)


def test_methods_get_the_same_number_of_different_tries() -> None:
    best = Method("stacking", memory=0.5)
    counts = {f: len(set(stage3.candidates(f, best))) for f in stage3.FAMILIES}
    assert counts == {"single": 12, "average": 12, "stacking": 12, "daunt": 2, "ours": 12}
    assert all(m.memory == 0.5 for m in stage3.candidates("ours", best))


def test_damaged_scores_are_refused(tmp_path: Path) -> None:
    parts = make_parts(1000)
    entry = {
        "stage": rolling.STAGE,
        "dataset": "baf-base",
        "status": "completed",
        "metrics": {"file_sha256": "0" * 64},
    }
    entries = [
        {**entry, "seed": s, "config": {"month": m}} for s in stage3.SEEDS for m in rolling.MONTHS
    ]
    with pytest.raises(baf.DataError, match="missing"):
        stage3.load_months(entries, parts, tmp_path, last=2)


def test_saving_is_measured_case_by_case() -> None:
    baseline = np.random.default_rng(0).choice([0.0, 100.0], 5000, p=[0.9, 0.1])
    same = stage3.compare(baseline, baseline)
    assert same == {"saving_percent": 0.0, "range": [0.0, 0.0]}
    half = stage3.compare(baseline / 2, baseline)
    assert half["saving_percent"] == pytest.approx(50)
    assert half["range"] == pytest.approx([50, 50])


def test_random_checks_stay_within_the_budget_and_pick_other_cases() -> None:
    past, now = [make_month(0)], make_month(2)
    plain = decide(Method("stacking"), past, now, 0.05)
    checked = decide(Method("stacking", audit=0.2), past, now, 0.05)
    assert (checked == Action.REVIEW).sum() == (plain == Action.REVIEW).sum() == 300
    assert ((checked == Action.REVIEW) & (plain != Action.REVIEW)).sum() == pytest.approx(60, abs=5)


def test_upper_limit_matches_known_values() -> None:
    # With no errors in n cases, the 95% limit is 1 - 0.05 ** (1 / n), close to 3 / n.
    assert consensus.upper_limit(0, 1000) == pytest.approx(1 - 0.05 ** (1 / 1000))
    assert consensus.upper_limit(5, 5) == 1.0


def test_review_share_grows_as_the_error_target_gets_stricter() -> None:
    past, shares = [make_month(i) for i in range(3)], (0.05, 0.1, 0.2, 0.4)
    method = Method("stacking")
    strict = review_needed(method, past, 0.01, shares)
    loose = review_needed(method, past, 0.05, shares)
    assert strict is not None
    assert loose is not None
    assert strict > loose
    assert review_needed(method, past, 1e-6, shares) is None
    errors, automatic = automatic_errors(
        past[-1].labels, decide(method, past[:-1], past[-1], strict)
    )
    assert errors / automatic < 0.01
