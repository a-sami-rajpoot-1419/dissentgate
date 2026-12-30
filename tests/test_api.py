import json
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from dissentgate import api, card_model, history, stories
from dissentgate.card_model import CardModel
from dissentgate.history import DAY, Payments
from dissentgate.policy import Action
from dissentgate.stories import Changes, StoryBook
from dissentgate.trees import BundleError
from test_history import made_up

TOKEN = "t" * api.MIN_TOKEN
FIRST = {"story": "one", "step": 0}


def one_split(feature: int, threshold: float, low: float, high: float) -> dict[str, np.ndarray]:
    """A single tree with one question, in the file format of the real model."""
    return {
        "tree_roots": np.array([0]),
        "tree_feature": np.array([feature, 0, 0]),
        "tree_threshold": np.array([threshold, 0.0, 0.0]),
        "tree_missing_left": np.array([True, True, True]),
        "tree_left": np.array([1, 0, 0]),
        "tree_right": np.array([2, 0, 0]),
        "tree_value": np.array([0.0, low, high]),
        "tree_is_leaf": np.array([False, True, True]),
        "tree_base": np.array([0.0]),
    }


@pytest.fixture(scope="module")
def book() -> StoryBook:
    """Blocks above 500, asks a person after a busy day, approves the rest."""
    pay = made_up(6, 40)
    online = pay.mode == 2
    pay = replace(pay, lat=np.where(online, np.nan, pay.lat), lon=np.where(online, np.nan, pay.lon))
    x, names = history.facts(pay)
    first = [one_split(names.index("amount"), 500, -8, 8)]
    second = [
        one_split(names.index("amount"), 500, -8, 8),
        one_split(names.index("payments 24h"), 0.5, 0, 5),
    ]
    model = CardModel(first, second, np.zeros(99, dtype=np.int64), names, list(range(8)))
    last = int(np.searchsorted(pay.card, pay.card[0], "right")) - 3
    steps = [{"shop_type": "Grocery", "place": "Town"}] * 3
    story = {"id": "one", "title": "One", "summary": "A card.", "first_row": last, "steps": steps}
    far = {"id": "far", "name": "Far", "place": 999, "abroad": True, "lat": 41.9, "lon": 12.5}
    web = {"id": "online", "name": "Online", "place": 0, "abroad": False}
    about = {
        "source": "made up",
        "stories": [story],
        "places": [far, {**web, "lat": None, "lon": None}],
        "shop_types": [{"id": "5411", "name": "Grocery", "trade": 1}],
    }
    return StoryBook(model, pay, model.suspicion(x, pay.person), x[:, -3:], about)


@pytest.fixture
def client(book: StoryBook) -> Iterator[TestClient]:
    headers = {"authorization": f"Bearer {TOKEN}"}
    app = api.create_app(book, TOKEN)
    with TestClient(app, raise_server_exceptions=False, headers=headers) as made:
        yield made


def assert_error(response, status: int, code: str) -> None:  # type: ignore[no-untyped-def]
    assert response.status_code == status
    body = response.json()
    assert body.keys() == {"code", "message", "request_id"}
    assert body["code"] == code
    assert response.headers["x-request-id"] == body["request_id"]
    assert response.headers["x-content-type-options"] == "nosniff"


def test_the_served_chance_is_the_models_own(client: TestClient, book: StoryBook) -> None:
    x, _ = history.facts(book.pay)
    full = np.column_stack([x, history.memory(book.pay, book.suspicion)])
    for step in range(3):
        _, row = book.step("one", step)
        seen = card_model.known_now(book.pay.take(np.arange(row + 1)))
        x[row, book.model.names.index("confirmed fraud")] = history.facts(seen)[0][-1, -4]
        full[row, : x.shape[1]] = x[row]
        body = client.post("/v1/judge", json={"story": "one", "step": step}).json()
        assert body["chance"] == pytest.approx(float(book.model.chance(full[[row]])[0]), abs=1e-5)
        assert body["truth"]["fraud"] == bool(book.pay.fraud[row])
        alone = card_model.known_now(book.pay.take(np.array([row])))
        first_look = book.model.judge(alone, book.shop[row], np.empty(0))[0]
        assert body["without_memory"]["chance"] == pytest.approx(first_look, abs=1e-5)
        worst = full[row, x.shape[1]]
        shown = body["clues"]["worst_suspicion_24h"]
        assert shown is None if np.isnan(worst) else shown == pytest.approx(worst, abs=1e-4)
        assert body["clues"]["payments_24h"] == x[row, book.model.names.index("payments 24h")]


def test_changes_reach_the_model_and_hide_the_truth(client: TestClient) -> None:
    large = client.post("/v1/judge", json={**FIRST, "changes": {"amount": 9000}}).json()
    assert large["decision"] == "block" and large["truth"] is None
    busy = client.post(
        "/v1/judge", json={**FIRST, "changes": {"amount": 20, "minutes_after_last": 5}}
    ).json()
    quiet = client.post(
        "/v1/judge", json={**FIRST, "changes": {"amount": 20, "minutes_after_last": 2 * DAY}}
    ).json()
    assert busy["chance"] > quiet["chance"]
    assert busy["clues"]["minutes_since_last"] == 5


def test_a_changed_payment_is_a_consistent_one(book: StoryBook) -> None:
    first, row = book.step("one", 1)
    card, shop = book.pay.take(np.arange(first, row + 1)), book.shop[row]
    online, _ = book.change(card, shop, Changes(way="online", place="far"))
    assert online.mode[-1] == 2 and np.isnan(online.lat[-1]) and not online.abroad[-1]
    back, _ = book.change(online, shop, Changes(way="chip"))
    home = history.homes(online)[-1]
    assert back.lat[-1] == (online.lat[home] if home >= 0 else 41.9)
    moved, facts = book.change(card, shop, Changes(way="chip", place="far", shop_type="5411"))
    assert (moved.place[-1], moved.abroad[-1], moved.trade[-1]) == (999, True, 1)
    assert moved.shop[-1] not in book.pay.shop and not facts.any()
    assert np.array_equal(moved.amount, card.amount) and card.place[-1] != 999


def test_a_chance_that_cannot_be_worked_out_goes_to_a_person() -> None:
    assert card_model.decide(float("nan")) is Action.REVIEW


def test_stories_and_model_are_described(client: TestClient, book: StoryBook) -> None:
    body = client.get("/v1/stories").json()
    story = body["stories"][0]
    assert len(story["steps"]) == 3 and story["earlier_payments"] >= len(story["before"]) > 0
    assert [place["id"] for place in body["places"]] == ["far"]
    assert "first_row" not in story and "card" not in json.dumps(body["shop_types"])
    model = client.get("/v1/model").json()
    assert model["block_from"] == pytest.approx(10 / 110) and model["simulated"] is True


@pytest.mark.parametrize(
    "body",
    [
        '{"story": "one"}',
        '{"story": "one", "step": "0"}',
        '{"story": "one", "step": -1}',
        '{"story": "one", "step": 3}',
        '{"story": "two", "step": 0}',
        '{"story": "../one", "step": 0}',
        '{"story": "one", "step": 0, "card_number": "4111"}',
        '{"story": "one", "step": 0, "changes": {"amount": NaN}}',
        '{"story": "one", "step": 0, "changes": {"amount": 1e9}}',
        '{"story": "one", "step": 0, "changes": {"place": "moon"}}',
        '{"story": "one", "step": 0, "changes": {"shop_type": "9999"}}',
        '{"story": "one", "step": 0, "changes": {"minutes_after_last": 0}}',
        "not json",
        "",
    ],
)
def test_bad_input_is_refused(client: TestClient, body: str) -> None:
    headers = {"content-type": "application/json"}
    assert_error(client.post("/v1/judge", content=body, headers=headers), 422, "invalid_input")


def test_large_requests_are_refused_without_a_length_header(client: TestClient) -> None:
    chunks = (b"x" * 10_000 for _ in range(api.MAX_BODY_BYTES // 10_000 + 2))
    assert_error(client.post("/v1/judge", content=chunks), 413, "too_large")


def test_only_the_health_check_is_open(book: StoryBook) -> None:
    stranger = TestClient(api.create_app(book, TOKEN))
    assert stranger.get("/health").json()["status"] == "ok"
    for headers in ({}, {"authorization": "Bearer wrong"}, {"authorization": f"Basic {TOKEN}"}):
        assert_error(stranger.get("/v1/stories", headers=headers), 401, "unauthorized")
        assert_error(stranger.post("/v1/judge", json=FIRST, headers=headers), 401, "unauthorized")


def test_the_health_check_names_the_released_version(
    book: StoryBook, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(api, "COMMIT_FILE", tmp_path / "commit.txt")
    health = lambda: TestClient(api.create_app(book, TOKEN)).get("/health").json()  # noqa: E731
    assert health()["commit"] == "not a release"
    (tmp_path / "commit.txt").write_text("a" * 40 + "\n")
    assert health()["commit"] == "a" * 40


def test_unknown_pages_and_methods(client: TestClient) -> None:
    assert_error(client.get("/nothing"), 404, "not_found")
    assert_error(client.get("/docs"), 404, "not_found")
    assert_error(client.get("/v1/judge"), 405, "not_allowed")


def test_a_busy_service_says_so(book: StoryBook, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(api, "AT_ONCE", 0)
    monkeypatch.setattr(api, "PATIENCE", 0.01)
    full = TestClient(api.create_app(book, TOKEN), headers={"authorization": f"Bearer {TOKEN}"})
    response = full.post("/v1/judge", json=FIRST)
    assert_error(response, 503, "busy")
    assert response.headers["retry-after"] == "3"


def test_internal_details_are_not_shown(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def explode(*_: object, **__: object) -> None:
        raise RuntimeError("private detail")

    monkeypatch.setattr(StoryBook, "judge", explode)
    response = client.post("/v1/judge", json=FIRST)
    assert_error(response, 500, "internal_error")
    assert "private detail" not in response.text


def test_startup_needs_settings_and_the_right_files(
    book: StoryBook, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("DISSENTGATE_API_TOKEN", raising=False)
    monkeypatch.delenv("DISSENTGATE_FILES_DIR", raising=False)
    with pytest.raises(RuntimeError, match="DISSENTGATE_API_TOKEN is not set"):
        api.create_app()
    with pytest.raises(RuntimeError, match="at least"):
        api.create_app(book, "short")
    monkeypatch.setenv("DISSENTGATE_API_TOKEN", TOKEN)
    with pytest.raises(RuntimeError, match="DISSENTGATE_FILES_DIR is not set"):
        api.create_app()
    monkeypatch.setenv("DISSENTGATE_FILES_DIR", str(tmp_path))
    monkeypatch.setattr(card_model, "RELEASED", book.model.save(tmp_path))
    with pytest.raises(BundleError, match="missing"):
        api.create_app()
    save_cards(book, tmp_path)
    with pytest.raises(BundleError, match="fingerprint"):
        api.create_app()
    mark = card_model.fingerprint(tmp_path, stories.FILES)
    monkeypatch.setattr(stories, "RELEASED", mark)
    assert TestClient(api.create_app()).get("/health").json()["status"] == "ok"


def save_cards(book: StoryBook, folder: Path) -> None:
    columns = {name: getattr(book.pay, name) for name in Payments.__annotations__}
    np.savez(folder / stories.FILES[0], **columns, suspicion=book.suspicion, shop_facts=book.shop)
    (folder / stories.FILES[1]).write_text(json.dumps(book.about))
