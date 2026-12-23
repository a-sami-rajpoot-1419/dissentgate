from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from dissentgate import members, rolling
from dissentgate.recorder import Registry
from test_consensus import make_month
from test_stage2 import SMALL, make_parts


def test_candidates_forecast_and_are_recorded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(members, "SEEDS", range(1))
    parts = make_parts(2500)
    tables = rolling.by_month(parts)
    # Random scores stand in for the three models; answers come from the same table.
    rng = np.random.default_rng(0)
    data = {
        0: [
            replace(
                make_month(m, tables[m].num_rows),
                scores=rng.random((tables[m].num_rows, 3)),
                labels=tables[m]["fraud_bool"].to_numpy(),
            )
            for m in (1, 2, 3)
        ]
    }
    registry = Registry(tmp_path / "registry.jsonl", tmp_path)
    members.try_members(registry, parts, data, replace(SMALL, trees=10))
    entries = registry.log.verify()
    assert [e["model"] for e in entries] == [*members.CANDIDATES, "all three"]
    # The made-up answers are learnable, so a real model beats random scores.
    for month in ("2", "3"):
        means = entries[0]["metrics"]["means"][month]
        assert means["stacking_with"] < means["stacking_before"]
    assert entries[0]["decision"] == "investigate"


def test_latest_month_model_learns_only_from_the_latest_month() -> None:
    rng = np.random.default_rng(1)
    x, later = rng.normal(size=(2000, 2)), rng.normal(size=(300, 2))
    newest = np.arange(2000) >= 1000
    y = np.where(newest, x[:, 0] > 1, x[:, 1] > 1).astype(np.int64)
    config = replace(SMALL, trees=20, min_leaf=20)
    before = members.forecast("latest month only", x, y, newest, later, config)
    y[:1000] = 0
    np.testing.assert_array_equal(
        before, members.forecast("latest month only", x, y, newest, later, config)
    )
