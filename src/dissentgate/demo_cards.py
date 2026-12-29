"""Choose the example cards for the live demo and save them with everything needed to judge them.

All payments shown are from June 2018: later than anything the final model learned from, and before
the sealed exam years. They were picked by hand after seeing the model's answers.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from dissentgate import history, history_files
from dissentgate.baf import DataError
from dissentgate.card_model import BACK, RELEASED, CardModel, fingerprint
from dissentgate.history import Payments, minutes
from dissentgate.stories import FILES, ONLINE

LEARNED_UNTIL = "2018-06-01"


@dataclass(frozen=True)
class Pick:
    id: str
    title: str
    summary: str
    card: int
    from_end: int  # the first payment shown, counted back from the card's last one in June 2018
    count: int


PICKS = (
    Pick(
        "ordinary",
        "An ordinary fortnight",
        "Groceries, a big online bill and cash transfers near home. Nothing here should stop.",
        *(11072, 10, 8),
    ),
    Pick(
        "stolen",
        "A stolen card",
        "A thief starts small near the owner's home, then buys more and more.",
        *(1631, 28, 12),
    ),
    Pick(
        "testing",
        "Testing a stolen number",
        "Tiny online payments, minutes apart, to see if the card still works. Then a real one.",
        *(7296, 10, 10),
    ),
    Pick(
        "cloned",
        "A copy of the card",
        "The owner shops in Tampa while a copy is used elsewhere. The first frauds slip through.",
        *(9290, 26, 14),
    ),
    Pick(
        "questioned",
        "An honest payment that looks odd",
        "The owner is travelling and buys clothes online. The model is unsure and asks a person.",
        *(16180, 19, 9),
    ),
    Pick(
        "missed",
        "A fraud the model misses",
        "A travel booking that fits this card's habits. The model approves it, and it is wrong.",
        *(1670, 34, 8),
    ),
)
SHOP_TYPES = {
    4722: "Travel agency",
    4784: "Road tolls",
    4814: "Phone company",
    4829: "Money transfer",
    4899: "TV and internet",
    4900: "Utilities",
    5045: "Computers",
    5192: "Books and news",
    5211: "Building supplies",
    5300: "Wholesale club",
    5310: "Discount store",
    5311: "Department store",
    5411: "Grocery",
    5499: "Convenience store",
    5541: "Petrol station",
    5651: "Clothing",
    5655: "Sports clothing",
    5732: "Electronics",
    5812: "Restaurant",
    5813: "Bar",
    5814: "Fast food",
    5815: "Digital goods",
    5912: "Pharmacy",
    5921: "Wine and spirits",
    5942: "Bookshop",
    6300: "Insurance",
    7538: "Car repair",
    7802: "Horse racing",
    7832: "Cinema",
    8021: "Dentist",
}
CHOICES = (5411, 5541, 5812, 5912, 5311, 5732, 4722, 5815)
PLACES = {
    "new-york": ("New York", "NY"),
    "los-angeles": ("Los Angeles", "CA"),
    "rome": ("Rome", "Italy"),
}
COLUMNS = ["row_id", "card", "timestamp", "mcc", "merchant_city", "merchant_state", "use_chip"]


def _open_rows(files: list[Path], wanted: Any) -> list[dict[str, Any]]:
    """Rows of the benchmark's own files, never from the sealed years."""
    table = pq.read_table(
        files,
        columns=COLUMNS,
        filters=wanted
        & (pc.field("timestamp") >= pa.scalar(history.START.astype("datetime64[us]")))
        & (pc.field("timestamp") < pa.scalar(history.SEAL.astype("datetime64[us]"))),
    )
    rows: list[dict[str, Any]] = table.to_pylist()
    return rows


def _place(pay: Payments, row_id: int) -> dict[str, Any]:
    at = int(np.flatnonzero(pay.row == row_id)[0])
    spot = {name: float(getattr(pay, name)[at]) for name in ("lat", "lon")}
    return {
        "place": int(pay.place[at]),
        "abroad": bool(pay.abroad[at]),
        **{name: None if np.isnan(value) else value for name, value in spot.items()},
    }


def export(prepared: Path, raw: Path, models: Path, folder: Path) -> str:
    """Write the example cards and return their fingerprint."""
    files = history_files.raw_files(raw)
    everyone, _ = history_files.load(prepared)
    model = CardModel.load(models, RELEASED)
    ids = [pick.card for pick in PICKS]
    chosen = np.isin(everyone.card, ids)
    shop, pay = history.shop_facts(everyone)[chosen], everyone.take(chosen)
    recent = pc.field("timestamp") >= pa.scalar(np.datetime64(LEARNED_UNTIL, "us"))
    known = {r["row_id"]: r for r in _open_rows(files, pc.field("card").isin(ids) & recent)}

    x, _ = history.facts(pay)
    x[:, -shop.shape[1] :] = shop
    suspicion = np.full(len(pay), np.nan)
    stories = []
    for pick in PICKS:
        first = int(np.searchsorted(pay.card, pick.card, "right")) - pick.from_end
        rows = np.arange(first, first + pick.count)
        if pay.minute[first] < minutes(LEARNED_UNTIL) or not (pay.card[rows] == pick.card).all():
            raise DataError(f"story {pick.id} leaves June 2018 or its card")
        near = np.arange(first - BACK, first + pick.count)
        suspicion[near] = model.suspicion(x[near], pay.person[near])
        steps = []
        for row in rows.tolist():
            source = known[int(pay.row[row])]
            online = pay.mode[row] == ONLINE or np.isnan(pay.lat[row])
            city = f"{source['merchant_city']}, {source['merchant_state']}"
            steps.append(
                {"shop_type": SHOP_TYPES[source["mcc"]], "place": "Online" if online else city}
            )
        stories.append(
            {
                **{name: getattr(pick, name) for name in ("id", "title", "summary")},
                "first_row": first,
                "steps": steps,
            }
        )
    places = []
    for name, (city, state) in PLACES.items():
        field = pc.field("merchant_city") == city, pc.field("merchant_state") == state
        row = _open_rows(files, field[0] & field[1])[0]["row_id"]
        places.append({"id": name, "name": f"{city}, {state}", **_place(everyone, row)})
    online = int(everyone.row[np.flatnonzero(everyone.mode == ONLINE)[0]])
    places.append({"id": "online", "name": "Online", **_place(everyone, online)})
    about = {
        "model": RELEASED,
        "source": history.PAGE,
        "stories": stories,
        "places": places,
        "shop_types": [
            {"id": str(code), "name": SHOP_TYPES[code], "trade": model.trades.index(code)}
            for code in CHOICES
        ],
    }
    folder.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        folder / FILES[0],
        **{f.name: getattr(pay, f.name) for f in fields(Payments)},
        suspicion=suspicion,
        shop_facts=shop,
    )
    (folder / FILES[1]).write_text(json.dumps(about, indent=1) + "\n")
    return fingerprint(folder, FILES)
