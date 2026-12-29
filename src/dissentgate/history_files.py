"""CardHistory-Fraud: check the files and seal the test years.

The data is simulated (IBM's payments, Toloka's added fraud). Rows from the benchmark's test period
are dropped while reading, so no later step can see them.
"""

from __future__ import annotations

import json
from dataclasses import fields
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from dissentgate import history
from dissentgate.baf import DataError
from dissentgate.history import Ints, Marks, Payments, minutes
from dissentgate.recorder import file_hash

PLACES_SHA256 = "404f6346233c88e1502a16b4a9f96896486ce32af912a5ef370999054e7dddfd"
PARTS = (
    "eecefac7312485c04cbe0a967778b8565e66d66e03ce930aa2a820d93ab0bbc8",
    "403afe4a92ef663b1d57dbbf4a476838ab109b8d4684babd39817c101c28077a",
    "67944a75f458a723081004562bc7e4e0623bcc7d68514a3f65226f4a09787b0e",
    "2a89349b52ab7e3ba9c3228c5459682a653a58e8b00a37d0f83a38c938a18ae6",
    "a86d04e6d97dbf4d6f3609759a5bba2795757d28d33220dd1d5e8660f9831c1b",
    "20f3d7c9fda5ae823c2c08cb23e0411804f72fc50e2ba3637cce9dd3e40e7803",
    "1e848fe5736042c69bab1500ffd5ed6ea951dbdfc749f9793bd8dd374af430d8",
    "d0633d9767a8c99dfcd3a3a4adb00fd0e37e24e3eae91872de42c173ae3d24d0",
    "10bf4be5a4cd49c56dd7ec33dfd6c245cab21c2676923789c2a4d803763c88e5",
    "b2f8ea21a9163d57dd37e9125a85c4482502590222f75d3bba2666e13712be06",
    "cf875b81c9a19b9d15591bc94c6916f3bd5e0af243f461f41690bc9930aaf4b5",
    "d6b0959e8e3fe87aed0d0408cb7b8144f7cda18c8f1bed21eda2dbeba9d9f2a2",
    "66e5008354dc3ed6a7c95cbfc09f3beaf5c90b2ed773b03a685ba142eaf22b2e",
)


def encode(
    table: pa.Table, places: dict[str, list[float]], stop: np.datetime64 = history.SEAL
) -> Payments:
    """Text to numbers. The benchmark's helper columns are kept only for judging."""
    when = table["timestamp"].to_numpy().astype("datetime64[m]")
    if len(when) and when.max() >= stop:
        raise DataError("rows from the sealed test period reached the loader")

    def text(name: str) -> pa.ChunkedArray:
        return pc.fill_null(table[name].cast(pa.string()), "")

    state = text("merchant_state")
    city = pc.binary_join_element_wise(text("merchant_city"), state, "|")
    names, place = np.unique(city.to_numpy(zero_copy_only=False).astype(str), return_inverse=True)
    spots = np.array([places.get(n, [np.nan, np.nan])[:2] for n in names], dtype=np.float64)
    mode = pc.index_in(text("use_chip"), value_set=pa.array(history.MODES))
    if mode.null_count:
        raise DataError("unknown way of paying")
    errors = text("errors")
    bits = sum(
        pc.match_substring(errors, text).to_numpy().astype(np.int64) << i
        for i, text in enumerate(history.DECLINES)
    )

    def whole(name: str) -> Ints:
        return np.asarray(table[name].to_numpy(), dtype=np.int64)

    return Payments(
        card=whole("card"),
        person=whole("user"),
        minute=((when - history.START) / np.timedelta64(1, "m")).astype(np.int64),
        amount=table["amount"].to_numpy().astype(np.float64),
        mode=np.asarray(mode.to_numpy(), dtype=np.int64),
        trade=np.unique(whole("mcc"), return_inverse=True)[1],
        shop=np.unique(whole("merchant_id"), return_inverse=True)[1],
        place=np.asarray(place, dtype=np.int64),
        abroad=pc.greater(pc.utf8_length(state), 2).to_numpy(),
        decline=np.asarray(bits, dtype=np.int64),
        lat=spots[place, 0],
        lon=spots[place, 1],
        fraud=whole("is_fraud"),
        pattern=whole("scenario_id"),
        row=whole("row_id"),
    )


def raw_files(raw: Path) -> list[Path]:
    """The benchmark's files, after checking every fingerprint."""
    files = [raw / f"part-{i:02d}.parquet" for i in range(len(PARTS))]
    for path, wanted in zip([*files, raw / "city_geo.json"], [*PARTS, PLACES_SHA256], strict=True):
        if not path.exists() or file_hash(path) != wanted:
            raise DataError(
                f"{path} is missing or not the expected version. Get it from {history.PAGE}"
            )
    return files


def prepare(raw: Path, prepared: Path) -> None:
    """Check every fingerprint, drop the sealed period and the years before 2012, and save."""
    files = raw_files(raw)
    table = pq.read_table(
        files,
        filters=(pc.field("split") != "test")
        & (pc.field("timestamp") >= pa.scalar(history.START.astype("datetime64[us]")))
        & (pc.field("timestamp") < pa.scalar(history.SEAL.astype("datetime64[us]"))),
    )
    pay, order = encode(table, json.loads((raw / "city_geo.json").read_text())).sort()
    held_out = pc.equal(table["split"].cast(pa.string()), "validation").to_numpy()[order]
    columns = {f.name: getattr(pay, f.name) for f in fields(Payments)}
    prepared.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.table({**columns, "held_out": held_out}), prepared)


def load(prepared: Path) -> tuple[Payments, Marks]:
    """All development payments, and which ones are the benchmark's own validation set."""
    table = pq.read_table(prepared)
    pay = Payments(**{f.name: table[f.name].to_numpy() for f in fields(Payments)})
    if pay.minute.max() >= minutes(str(history.SEAL)):
        raise DataError("the prepared file holds rows from the sealed test period")
    return pay, table["held_out"].to_numpy()
