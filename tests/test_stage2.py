"""Stage 2 steps, on a small made-up table with the BAF columns."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pyarrow as pa
import pytest

from dissentgate import baf, stage2
from dissentgate.metrics import actions_with_review
from dissentgate.models import MODEL_NAMES
from dissentgate.policy import Action, Costs
from dissentgate.recorder import Registry

SMALL = replace(stage2.BASE, trees=25, epochs=2, threads=2)


def make_parts(rows: int) -> dict[str, pa.Table]:
    rng = np.random.default_rng(0)
    columns = {name: rng.normal(size=rows).round(3) for name in baf.NUMBERS}
    columns["customer_age"] = rng.integers(1, 9, rows) * 10.0
    columns.update({name: rng.choice(["A", "B"], rows) for name in baf.CATEGORIES})
    signal = columns["credit_risk_score"] + rng.normal(size=rows)
    columns[baf.LABEL] = (signal > 2).astype(np.int64)
    columns[baf.TIME] = np.arange(rows) % 5
    table = pa.table(columns)
    return {
        name: table.filter(pa.array(np.isin(columns[baf.TIME], baf.SPLIT[name])))
        for name in baf.DEVELOPMENT
    }


@pytest.fixture(scope="module")
def parts() -> dict[str, pa.Table]:
    return make_parts(5000)


def test_sensitive_columns_are_left_out_unless_asked_for(parts: dict[str, pa.Table]) -> None:
    def sources(encoder: baf.Encoder) -> set[str]:
        return {name.split("=")[0].removesuffix(" missing") for name in encoder.names}

    assert not sources(baf.Encoder.fit(parts["train"])) & set(baf.SENSITIVE)
    assert set(baf.SENSITIVE) <= sources(baf.Encoder.fit(parts["train"], ()))
    allowed = [n for n, v in stage2.VARIANTS.items() if not set(baf.SENSITIVE) <= set(v.leave_out)]
    assert allowed == ["with_sensitive"]


def test_missing_values_get_their_own_column(parts: dict[str, pa.Table]) -> None:
    encoder = baf.Encoder.fit(parts["train"])
    x = encoder.transform(parts["tune"])
    value = x[:, encoder.names.index("bank_months_count")]
    flag = x[:, encoder.names.index("bank_months_count missing")]
    assert flag.sum() > 0
    np.testing.assert_array_equal(np.isnan(value), flag == 1)


def test_every_model_gets_the_same_number_of_different_tries() -> None:
    for model in MODEL_NAMES:
        tries = stage2.candidates(model)
        assert len({tuple(t.items()) for t in tries}) == stage2.TRIES
        assert tries == stage2.candidates(model)


def test_tuning_ignores_month_4_and_training_uses_the_best_try(
    parts: dict[str, pa.Table], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(stage2, "TRIES", 2)
    monkeypatch.setattr(stage2, "RESAMPLES", 5)
    two_seeds = replace(stage2.VARIANTS["main"], seeds=(0, 1))
    monkeypatch.setitem(stage2.VARIANTS, "main", two_seeds)
    registry = Registry(tmp_path / "registry.jsonl", tmp_path)
    with pytest.raises(RuntimeError, match="tuning runs"):
        stage2.tuned_config([])
    # Without month 4 in the input, tuning can only work if it never needs it.
    stage2.tune(registry, {name: parts[name] for name in ("train", "tune")}, SMALL)
    entries = registry.log.verify()
    assert len(entries) == 2 * len(MODEL_NAMES)
    config = stage2.tuned_config(entries, SMALL)
    logistic = [e for e in entries if e["model"] == "logistic"]
    best = max(logistic, key=lambda e: e["metrics"]["tune"]["pr_auc"])
    assert config.logistic_alpha == best["metrics"]["chosen"]["logistic_alpha"]

    stage2.train(registry, parts, "main")
    stage2.train(registry, parts, "repeat")
    runs = [e for e in registry.log.verify() if e["stage"] == stage2.TRAIN_STAGE]
    assert [e["seed"] for e in runs] == [0, 1, 0]
    assert runs[-1]["change_from"] == runs[0]["run_id"]
    assert runs[-1]["metrics"]["calibrate"] == runs[0]["metrics"]["calibrate"]
    assert "test" not in runs[0]["metrics"]
    assert "intervals" in runs[0]["metrics"]["month_4_detail"]


def test_people_get_the_cases_where_acting_alone_costs_most() -> None:
    # Expected cost alone: approve 100p, block 10(1-p). Highest near p = 1/11.
    scores = np.array([0.0, 0.09, 0.5, 0.99])
    assert actions_with_review(scores, 0.0, Costs()).tolist() == [
        Action.APPROVE,
        Action.APPROVE,
        Action.BLOCK,
        Action.BLOCK,
    ]
    assert actions_with_review(scores, 0.25, Costs()).tolist() == [
        Action.APPROVE,
        Action.REVIEW,
        Action.BLOCK,
        Action.BLOCK,
    ]


def test_overlap_and_groups_on_a_small_example(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(stage2, "FLAGGED", 0.5)
    y = np.array([1, 1, 0, 0])
    scores = np.array([[0.9, 0.9, 0.0], [0.8, 0.0, 0.1], [0.1, 0.8, 0.9], [0.0, 0.1, 0.8]])
    overlap = stage2.fraud_overlap(y, scores)
    assert overlap["boosted_trees+logistic"] == 0.5
    assert overlap["boosted_trees"] == 0.5
    assert sum(overlap.values()) == 1
    everyone = {"all": np.ones(4, dtype=bool)}
    group = stage2.by_group(y, scores[:, 0], everyone)["all"]
    assert group == {"rows": 4, "fraud": 2, "honest_blocked": 0.5, "fraud_blocked": 1.0}
