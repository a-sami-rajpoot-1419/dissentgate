"""What the experiment steps need to know about a dataset, so both datasets share one code path."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

import numpy as np
import pyarrow as pa
from numpy.typing import NDArray

from dissentgate import baf, cards

Floats = NDArray[np.float64]


class FittedEncoder(Protocol):
    @property
    def names(self) -> list[str]: ...

    def transform(self, table: pa.Table) -> Floats: ...


@dataclass(frozen=True)
class Dataset:
    name: str
    sha256: str
    split_id: str
    rolling_id: str
    label: str
    time: str
    unit: str  # what one step of time is called
    encode: Callable[[pa.Table], FittedEncoder]
    left_out: tuple[str, ...]
    # Trees need more leaves and more rounds on wider data. Every model still gets equal tries.
    leaves: tuple[int, ...]
    trees: int

    def labels(self, table: pa.Table) -> NDArray[np.int64]:
        return np.asarray(table[self.label].to_numpy(), dtype=np.int64)

    def runs(self, entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Only this dataset's runs. Results of two datasets must never mix."""
        return [e for e in entries if e["dataset"] == self.name]


BAF = Dataset(
    name="baf-base",
    sha256=baf.BASE.sha256,
    split_id=baf.SPLIT_ID,
    rolling_id="baf-rolling-months-1-to-4",
    label=baf.LABEL,
    time=baf.TIME,
    unit="month",
    encode=baf.Encoder.fit,
    left_out=baf.SENSITIVE,
    leaves=(7, 15, 31, 63),
    trees=500,
)
CARDS = Dataset(
    name="ieee-cis",
    sha256=cards.BASE.sha256,
    split_id=cards.SPLIT_ID,
    rolling_id="cards-rolling-26days-1-to-4",
    label=cards.LABEL,
    time=cards.TIME,
    unit="period",
    encode=cards.Encoder.fit,
    left_out=(),
    leaves=(15, 31, 63, 127),
    trees=600,
)
