"""The split of cost between models and consensus, on small made-up cases."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pyarrow as pa
import pytest

from dissentgate import bottleneck, last_round, rolling, stage3
from dissentgate.baf import DataError
from dissentgate.consensus import Method, Month, decide
from dissentgate.datasets import CARDS
from dissentgate.models import MODEL_NAMES
from dissentgate.policy import Action
from dissentgate.recorder import Registry
from test_cards import parts as card_parts
from test_cards import prepared
from test_stage2 import SMALL

__all__ = ["card_parts", "prepared"]
A, B, R = int(Action.APPROVE), int(Action.BLOCK), int(Action.REVIEW)


def test_the_split_adds_up_and_blames_the_right_side() -> None:
    # Floor 100. Weights from the same period help nothing: all of it lies with the models.
    assert bottleneck.FLOOR == 100
    assert bottleneck.split(1100, 1100) == {"consensus": 0, "models": 1}
    assert bottleneck.split(1100, 100) == {"consensus": 1, "models": 0}
    assert bottleneck.split(1100, 850) == {"consensus": 0.25, "models": 0.75}


def test_each_fraud_gets_one_fate() -> None:
    labels = np.array([1, 1, 1, 1, 0])
    together = np.array([B, A, A, R, B])
    trees, other = np.array([A, A, B, B, A]), np.array([A, A, A, A, A])
    alone = dict(zip(MODEL_NAMES, (trees, other, other), strict=True))
    found = bottleneck.fates(labels, together, alone)
    assert found == {
        "stopped": 0.5,
        "approved, but some model stopped it": 0.25,
        "approved by every model": 0.25,
        "stopped, although the trees approved it": 0.25,
        "approved, although the trees stopped it": 0.25,
    }


def test_loss_prevented_compares_with_approving_everything() -> None:
    labels, actions = np.array([1, 1, 0, 0]), np.array([B, A, B, A])
    everyone = np.ones(4, dtype=bool)
    # Approving all costs 200. These decisions cost 100 for the miss and 10 for the wrong block.
    assert bottleneck.loss_prevented(labels, actions, everyone) == pytest.approx(0.45)
    assert bottleneck.loss_prevented(labels, actions, labels == 0) is None


def test_weights_from_the_same_period_repair_a_reversed_model() -> None:
    rng = np.random.default_rng(0)

    def month(sign: int) -> Month:
        y = (rng.random(4000) < 0.1).astype(np.int64)
        good = 1 / (1 + np.exp(-(sign * (4 * y - 2) + rng.normal(size=4000))))
        noise = rng.random((4000, 2))
        return Month(np.column_stack([good, noise]), y, rng.random((4000, 1)))

    # Weights learned before the change mislead. This cost must count against the consensus.
    past, now = [month(-1)], month(1)
    rule = Method("stacking")
    real = bottleneck._cost(now.labels, decide(rule, past, now, 0.05))
    reach = bottleneck._cost(now.labels, bottleneck.same_period(rule, now, 0))
    assert reach < real / 3
    # With meaningless scores the answers of other cases must not leak in: nothing is saved.
    blind = replace(now, scores=rng.random((4000, 3)))
    lost = bottleneck._cost(now.labels, bottleneck.same_period(rule, blind, 0))
    assert lost > 0.85 * 900 * now.labels.mean() / 0.1


def test_every_step_runs_and_repaired_scores_keep_the_trees(
    card_parts: dict[str, pa.Table], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    parts = {
        n: t.append_column("ProductCD", pa.array(["W", None, "C"] * len(t))[: len(t)])
        for n, t in card_parts.items()
    }
    monkeypatch.setattr(stage3, "SEEDS", range(1))
    registry = Registry(tmp_path / "registry.jsonl", tmp_path)
    tuned = replace(SMALL, trees=8)
    rolling.make_scores(registry, parts, tuned, tmp_path, CARDS, (1, 2, 3))
    last_round.make_unseen(registry, parts, tuned, tmp_path)
    full = stage3.candidates
    monkeypatch.setattr(
        stage3, "candidates", lambda f, s=None: full(f, s)[: 1 if f != "single" else 2]
    )
    last_round.search(registry, parts, tmp_path)
    with pytest.raises(DataError, match="missing"):
        bottleneck.cost_split(registry, parts, tmp_path, repaired=True)
    bottleneck.repair(registry, parts, tuned, tmp_path)
    before = last_round.load_unseen(registry.log.verify(), parts, tmp_path)
    after = bottleneck.load_repaired(registry.log.verify(), parts, tmp_path)
    for key, (past, now) in before.items():
        new_past, new = after[key]
        assert np.array_equal(now.scores[:, 0], new.scores[:, 0])
        assert all(
            np.array_equal(a.scores[:, 0], b.scores[:, 0]) and np.array_equal(a.labels, b.labels)
            for a, b in zip(past, new_past, strict=True)
        )
    for repaired in (False, True):
        bottleneck.cost_split(registry, parts, tmp_path, repaired=repaired)
        last = registry.log.verify()[-1]
        shares = last["metrics"]["share_of_avoidable_cost"]
        assert sum(shares.values()) == pytest.approx(1)
        assert last["config"]["repaired"] is repaired
    recorded = last_round.best_costs(registry.log.verify())["ours"]["metrics"]["cost_per_1000"]
    split = next(e for e in registry.log.verify() if e["stage"] == bottleneck.SPLIT_STAGE)
    assert split["metrics"]["cost_per_1000"]["ours"] == recorded
    assert (
        split["metrics"]["cost_per_1000"][bottleneck.STRONGEST]
        == (last_round.best_costs(registry.log.verify())["trees"]["metrics"]["cost_per_1000"])
    )
    bottleneck.cost_split(registry, parts, tmp_path)
    assert registry.log.verify()[-1]["corrects"] == split["run_id"]
