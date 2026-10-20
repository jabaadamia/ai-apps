from datetime import datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from hw1.PhkhakadzeJumber.src.app import STORE, app

client = TestClient(app)

VALID = {
    "display_name": "Test User",
    "level": "junior",
    "target_role": "backend",
    "focus_areas": ["algorithms"],
    "years_experience": 1,
}


@pytest.fixture(autouse=True)
def _clean_store():  # type: ignore[no-untyped-def]
    STORE.clear()
    yield
    STORE.clear()


def test_create_and_get_roundtrip() -> None:
    created = client.post("/api/v1/users", json=VALID)
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["display_name"] == "Test User"
    assert body["level"] == "junior"
    assert body["focus_areas"] == ["algorithms"]
    assert body["years_experience"] == 1
    assert body["id"]

    fetched = client.get(f"/api/v1/users/{body['id']}")
    assert fetched.status_code == 200, fetched.text
    assert fetched.json() == body


def test_created_at_has_offset() -> None:
    created = client.post("/api/v1/users", json=VALID)
    assert created.status_code == 201
    parsed = datetime.fromisoformat(created.json()["created_at"])
    assert parsed.tzinfo is not None


@pytest.mark.parametrize(
    "patch",
    [
        {"level": "expert"},
        {"display_name": "   "},
        {"focus_areas": []},
        {"focus_areas": ["  "]},
        {"years_experience": -1},
        {"years_experience": 51},
        {"target_role": ""},
    ],
)
def test_create_rejects_bad_input(patch: dict) -> None:
    payload = {**VALID, **patch}
    resp = client.post("/api/v1/users", json=payload)
    assert resp.status_code == 422, resp.text
    body = resp.json()
    assert set(body.keys()) == {"error", "field"}


def test_get_unknown_returns_404() -> None:
    resp = client.get(f"/api/v1/users/{uuid4()}")
    assert resp.status_code == 404
    assert resp.json() == {"error": "not found", "field": "id"}


def test_get_malformed_returns_422() -> None:
    resp = client.get("/api/v1/users/not-a-uuid")
    assert resp.status_code == 422
    body = resp.json()
    assert set(body.keys()) == {"error", "field"}
    assert body["field"] == "id"
