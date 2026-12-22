"""Made-up payments for tests and demos. Results on this data say nothing about real fraud."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

FEATURES = 8


@dataclass(frozen=True)
class Table:
    features: NDArray[np.float64]
    labels: NDArray[np.int64]
    times: NDArray[np.int64]


def make_payments(rows: int, seed: int, fraud_rate: float = 0.035) -> Table:
    """Payments over 180 days, with missing values and fraud that slowly changes shape."""
    rng = np.random.default_rng(seed)
    times = np.sort(rng.integers(0, 180, rows))
    x = rng.normal(size=(rows, FEATURES))
    change = times / 180
    signal = (
        1.2 * x[:, 0]
        + 0.9 * (1 - change) * x[:, 1]
        + 0.9 * change * x[:, 2]
        + 1.1 * (x[:, 3] * x[:, 4] > 1)
        + rng.logistic(scale=0.6, size=rows)
    )
    labels = (signal > np.quantile(signal, 1 - fraud_rate)).astype(np.int64)
    x[rng.random(x.shape) < 0.03] = np.nan
    return Table(x, labels, times)
