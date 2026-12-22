"""Splits that respect time: learn from the past, judge on the future."""

from __future__ import annotations

from collections.abc import Mapping
from itertools import pairwise

import numpy as np
from numpy.typing import NDArray

PERIODS = ("train", "tune", "calibrate", "test")

Index = NDArray[np.int64]


def time_split(
    times: NDArray[np.int64],
    fractions: Mapping[str, float],
    gap: int,
) -> dict[str, Index]:
    """Split rows into four periods in time order.

    `gap` is in the units of `times`. Rows inside the gap after each boundary are dropped, because
    their true answers would not have arrived yet when the next period starts.
    """
    if tuple(fractions) != PERIODS or abs(sum(fractions.values()) - 1) > 1e-9:
        raise ValueError(f"fractions must cover {PERIODS} in order and add up to 1")
    if gap < 0 or min(fractions.values()) <= 0:
        raise ValueError("gap must not be negative and every period needs a share")
    ordered = np.sort(times)
    ends = np.cumsum(list(fractions.values()))[:-1]
    # Cutting on time values keeps rows that share a moment in the same period.
    cuts = [int(ordered[int(end * len(ordered))]) for end in ends]
    starts = [None, *[cut + gap for cut in cuts]]
    stops = [*cuts, None]
    parts: dict[str, Index] = {}
    for name, start, stop in zip(PERIODS, starts, stops, strict=True):
        inside = np.ones(len(times), dtype=bool)
        if start is not None:
            inside &= times >= start
        if stop is not None:
            inside &= times < stop
        parts[name] = np.flatnonzero(inside)
    check_order(times, parts, gap)
    return parts


def check_order(times: NDArray[np.int64], parts: Mapping[str, Index], gap: int) -> None:
    """Raise if a period is empty, or if any later period starts too early."""
    for name in PERIODS:
        if len(parts[name]) == 0:
            raise ValueError(f"the {name} period is empty; use a smaller gap or more data")
    for earlier, later in pairwise(PERIODS):
        if times[parts[later]].min() - times[parts[earlier]].max() <= gap:
            raise ValueError(f"{later} starts before the answers for {earlier} are known")
