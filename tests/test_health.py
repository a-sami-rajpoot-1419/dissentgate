"""The health check: its rules, its moving averages, and what it may not touch."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pyarrow as pa
import pytest

from dissentgate import health, rolling, stage3
from dissentgate.datasets import BAF, CARDS
from dissentgate.models import MODEL_NAMES, Preparation
from dissentgate.recorder import Registry
from test_cards import parts as card_parts
from test_cards import prepared
from test_stage2 import SMALL, make_parts

__all__ = ["card_parts", "prepared"]


def test_moving_averages_match_values_worked_out_by_hand() -> None:
    values = [0.0, 1.0, 1.0, 1.0]
    assert health.moving_average(values, 2) == [0.0, 0.5, 1.0, 1.0]
    # Weight of the newest value is 2 / (3 + 1) = 0.5.
    assert health.exponential_average(values, 3) == [0.0, 0.5, 0.75, 0.875]


def test_the_rules_need_a_clear_and_steady_gain() -> None:
    assert health.rows_help([1.04, 1.05], [1.0, 1.0])
    assert not health.rows_help([1.02, 1.02], [1.0, 1.0])  # too small
    assert not health.rows_help([1.20, 0.99], [1.0, 1.0])  # not in every seed
    assert health.overfitting_harms([0.5], [0.5])
    assert not health.overfitting_harms([0.6], [0.5])


def test_familiar_cards_come_from_earlier_periods_only() -> None:
    ids = np.array([1, 2, 1, 2, 3, 3])
    fraud = np.array([1, 0, 0, 1, 1, 0])
    period = np.array([0, 0, 1, 1, 1, 2])
    groups = health.familiarity(ids, fraud, period, 1)
    # Card 2 turns bad only in period 1 itself, which must not count as known.
    assert groups["card had fraud before"].tolist() == [True, False, False]
    assert groups["card seen, no fraud before"].tolist() == [False, True, False]
    assert groups["card never seen"].tolist() == [False, False, True]


def test_the_limit_caps_rare_values_and_nothing_else() -> None:
    x = np.zeros((10_000, 2))
    x[0, 0] = 1  # a yes/no column that is almost always "no"
    x[:, 1] = np.linspace(-1, 1, len(x))
    free, capped = Preparation.fit(x), Preparation.fit(x, 10)
    assert free.apply(x)[0, 0] > 90
    assert capped.apply(x)[0, 0] == 10
    assert np.array_equal(free.apply(x)[1:], capped.apply(x)[1:])


def test_a_constant_column_is_not_blown_up_by_rounding() -> None:
    x = np.full((3000, 1), np.log1p(3000.0) / 3)
    x[:, 0] = x.mean() + 0.1
    later = Preparation.fit(x).apply(np.zeros((1, 1)))
    assert abs(later[0, 0]) < 10


def test_missed_counts_fraud_outside_the_riskiest_rows() -> None:
    y, scores = np.zeros(100, dtype=np.int64), np.arange(100.0)
    y[[99, 98, 10, 11]] = 1  # the top five rows are 95 to 99
    assert health.missed(y, scores) == 0.5
    assert health.missed(y, scores, np.arange(100) < 50) == 1.0


@pytest.mark.parametrize("source", [BAF, CARDS], ids=lambda s: s.name)
def test_every_step_runs_without_period_4(
    source: object,
    card_parts: dict[str, pa.Table],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = CARDS if source is CARDS else BAF
    parts = card_parts if source is CARDS else make_parts(3000)
    if source is CARDS:
        parts = {
            n: t.append_column("ProductCD", pa.array(["W", None, "C"] * len(t))[: len(t)])
            for n, t in parts.items()
        }
    # Period 4 gets answers that cannot be used, so any use of it stops the run.
    broken = parts["calibrate"]
    place = broken.column_names.index(data.label)
    parts = {
        **parts,
        "calibrate": broken.set_column(place, data.label, pa.nulls(len(broken), pa.int64())),
    }
    one = {n: replace(v, seeds=range(1)) for n, v in health.VARIANTS.items()}
    monkeypatch.setattr(health, "VARIANTS", one)
    monkeypatch.setattr(stage3, "SEEDS", range(1))
    registry = Registry(tmp_path / "registry.jsonl", tmp_path)
    tuned = replace(SMALL, trees=8)
    rolling.make_scores(registry, parts, tuned, tmp_path, data, (1, 2, 3))
    health.fits(registry, parts, tuned, tmp_path, data)
    health.rounds(registry, parts, tuned, data)
    health.input_limit(registry, parts, tuned, tmp_path, data)
    runs = registry.log.verify()
    fitted = {e["config"]["variant"]: e for e in runs if e["stage"] == health.FIT_STAGE}
    assert fitted.keys() == health.VARIANTS.keys()
    assert fitted["half of the rows"]["metrics"]["rows"] * 2 == pytest.approx(
        fitted["all rows"]["metrics"]["rows"], abs=1
    )
    # The staged trees at the chosen size are the same model as the normal fit.
    steps = next(e for e in runs if e["stage"] == health.ROUNDS_STAGE)["metrics"]["steps"]
    assert steps["1.0"]["judged_on"]["pr_auc"] == pytest.approx(
        fitted["all rows"]["metrics"]["judged_on"][MODEL_NAMES[0]]["pr_auc"]
    )
    if source is CARDS:
        monkeypatch.setattr(
            health.last_round,
            "load_unseen",
            lambda entries, parts, folder: {
                (0, 3): (stage3.load_months(entries, parts, folder, 3, CARDS)[0], None)
            },
        )
        health.saved_scores(registry, parts, tmp_path, tuned)
        found = registry.log.verify()[-1]["metrics"]
        assert {d["period"] for d in found["daily"]} == {1, 2, 3}
        seen = [g for g in found["groups"] if g["group"].startswith("card")]
        assert sum(g["payments"] for g in seen) == len(rolling.by_month(parts, CARDS)[3])
