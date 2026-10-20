"""HW1 tests for the endpoints + the pure budget decide()."""

import pytest
from fastapi.testclient import TestClient

from app import _usage_log, app
from decide import decide

client = TestClient(app)

MODEL = "google/gemini-3.8-flash"


@pytest.fixture(autouse=True)
def clear_log():
    """Each test starts from an empty log; assert relative to it."""
    _usage_log._lines.clear()
    yield


def _post_call(prompt="test prompt for usage log"):
    return client.post("/api/v1/calls", json={"prompt": prompt})


# ---------- POST /api/v1/calls (AC1) ----------

def test_call_returns_200_and_record():
    r = _post_call("one cold prompt so counts start stable")
    assert r.status_code == 200
    body = r.json()
    for field in ("model", "tokens_in", "tokens_out", "cost_usd", "latency_ms"):
        assert field in body
    assert body["model"] == MODEL
    assert body["tokens_in"] >= 1
    assert body["latency_ms"] >= 0.0


# ---------- GET /api/v1/usage (AC2) ----------

def test_usage_aggregates_matches_sum_of_calls():
    n_added = 3
    for i in range(n_added):
        assert _post_call(f"aggregate case {i}").status_code == 200
    r = client.get("/api/v1/usage")
    assert r.status_code == 200
    body = r.json()
    (m,) = [m for m in body["models"] if m["model"] == MODEL]
    assert m["calls"] == n_added
    assert body["total"]["calls"] == sum(m["calls"] for m in body["models"])
    assert body["total"]["cost_usd"] == pytest.approx(
        sum(m["cost_usd"] for m in body["models"]), abs=1e-6
    )
    assert body["total"]["tokens_out"] == sum(m["tokens_out"] for m in body["models"])


def test_usage_empty_store_returns_zeros_shape_not_error():
    r = client.get("/api/v1/usage")
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"models", "total"}
    assert body["models"] == []
    assert body["total"]["calls"] == 0 and body["total"]["cost_usd"] == 0


# ---------- GET /api/v1/usage/health (AC3) ----------

def test_health_allow_below_80pct():
    _post_call("budget allow case")
    r = client.get("/api/v1/usage/health", params={"budget_usd": 1_000_000.0})
    assert r.status_code == 200
    body = r.json()
    assert body["value"] == "allow"
    for field in ("value", "evidence", "confidence", "budget_usd"):
        assert field in body


def test_health_block_over_100pct():
    _post_call("budget block case")  # one call is way over 0.000001
    r = client.get("/api/v1/usage/health", params={"budget_usd": 0.000001})
    assert r.status_code == 200
    assert r.json()["value"] == "block"


def test_health_nonpositive_budget_is_422_shape():
    r = client.get("/api/v1/usage/health", params={"budget_usd": 0})
    assert r.status_code == 422
    body = r.json()
    assert "error" in body and "field" in body


# ---------- 422 shapes (AC4) ----------

def test_blank_prompt_is_422_with_field():
    r = client.post("/api/v1/calls", json={"prompt": "   "})
    assert r.status_code == 422
    body = r.json()
    assert body["field"] == "prompt"
    assert "error" in body


def test_unknown_model_is_422_with_field():
    r = client.post("/api/v1/calls", json={"prompt": "hi", "model": "nope/model"})
    assert r.status_code == 422
    body = r.json()
    assert body["field"] == "model"
    assert "unknown model" in body["error"]


def test_missing_body_is_422_shape():
    r = client.post("/api/v1/calls", json={})
    assert r.status_code == 422
    body = r.json()
    assert "error" in body and "field" in body


# ---------- pure decide() ----------

def test_decide_transitions():
    assert decide(0.0, 10.0)["value"] == "allow"
    assert decide(7.99, 10.0)["value"] == "allow"
    assert decide(8.0, 10.0)["value"] == "warn"
    assert decide(10.0, 10.0)["value"] == "warn"
    assert decide(10.01, 10.0)["value"] == "block"


def test_decide_evidence_carries_numbers():
    body = decide(8.0, 10.0)
    assert body["evidence"]["ratio"] == 0.8
    assert body["evidence"]["cost_so_far_usd"] == 8.0
    assert body["confidence"] == "high"


def test_decide_is_pure():
    assert decide(5.0, 10.0) == decide(5.0, 10.0)
