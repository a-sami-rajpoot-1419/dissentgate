from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dissentgate.api import MAX_BODY_BYTES, create_app
from dissentgate.models import BundleError, ModelBundle

GOOD = {"features": [0.0] * 8}


@pytest.fixture
def client(bundle: ModelBundle) -> TestClient:
    return TestClient(create_app(bundle, "a" * 64), raise_server_exceptions=False)


def assert_error(response, status: int, code: str) -> None:  # type: ignore[no-untyped-def]
    assert response.status_code == status
    body = response.json()
    assert body.keys() == {"code", "message", "request_id"}
    assert body["code"] == code
    assert response.headers["x-request-id"] == body["request_id"]
    assert response.headers["x-content-type-options"] == "nosniff"


def test_scoring_matches_the_evaluated_model(client: TestClient, bundle: ModelBundle) -> None:
    import numpy as np

    body = client.post("/v1/score", json=GOOD).json()
    expected = bundle.scores(np.zeros((1, 8)))[0]
    assert list(body["scores"].values()) == pytest.approx(expected.tolist(), abs=1e-4)
    assert body["decision"] in {"approve", "block", "review"}


def test_missing_values_are_accepted(client: TestClient) -> None:
    assert client.post("/v1/score", json={"features": [None] * 8}).status_code == 200


@pytest.mark.parametrize(
    "body",
    [
        '{"features": []}',
        '{"features": [1, 2]}',
        '{"features": ["1", 0, 0, 0, 0, 0, 0, 0]}',
        '{"features": [1e300, 0, 0, 0, 0, 0, 0, 0]}',
        '{"features": [NaN, 0, 0, 0, 0, 0, 0, 0]}',
        '{"features": [0, 0, 0, 0, 0, 0, 0, 0], "admin": true}',
        "not json",
        "",
    ],
)
def test_bad_input_is_refused(client: TestClient, body: str) -> None:
    headers = {"content-type": "application/json"}
    assert_error(client.post("/v1/score", content=body, headers=headers), 422, "invalid_input")


def test_large_requests_are_refused_without_a_length_header(client: TestClient) -> None:
    chunks = (b"x" * 10_000 for _ in range(MAX_BODY_BYTES // 10_000 + 2))
    assert_error(client.post("/v1/score", content=chunks), 413, "too_large")


def test_unknown_pages_and_methods(client: TestClient) -> None:
    assert_error(client.get("/nothing"), 404, "not_found")
    assert_error(client.get("/v1/score"), 405, "not_allowed")


def test_a_failed_model_sends_the_case_to_a_person(bundle: ModelBundle) -> None:
    arrays = {name: value for name, value in bundle.arrays.items() if name != "linear_w"}
    broken = create_app(ModelBundle(arrays, bundle.policy), "b" * 64)
    body = TestClient(broken).post("/v1/score", json=GOOD).json()
    assert body["decision"] == "review"
    assert body["scores"]["logistic"] is None


def test_internal_details_are_not_shown(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def explode(*_: object) -> None:
        raise RuntimeError("private detail")

    monkeypatch.setattr(ModelBundle, "scores", explode)
    response = client.post("/v1/score", json=GOOD)
    assert_error(response, 500, "internal_error")
    assert "private detail" not in response.text


def test_startup_needs_settings_and_the_right_files(
    trained: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    folder, fingerprint = trained
    monkeypatch.delenv("DISSENTGATE_BUNDLE_HASH", raising=False)
    with pytest.raises(RuntimeError, match="DISSENTGATE_BUNDLE_HASH is not set"):
        create_app()
    monkeypatch.setenv("DISSENTGATE_BUNDLE_DIR", str(folder))
    monkeypatch.setenv("DISSENTGATE_BUNDLE_HASH", "0" * 64)
    with pytest.raises(BundleError):
        create_app()
    monkeypatch.setenv("DISSENTGATE_BUNDLE_HASH", fingerprint)
    assert TestClient(create_app()).get("/health").json()["status"] == "ok"
