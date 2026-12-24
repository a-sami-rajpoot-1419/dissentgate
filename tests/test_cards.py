"""The card data loader, tested on small made-up files with the same kinds of column."""

import csv
import hashlib
import io
import stat
import zipfile
from dataclasses import replace
from pathlib import Path

import numpy as np
import pyarrow as pa
import pytest

from dissentgate import cards, last_round, members, rolling, stage2, stage3
from dissentgate.baf import DataError
from dissentgate.cards_report import card_ids, write_report
from dissentgate.consensus import Method
from dissentgate.datasets import BAF, CARDS
from dissentgate.models import MODEL_NAMES
from dissentgate.recorder import RecordError, Registry, TestLooks
from test_stage2 import SMALL

ROWS = 2100
Row = dict[str, object]


def make_rows() -> tuple[list[Row], list[Row]]:
    rng = np.random.default_rng(0)
    payments, identity = [], []
    for i in range(ROWS):
        period = i * 7 // ROWS
        signal = float(rng.normal())
        payments.append(
            {
                "TransactionID": 1000 + i,
                "isFraud": int(signal + rng.normal() > 1.5),
                "TransactionDT": cards.DAY * (1 + 26 * period) + i,
                "TransactionAmt": round(float(np.exp(signal)), 2),
                **{f"card{n}": int(rng.integers(5)) for n in (1, 2, 3, 5)},
                "card4": "xy"[int(rng.integers(2))],
                "card6": "LATE" if period == 3 else "credit",
                "addr1": "" if i % 3 == 0 else int(rng.integers(4)),
                "addr2": 87,  # never changes
                "D4": round(float(rng.normal()), 3),
                "V1": round(signal, 4),
                "V2": round(signal * 2, 4),  # a near copy of V1
                "V3": "" if i % 3 == 0 else round(float(rng.random()), 4),
            }
        )
        if i % 4 == 0:
            identity.append({"TransactionID": 1000 + i, "id_01": i % 9, "DeviceType": "phone"})
    return payments, identity


def pack(path: Path, payments: list[Row], identity: list[Row]) -> cards.Source:
    found = {}
    with zipfile.ZipFile(path, "w") as archive:
        for name, rows in ((cards.PAYMENTS, payments), (cards.IDENTITY, identity)):
            text = io.StringIO()
            writer = csv.DictWriter(text, list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
            content = text.getvalue().encode()
            archive.writestr(name, content)
            found[name] = cards.Member(hashlib.sha256(content).hexdigest(), len(content))
    return cards.Source(found, ROWS)


@pytest.fixture(scope="module")
def prepared(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, cards.Source]:
    folder = tmp_path_factory.mktemp("cards")
    payments, identity = make_rows()
    source = pack(folder / "raw.zip", payments[::-1], identity)  # out of order on purpose
    cards.prepare(folder / "raw.zip", folder / "cards.parquet", source)
    return folder / "cards.parquet", source


@pytest.fixture(scope="module")
def parts(prepared: tuple[Path, cards.Source]) -> dict[str, pa.Table]:
    return cards.load_development(*prepared)


def test_development_data_is_in_time_order_without_gap_or_test(
    prepared: tuple[Path, cards.Source], parts: dict[str, pa.Table]
) -> None:
    periods = {name: set(part["period"].to_pylist()) for name, part in parts.items()}
    assert periods == {"train": {0, 1, 2}, "tune": {3}, "calibrate": {4}}
    seconds = parts["train"]["TransactionDT"].to_numpy()
    assert (np.diff(seconds) > 0).all()
    assert "TransactionID" not in parts["train"].column_names
    assert stat.S_IMODE(prepared[0].stat().st_mode) == 0o600


def test_reading_the_test_period_is_recorded_and_limited(
    prepared: tuple[Path, cards.Source], tmp_path: Path
) -> None:
    looks = TestLooks(tmp_path / "looks.jsonl")
    ask = {"approved_by": "owner", "reason": "check", "version": "v1"}
    for _ in range(3):
        table = cards.load_test(prepared[0], looks, source=prepared[1], **ask)
        assert set(table["period"].to_pylist()) == {6}
    with pytest.raises(RecordError, match="looks are used"):
        cards.load_test(prepared[0], looks, source=prepared[1], **ask)


def test_encoder_learns_from_training_only(parts: dict[str, pa.Table]) -> None:
    encoder = cards.Encoder.fit(parts["train"])
    names = encoder.names
    assert not {"isFraud", "TransactionDT", "period", "addr2", "V2", "card6=LATE"} & set(names)
    # addr1 and V3 are empty for the same payments, so one column says so.
    assert "addr1 missing" in names
    assert "V3 missing" not in names
    x = encoder.transform(parts["tune"])
    assert x.shape == (300, len(names))
    assert (x[:, names.index("card6=credit")] == 0).all()
    assert (x[:, names.index("card6 seen before")] == 0).all()
    empty = np.isnan(x[:, names.index("addr1")])
    np.testing.assert_array_equal(empty, x[:, names.index("addr1 missing")] == 1)
    assert not np.isnan(
        np.delete(x, [i for i, n in enumerate(names) if n in encoder.numbers], 1)
    ).any()


def test_counts_match_the_training_rows(parts: dict[str, pa.Table]) -> None:
    train = parts["train"]
    encoder = cards.Encoder.fit(train)
    codes = train["card1"].to_numpy()
    expected = np.log1p(np.bincount(codes)[codes])
    found = encoder.transform(train)[:, encoder.names.index("card1 seen before")]
    np.testing.assert_allclose(found, expected)


def test_errors_never_quote_the_data(tmp_path: Path) -> None:
    payments, identity = make_rows()
    raw, out = tmp_path / "raw.zip", tmp_path / "out.parquet"
    # The reader guesses column types from the start, so a late text value breaks it.
    many = [dict(row) for row in payments * 40]
    many[-1]["TransactionAmt"] = "SECRET-VALUE"
    source = pack(raw, many, identity)
    with pytest.raises(DataError) as caught:
        cards.prepare(raw, out, source)
    assert "SECRET" not in str(caught.value)
    assert caught.value.__cause__ is None
    assert not out.exists()


def test_wrong_files_are_refused(tmp_path: Path) -> None:
    payments, identity = make_rows()
    raw, out = tmp_path / "raw.zip", tmp_path / "out.parquet"
    good = pack(raw, payments, identity)
    with pytest.raises(DataError, match="fingerprint"):
        wrong = replace(good.members[cards.PAYMENTS], sha256="0" * 64)
        cards.prepare(raw, out, cards.Source({**good.members, cards.PAYMENTS: wrong}, ROWS))
    with pytest.raises(DataError, match="expected 5 rows"):
        cards.prepare(raw, out, replace(good, rows=5))
    source = pack(raw, [*payments[:-1], payments[0]], identity)
    with pytest.raises(DataError, match="not unique"):
        cards.prepare(raw, out, source)
    source = pack(raw, payments[: ROWS // 2], identity)
    with pytest.raises(DataError, match="7 periods"):
        cards.prepare(raw, out, source)
    raw.write_bytes(b"not a zip")
    with pytest.raises(DataError, match="damaged"):
        cards.prepare(raw, out, good)


def test_report_shows_no_answers_for_the_gap_or_test(
    prepared: tuple[Path, cards.Source], parts: dict[str, pa.Table]
) -> None:
    report = write_report(parts, cards.period_sizes(prepared[0]), prepared[1])
    lines = [line for line in report.splitlines() if line.startswith(("| 5 |", "| 6 |"))]
    assert lines == [
        "| 5 | gap, unused | 300 | not looked at |",
        "| 6 | test | 300 | not looked at |",
    ]


def test_guessed_cards_are_the_same_only_when_every_column_is(parts: dict[str, pa.Table]) -> None:
    table = parts["train"]
    ids = card_ids(table)
    keys = list(
        zip(
            *(
                table[n].to_pylist()
                for n in ("card1", "card2", "card3", "card4", "card5", "card6", "addr1")
            ),
            strict=True,
        )
    )
    assert len(set(ids.tolist())) == len(set(keys))
    assert len(set(zip(ids.tolist(), keys, strict=True))) == len(set(keys))


def test_every_step_runs_on_cards_and_ignores_the_other_dataset(
    parts: dict[str, pa.Table], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(stage2, "TRIES", 1)
    monkeypatch.setattr(stage3, "SEEDS", range(1))
    monkeypatch.setattr(members, "SEEDS", range(1))
    monkeypatch.setattr(members, "CANDIDATES", {"extra trees": "Quick."})
    monkeypatch.setattr(stage3, "RESAMPLES", 5)
    monkeypatch.setattr(stage3, "SHARES", (0.5,))
    full = stage3.candidates
    monkeypatch.setattr(stage3, "candidates", lambda *a: full(*a)[-1:])
    registry = Registry(tmp_path / "registry.jsonl", tmp_path)
    small = replace(SMALL, trees=25)
    early = {name: parts[name] for name in ("train", "tune")}
    stage2.tune(registry, early, small, CARDS)
    tuned = stage2.tuned_config(registry.log.verify(), small, CARDS)
    with pytest.raises(RuntimeError, match="found 0"):
        stage2.tuned_config(registry.log.verify(), small, BAF)
    assert tuned.trees == small.trees  # otherwise the next lines test nothing
    stage2.more_rounds(registry, early, CARDS, limit=small.trees, rounds=50)
    last = registry.log.verify()[-1]
    assert last["change_from"] is not None
    better = stage2.tuned_config(registry.log.verify(), small, CARDS)
    assert better.trees == (
        last["metrics"]["chosen"]["trees"] if last["decision"] == "keep" else tuned.trees
    )
    with pytest.raises(RuntimeError, match="none needs more"):
        stage2.more_rounds(registry, early, CARDS, limit=999)
    rolling.make_scores(registry, parts, tuned, tmp_path, CARDS)
    stage3.search(registry, parts, tmp_path, CARDS)
    stage3.ceiling(registry, parts, tmp_path, CARDS)
    monkeypatch.setattr(stage3, "MODEL_NAMES", ("neural_network",))  # the only one tried here
    stage3.scaling(registry, parts, tmp_path, CARDS)
    assert "trees, as they are" in registry.log.verify()[-1]["metrics"]["methods"]
    entries = registry.log.verify()
    with pytest.raises(RuntimeError, match="found 0"):
        stage3.winners(entries, BAF)
    monkeypatch.undo()
    monkeypatch.setattr(stage3, "SEEDS", range(1))
    last_round.make_unseen(registry, parts, tuned, tmp_path)
    monkeypatch.setattr(
        last_round,
        "candidates",
        lambda *a: (
            [Method("raw", model=MODEL_NAMES[0])] if a[0] == "raw" else stage3.candidates(*a)[:1]
        ),
    )
    last_round.search(registry, parts, tmp_path)
    assert set(last_round.best_costs(registry.log.verify())) == {*last_round.FAMILIES, "trees"}
    past, now = last_round.load_unseen(registry.log.verify(), parts, tmp_path)[0, 3]
    assert [len(m.labels) for m in past] == [
        len(rolling.by_month(parts, CARDS)[k]) for k in range(3)
    ]
    forecast = stage3.load_months(entries, parts, tmp_path, 2, CARDS)[0][1]
    assert not np.array_equal(past[2].scores, forecast.scores)
    assert len(now.labels) == len(rolling.by_month(parts, CARDS)[3])
    monkeypatch.setattr(stage3, "candidates", lambda *a: full(*a)[-1:])
    monkeypatch.setattr(stage3, "RESAMPLES", 5)
    monkeypatch.setattr(stage3, "SHARES", (0.5,))
    monkeypatch.setattr(members, "SEEDS", range(1))
    monkeypatch.setattr(members, "CANDIDATES", {"extra trees": "Quick."})
    scores = stage3.load_months(entries, parts, tmp_path, 3, CARDS)
    members.try_members(registry, parts, scores, tuned, CARDS)
    stage3.confirm(registry, parts, tmp_path, CARDS)
    entries = registry.log.verify()
    assert {e["dataset"] for e in entries} == {"ieee-cis"}
    assert not any("honest_blocked" in k for k in entries[-1]["metrics"]["methods"]["ours"])
