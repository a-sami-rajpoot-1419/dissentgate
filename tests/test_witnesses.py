"""Witnesses may look only backwards and at their own evidence, and the zones must be exact."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pyarrow as pa
import pytest

from dissentgate import (
    attention,
    card_memory,
    cards,
    first_frauds,
    rolling,
    stage3,
    witness_gate,
    witnesses,
)
from dissentgate.consensus import Method, Month, decide
from dissentgate.datasets import CARDS
from dissentgate.policy import Action
from dissentgate.recorder import Registry
from test_cards import parts as card_parts
from test_cards import prepared
from test_stage2 import SMALL

__all__ = ["card_parts", "prepared"]


def payments(rows: int = 600, seed: int = 0) -> pa.Table:
    rng = np.random.default_rng(seed)
    seconds = np.sort(rng.integers(cards.DAY, 79 * cards.DAY, rows))
    return pa.table(
        {
            cards.SECONDS: seconds,
            cards.TIME: (seconds - cards.DAY) // (26 * cards.DAY),
            "TransactionAmt": rng.choice([10.0, 20.0, 50.0], rows),
            "ProductCD": rng.choice(["W", "C"], rows),
            "P_emaildomain": pa.array(rng.choice(["a", "b", None], rows).tolist(), pa.string()),
            "DeviceInfo": pa.array(rng.choice(["x", None], rows).tolist(), pa.string()),
            "id_31": pa.nulls(rows, pa.string()),
            "id_33": pa.nulls(rows, pa.string()),
            "addr1": rng.integers(3, size=rows),
            "addr2": np.ones(rows, dtype=np.int64),
            "card1": rng.integers(4, size=rows),
        }
    )


def test_sums_of_the_past_match_a_slow_count() -> None:
    rng = np.random.default_rng(1)
    key, seconds = rng.integers(5, size=300), np.sort(rng.integers(40 * cards.DAY, size=300))
    values = rng.random(300)
    found = witnesses.before(key, seconds, values, 7)
    for i in range(300):
        old = (key[:i] == key[i]) & (seconds[i] - seconds[:i] <= 7 * cards.DAY)
        assert found[i] == pytest.approx(values[:i][old].sum(), abs=1e-6)  # rounded on purpose


def test_the_crowd_leaves_out_the_card_itself() -> None:
    table = payments()
    y, suspicion = np.random.default_rng(2).integers(2, size=(2, 600))
    period = table[cards.TIME].to_numpy()
    alone = witnesses.crowd(table, np.zeros(600, dtype=np.int64), period, suspicion * 1.0, y)
    assert np.nanmax(alone[:, 0::3]) == 0  # every payment is on one card, so there is no crowd
    assert np.isnan(alone[:, 1::3]).all()
    no_device = ~table["DeviceInfo"].is_valid().to_numpy()
    assert np.isnan(alone[no_device, 0]).all()


def test_later_payments_and_unknown_answers_change_nothing() -> None:
    table, rng = payments(), np.random.default_rng(3)
    card, y, suspicion = rng.integers(40, size=600), rng.integers(2, size=600), rng.random(600)
    period = table[cards.TIME].to_numpy()
    around = witnesses.crowd(table, card, period, suspicion, y)
    strange = witnesses.unusual(table, card)
    for i in (100, 333, 599):
        other = suspicion.copy()
        other[i:] = 1 - other[i:]
        hidden = np.where(period >= period[i], 1 - y, y)  # answers not yet known at row i
        changed = witnesses.crowd(table, card, period, other, hidden)
        np.testing.assert_allclose(around[: i + 1], changed[: i + 1])
        short = witnesses.unusual(table.slice(0, i + 1), card[: i + 1])
        np.testing.assert_allclose(strange[: i + 1], short, atol=1e-9)


def test_unusual_is_measured_against_the_cards_own_past() -> None:
    table = payments(4).set_column(2, "TransactionAmt", pa.array([10.0, 10.0, 10.0, 500.0]))
    table = table.set_column(0, cards.SECONDS, pa.array([0, 3600, 7200, 7200 + 36000]))
    found = witnesses.unusual(table, np.zeros(4, dtype=np.int64))
    assert np.isnan(found[0]).all()
    assert found[2, 0] == pytest.approx(0) and found[2, 2] == 1 and found[2, 7] == pytest.approx(0)
    assert found[3, 0] > 3 and found[3, 2] == 0 and found[3, 7] > 2


def test_evidence_is_shared_out_without_overlap() -> None:
    names = ["TransactionAmt", "C1", "D3 missing", "V7", "card1", "card1 seen before", "hour"]
    sees = witnesses.evidence([*names, "DeviceInfo=Windows", "card3"])
    assert sees["payment"].tolist() == [True, *[False] * 5, True, True, True]
    assert sees["card"].tolist() == [False, True, True, *[False] * 6]
    assert sees["crowd"].tolist() == [False] * 3 + [True] + [False] * 5


def test_reputation_rewards_hits_and_forgets_slowly() -> None:
    y = np.array([1, 1, 0, 0])
    good, liar = np.array([0.9, 0.9, 0.0, 0.0]), np.array([0.0, 0.0, 0.99, 0.99])
    share = witnesses.reputation(np.column_stack([good, liar, good]), y, np.zeros(4))
    np.testing.assert_allclose(share, [0.5, 0, 0.5])
    # Right long ago and wrong now is worth less than the other way round.
    p = np.array([[0.9, 0.0], [0.0, 0.9], [0.9, 0.9]])
    share = witnesses.reputation(p, np.array([1, 1, 1]), np.array([260.0, 0.0, 0.0]))
    assert share[1] > 0.9
    nobody = witnesses.reputation(np.zeros((2, 3)), np.array([1, 1]), np.zeros(2))
    np.testing.assert_allclose(nobody, 1 / 3)


def test_the_action_rule_is_the_recorded_one() -> None:
    p, y = np.random.default_rng(4).beta(0.2, 2, 500), np.zeros(500, dtype=np.int64)
    now = Month(p[:, None], y, p[:, None], p)
    expected = decide(Method("daunt"), [], now, stage3.CAPACITY)
    np.testing.assert_array_equal(witnesses.act(p), expected)


def test_every_approach_finds_an_easy_signal() -> None:
    rng = np.random.default_rng(5)
    y = (rng.random(4000) < 0.1).astype(np.int64)
    logit = 3.0 * y[:, None] - 3 + rng.normal(size=(4000, 5))
    p, past = 1 / (1 + np.exp(-logit)), rng.random(4000) < 0.6
    period = np.repeat([0, 1], 1500)
    actions, share = witnesses.approaches(
        p[:3000], y[:3000], period, np.linspace(52, 0, 3000), past[:3000], p[3000:], past[3000:]
    )
    assert set(actions) == {*witnesses.APPROACHES, *witnesses.COMBINED}
    assert all(sum(s) == pytest.approx(1) for s in share.values())
    fraud = y[3000:] == 1
    missed = {k: (a[fraud] == Action.APPROVE).mean() for k, a in actions.items()}
    assert max(missed.values()) < 0.35
    assert missed[witnesses.TRUST] < missed["payment witness alone"]


@pytest.mark.parametrize(
    ("savings", "ranges", "word"),
    [
        ((0.03, 0.05), ((0.001, 0.1), (0.01, 0.1)), "clear yes"),
        ((0.03, 0.05), ((-0.001, 0.1), (0.01, 0.1)), "leans yes"),
        ((0.029, -0.009), ((0, 1), (0, 1)), "leans yes"),
        ((0.05, -0.02), ((0, 1), (0, 1)), "mixed"),
        ((0.009, -0.009), ((0, 1), (0, 1)), "no real difference"),
        ((-0.02, 0.0), ((-1, 1), (-1, 1)), "leans no"),
        ((-0.04, -0.03), ((-0.1, -0.01), (-0.1, -0.01)), "clear no"),
    ],
)
def test_zones(savings: list[float], ranges: list[list[float]], word: str) -> None:
    assert witnesses.zone(savings, ranges) == word


def test_only_fraud_from_earlier_periods_is_known() -> None:
    card, period = np.array([1, 1, 2, 1, 2, 1]), np.array([0, 0, 0, 1, 1, 2])
    y = np.array([1, 0, 0, 0, 1, 0])
    expected = [False, False, False, True, False, True]
    assert witness_gate.known_fraud(card, period, y).tolist() == expected


def test_the_card_witness_is_silent_elsewhere_and_helps_inside() -> None:
    rng = np.random.default_rng(7)
    gate, y = rng.random(6000) < 0.3, (rng.random(6000) < 0.3).astype(np.int64)
    p = np.full((6000, len(witnesses.MODELS)), 0.3)
    p[:, witnesses.MODELS.index("card")] = np.where(y == 1, 0.8, 0.1)
    period = np.repeat([0, 1], 2000)
    found = witness_gate.chances(p[:4000], y[:4000], period, gate[:4000], p[4000:], gate[4000:])
    inside, later = gate[4000:], y[4000:]
    base, main = found[witnesses.BEST], found[witness_gate.MAIN]
    np.testing.assert_array_equal(main[~inside], base[~inside])
    assert main[inside & (later == 1)].min() > 0.9 > 0.1 > main[inside & (later == 0)].max()
    assert np.ptp(found[witness_gate.CONTROL][inside]) == 0  # no second model, nothing to add


def test_the_last_rule() -> None:
    above, across = [[0.001, 0.02]] * 2, [[0.001, 0.02], [-0.001, 0.02]]
    assert witness_gate.goes_on("clear yes", above, [0.01, 0.01])
    assert witness_gate.goes_on("leans yes", above, [0.01, 0.01])
    assert not witness_gate.goes_on("leans yes", across, [0.01, 0.01])
    assert not witness_gate.goes_on("clear yes", above, [0.01, 0.0])
    assert not witness_gate.goes_on("mixed", above, [0.01, 0.01])


def test_every_step_runs(
    card_parts: dict[str, pa.Table], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def widen(table: pa.Table) -> pa.Table:
        rng, n = np.random.default_rng(6), len(table)
        for name, values in {
            "ProductCD": ["W", "C"],
            "P_emaildomain": ["a", None],
            "DeviceInfo": ["x", None],
            "id_31": ["y", None],
            "id_33": ["z", None],
            "D1": [0.0, 3.0],
            "C1": [1.0, 2.0],
        }.items():
            column = pa.array([values[i] for i in rng.integers(2, size=n)])
            if name in table.column_names:
                table = table.drop_columns([name])
            table = table.append_column(name, column)
        return table

    parts = {n: widen(t) for n, t in card_parts.items()}
    monkeypatch.setattr(stage3, "SEEDS", range(1))
    monkeypatch.setattr(witnesses, "SEEDS", range(1))
    registry, tuned = Registry(tmp_path / "registry.jsonl", tmp_path), replace(SMALL, trees=8)
    rolling.make_scores(registry, parts, tuned, tmp_path, CARDS, (1,))
    card_memory.cause(registry, parts, tuned, tmp_path)
    card_memory.memory_scores(registry, parts, tuned, tmp_path)
    witnesses.make_scores(registry, parts, tuned, tmp_path)
    witnesses.compare(registry, parts, tmp_path)
    last = registry.log.verify()[-1]
    assert last["stage"] == witnesses.COMPARE_STAGE and last["status"] == "completed"
    assert set(last["metrics"]["zones"]) == set(last["metrics"]["savings"])
    assert len(last["metrics"]["savings"]) == 6
    witness_gate.compare(registry, parts, tmp_path)
    before, after = (e["metrics"]["rows"] for e in registry.log.verify()[-2:])
    costs = [
        [r["cost_per_1000"] for r in rows if r["approach"] == witnesses.BEST]
        for rows in (before, after)
    ]
    assert costs[0] == costs[1]
    first_frauds.make_scores(registry, parts, tuned, tmp_path)
    first_frauds.study(registry, parts, tmp_path)
    last = registry.log.verify()[-1]
    assert last["stage"] == first_frauds.STUDY_STAGE and last["status"] == "completed"
    assert set(last["metrics"]["gain"]) == set(first_frauds.ARMS)
    attention.make_scores(registry, parts, tuned, tmp_path)
    attention.compare(registry, parts, tmp_path)
    last = registry.log.verify()[-1]
    assert last["stage"] == attention.COMPARE_STAGE and last["status"] == "completed"
    kept = [
        r["cost_per_1000"]
        for r in last["metrics"]["rows"]
        if (r["version"], r["capacity"], r["right"]) == (witnesses.BEST, 0.05, 1.0)
    ]
    assert len(kept) == len(costs[0])
