# ruff: noqa: E501 - the page is one text, and its lines are its paragraphs
"""The last try for a consensus on card histories: our trees and a network of our own.

`export` writes the data file and the notebook for Kaggle, where the network is trained on a free
graphics card. `run` joins the scores that come back with our trees. The rules were written in
docs/DECISIONS.md before the network was trained.
"""

from __future__ import annotations

import hashlib
import json
import lzma
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from dissentgate import history_files, signal_check
from dissentgate.baf import DataError
from dissentgate.history import Floats, Ints, Marks, Payments, minutes
from dissentgate.recorder import Registry, file_hash
from dissentgate.second_opinion import NETWORK, TWIN, TWIN_SEEDS, compare, our_trees, verdict
from dissentgate.signal_check import GAIN

STAGE = "final-try"
SCRIPT = Path("kaggle/train_network.py")
LEARN, STOP, JUDGE, END = "2014-01-01", "2016-12-01", "2017-01-01", "2018-01-01"
RARE = 5  # shops and places seen less often in training share one number
PART = 9_000_000  # bytes per uploaded part
SOUND = 0.68  # the published trees' level; a weaker network points to a fault in the training
MODES = 3


def _numbered(value: Ints, known: Marks) -> NDArray[np.uint16]:
    """0 is kept for padding, 1 means rare or never seen while training."""
    names, count = np.unique(value[known], return_counts=True)
    names = names[count >= RARE]
    at = np.minimum(np.searchsorted(names, value), len(names) - 1)
    return np.where(names[at] == value, at + 2, 1).astype(np.uint16)


def pack(pay: Payments) -> bytes:
    """The payments as one file. Fraud answers after the training months are replaced by -1."""
    if pay.minute.max() >= minutes(END):
        raise DataError("the file for Kaggle must stop at the end of 2017")
    known = pay.minute < minutes(STOP)
    new = np.r_[True, pay.card[1:] != pay.card[:-1]]
    refusal = np.unique(pay.decline, return_inverse=True)[1]
    square = np.nan_to_num(pay.lat // 5 * 100 + pay.lon // 5, nan=99_999).astype(np.int64)
    columns: dict[str, NDArray[Any]] = {
        "length": np.diff(np.r_[np.flatnonzero(new), len(pay)]).astype(np.int32),
        "step": np.where(new, pay.minute, np.diff(pay.minute, prepend=0)).astype(np.int32),
        "cents": np.round(pay.amount * 100).astype(np.int32),
        "shop": _numbered(pay.shop, known),
        "place": _numbered(pay.place, known),
        "region": _numbered(square, known),
        "trade": pay.trade.astype(np.uint8),
        "how": (pay.mode + MODES * (pay.abroad + 2 * refusal)).astype(np.uint8),
        "answer": np.where(known, pay.fraud, -1).astype(np.int8),
    }
    packed, about = [], []
    for name, column in columns.items():
        raw = column.view(np.uint8).reshape(-1, column.itemsize).T.tobytes()
        packed.append(lzma.compress(raw, preset=2))
        about.append({"name": name, "type": column.dtype.str, "bytes": len(packed[-1])})
    head = json.dumps(
        {
            "source": "Toloka CardHistory-Fraud (Apache-2.0), simulated payments, 2012 to 2017",
            "learn_from": minutes(LEARN),
            "answers_until": minutes(STOP),
            "judge_from": minutes(JUDGE),
            "columns": about,
        }
    ).encode()
    return len(head).to_bytes(8, "little") + head + b"".join(packed)


def notebook(script: str, fingerprint: str) -> str:
    """The script as a notebook, with the fingerprint of the only data it accepts."""
    start = (
        f'FINGERPRINT = "{fingerprint}"\n'
        'main(Path("/kaggle/input"), Path("/kaggle/working"), FINGERPRINT, SETTINGS)\n'
    )
    intro = (
        "# DissentGate: final try\nTrains one kind of network three times on simulated card "
        "payments. Needs a graphics card. Needs no internet, key or password."
    )
    cells = [
        {"cell_type": "markdown", "metadata": {}, "source": intro},
        *(
            {
                "cell_type": "code",
                "metadata": {},
                "execution_count": None,
                "outputs": [],
                "source": text,
            }
            for text in (script, start)
        ),
    ]
    kernel = {"display_name": "Python 3", "language": "python", "name": "python3"}
    page = {
        "cells": cells,
        "metadata": {"kernelspec": kernel, "language_info": {"name": "python"}},
        "nbformat": 4,
        "nbformat_minor": 4,
    }
    return json.dumps(page, indent=1)


def export(prepared: Path, folder: Path) -> None:
    pay, _ = history_files.load(prepared)
    blob = pack(pay.take(pay.minute < minutes(END)))
    fingerprint = hashlib.sha256(blob).hexdigest()
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("final-try-*.bin"):
        old.unlink()
    parts = range(0, len(blob), PART)
    for i, at in enumerate(parts):
        (folder / f"final-try-{i:02d}.bin").write_bytes(blob[at : at + PART])
    (folder / "final-try.ipynb").write_text(notebook(SCRIPT.read_text(), fingerprint))
    print(f"Wrote {len(parts)} parts, {len(blob) / 1e6:.0f} MB, and the notebook to {folder}")


def returned(folder: Path, rows: int) -> tuple[list[Floats], dict[str, Any]]:
    """The network's scores, checked before use."""
    notes = json.loads((folder / "notes.json").read_text())
    scores = []
    for seed in notes["settings"]["seeds"]:
        score = np.load(folder / f"network-seed{seed}.npy", allow_pickle=False)
        if score.shape != (rows,) or not np.isfinite(score).all():
            raise DataError(f"the scores of seed {seed} are incomplete")
        scores.append(score.astype(np.float64))
    return scores, notes


def run(registry: Registry, prepared: Path, folder: Path) -> None:
    pay, _ = history_files.load(prepared)
    pay = pay.take(pay.minute < minutes(END))
    judge = pay.minute >= minutes(JUDGE)
    scores, notes = returned(folder, int(judge.sum()))
    judged = judge & signal_check.counted(pay)
    kept = judged[judge]
    plan = signal_check.make_plan(
        STAGE,
        f"Our own network adds at least {GAIN:.0%} of the fraud to our trees, beyond luck and "
        "more than extra copies of our own trees do.",
        prepared,
        int(judge.sum()),
        {
            "train": [LEARN, STOP],
            "judge": [JUDGE, END],
            "copies": list(TWIN_SEEDS),
            "say": "half each",
            "network": notes["settings"],
            "network data": notes["data"],
            "network trained on": notes["device"],
            "network files": {p.name: file_hash(p) for p in sorted(folder.glob("network-*.npy"))},
        },
    )
    with registry.run(plan) as outcome:
        ours, copies = our_trees(pay, judge, judged, STOP)
        partners = {NETWORK: [s[kept] for s in scores], TWIN: copies}
        result = compare(ours, partners, pay.fraud[judged], pay.person[judged], pay.pattern[judged])
        network = result["partners"][NETWORK]
        result["sound"] = network["alone"] >= SOUND
        result["verdict"] = verdict(result) if result["sound"] else "not a fair try"
        outcome.metrics = result
        outcome.finding = (
            f"Joined with our own network the trees catch {100 * network['gain']:+.1f} points: "
            f"{result['verdict']}."
        )
    print(outcome.metrics, outcome.finding, flush=True)


MEANING = {
    "clear signal": "By the rules, the consensus is built from our trees and the network.",
    "unclear": "By the rules, this is not a clear win. Combining models ends on this data, and the project goes on with the trees.",
    "no signal": "By the rules, combining models ends on this data, and the project goes on with the trees.",
    "not a fair try": "The network alone is weaker than the published trees, which points to a fault in its training. By the rules, only such a fault may be repaired.",
}


def write_report(entries: list[dict[str, Any]]) -> str:
    done = [e for e in entries if e["stage"] == STAGE and e["status"] == "completed"]
    if not done:
        raise ValueError("The final try has not been run")
    m, config = done[-1]["metrics"], done[-1]["config"]
    network, twin = m["partners"][NETWORK], m["partners"][TWIN]

    def band(values: list[float]) -> str:
        return " to ".join(f"{100 * v:+.1f}" for v in values)

    rows = [
        f"| {name} | {p['alone']:.1%} | {p['joined']:.1%} | {100 * p['gain']:+.1f} | "
        f"{band(p['halves']).replace(' to ', ' / ')} | {band(p['range'])} | {p['repairs']} | "
        f"{p['misses we catch']} |"
        for name, p in (("our network", network), (TWIN, twin))
    ]
    kinds = ", ".join(f"{k} {v}" for k, v in network["repairs by kind"].items()) or "none"
    return f"""# Final try: our trees and a network of our own

Generated by `dissentgate history-report`. Do not edit by hand.

**Development test on {m["frauds"]:,} simulated frauds of 2017. The sealed test years were not used.**

## Answer

**{m["verdict"].capitalize()}.** Joining our own network changes the fraud our trees catch by {100 * network["gain"]:+.1f} points, 95% range {band(network["range"])}.
Joining more copies of our trees changes it by {100 * twin["gain"]:+.1f} points. The network's gain minus the copies' gain has a range of {band(network["over the copies"])}.

{MEANING[m["verdict"]]}

The rules were written in [DECISIONS.md](../DECISIONS.md) before the network was trained.

## Results

Our trees alone catch {m["alone"]:.1%} and miss {m["missed"]} frauds, at five false alarms per catch. Each partner gets half the say, by its place in the queue. No weight was tuned.

| Partner | Alone | Joined with ours | Gain, points | Each half of the people | 95% range | Our misses it catches | Its misses we catch |
|---|---|---|---|---|---|---|---|
{chr(10).join(rows)}

Kinds of fraud the network catches and we miss: {kinds}.

## How it was done

- Both sides learned from fraud answers of January 2014 to November 2016 and were judged on 2017.
- The network has {config["network"]["layers"]} layers of width {config["network"]["width"]} and reads a card's last {config["network"]["window"]} payments. It follows the published Teacher 5M of [Toloka's benchmark](https://github.com/Toloka/CardHistory-Fraud), in our own code, and was trained {len(config["network"]["seeds"])} times on Kaggle ({config["network trained on"]}).
- The file sent to Kaggle held no fraud answers after November 2016. The network's scores were judged on our own computer.

## Limits

- Payments and fraud are simulated. Real thieves may behave differently.
- 2017 was already used to judge nine ideas, so it is a development year and not a fresh exam.
- Our trees also know earlier confirmed frauds on the card, 30 days late. The network does not get them.
- One kind of network with published settings was tried. Another design or more tuning might do better or worse.
"""
