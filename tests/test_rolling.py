"""Rolling base scores must be forecasts: later months may not change earlier ones."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pyarrow as pa
import pytest

from dissentgate import baf, rolling
from dissentgate.recorder import Registry
from test_stage2 import SMALL, make_parts

CONFIG = replace(SMALL, trees=10)


def test_later_months_never_change_earlier_scores(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(rolling, "MONTHS", (1, 2, 3))
    parts = make_parts(2500)
    registry = Registry(tmp_path / "registry.jsonl", tmp_path)
    rolling.make_scores(registry, parts, CONFIG, tmp_path / "a")

    # Change month 3 completely: its features and its answers.
    late = parts["tune"]
    flipped = pa.array(1 - baf.labels(late))
    late = late.set_column(late.column_names.index(baf.LABEL), baf.LABEL, flipped)
    risk = pa.array(np.full(late.num_rows, 1e6))
    late = late.set_column(late.column_names.index("credit_risk_score"), "credit_risk_score", risk)
    rolling.make_scores(registry, {**parts, "tune": late}, CONFIG, tmp_path / "b")

    entries = registry.log.verify()
    for month in (1, 2):
        name = f"seed{CONFIG.seed}-month{month}.npz"
        with np.load(tmp_path / "a" / name) as a, np.load(tmp_path / "b" / name) as b:
            assert set(a.files) == set(b.files)
            for key in a.files:
                np.testing.assert_array_equal(a[key], b[key])
    assert entries[2]["metrics"]["pr_auc"] != entries[5]["metrics"]["pr_auc"]

    good = entries[1]["metrics"]["file_sha256"]
    assert "daunt" in rolling.load_scores(tmp_path / "a", CONFIG.seed, 2, good)
    with pytest.raises(baf.DataError, match="differs from the record"):
        rolling.load_scores(tmp_path / "a", CONFIG.seed, 2, "0" * 64)
