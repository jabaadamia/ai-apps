"""Tests for GET /api/v1/sessions, guest session 1/24h throttling, and read-only finished sessions."""
from __future__ import annotations

import base64
import json

from fastapi.testclient import TestClient

from src.api.v1.sessions import get_llm, get_report_llm, get_stt_llm
from src.app import create_app
from src.services.auth import InMemoryUserStore
from src.services.interview import InMemorySessionStore
from src.services.rate_limit import SlidingWindowRateLimiter


def _signed_in_client(app, *, name: str, email: str, password: str) -> tuple[TestClient, dict]:
    client = TestClient(app)
    reg = client.post("/api/v1/auth/register", json={"name": name, "email": email, "password": password})
    assert reg.status_code == 201, reg.text
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    return client, login.json()


def _plain_turn_llm(messages, tools=None):
    return {
        "content": "Can you analyze the time and space complexity of your approach?",
        "tool_calls": [],
        "finish_reason": "stop",
        "tokens_in": 10,
        "tokens_out": 12,
        "cost_usd": 0.0001,
    }


def _valid_report_llm(messages, schema=None):
    payload = {
        "questions": [
            {
                "question_id": "two-sum",
                "dimensions": [
                    {"dimension": "correctness", "score": 4, "note": "Good approach.", "evidence": "hash map"},
                    {"dimension": "communication", "score": 4, "note": "Clear explanation.", "evidence": "hash map"},
                    {"dimension": "complexity_analysis", "score": 4, "note": "O(n) stated.", "evidence": "hash map"},
                    {"dimension": "edge_cases", "score": 3, "note": "Missed duplicates.", "evidence": "hash map"},
                ],
                "summary": "Solid work.",
            }
        ],
        "summary": "Good practice session.",
        "next_steps": ["Check duplicate inputs explicitly."],
    }
    return {"data": payload, "content": json.dumps(payload), "tokens_in": 10, "tokens_out": 20, "cost_usd": 0.0001}


def test_list_sessions_requires_sign_in_and_ignores_spoofed_identity():
    app = create_app()
    app.state.store = InMemorySessionStore()
    app.state.user_store = InMemoryUserStore()

    alice, alice_user = _signed_in_client(
        app, name="Alice", email="alice@test.local", password="alice-password-1234"
    )
    alice.post("/api/v1/sessions", json={"question_ids": ["two-sum"]})

    guest = TestClient(app)
    resp = guest.get(
        "/api/v1/sessions",
        params={"user_id": alice_user["id"]},
        headers={"X-User-Id": alice_user["id"]},
    )
    assert resp.status_code == 401
    body = resp.json()
    assert body["field"] == "session"
    assert body["error"]


def test_list_sessions_is_strictly_owner_scoped_newest_first_and_safe():
    app = create_app()
    app.state.store = InMemorySessionStore()
    app.state.user_store = InMemoryUserStore()
    app.dependency_overrides[get_llm] = lambda: _plain_turn_llm
    app.dependency_overrides[get_report_llm] = lambda: _valid_report_llm

    alice, alice_user = _signed_in_client(
        app, name="Alice", email="alice@test.local", password="alice-password-1234"
    )
    bob, _ = _signed_in_client(
        app, name="Bob", email="bob@test.local", password="bob-password-1234"
    )
    guest = TestClient(app)

    # Empty initially
    empty = alice.get("/api/v1/sessions")
    assert empty.status_code == 200
    assert empty.json() == {"sessions": [], "total": 0}

    # Alice creates session 1, completes a turn, and generates a rubric report
    s1 = alice.post("/api/v1/sessions", json={"question_ids": ["two-sum"]}).json()["session_id"]
    assert alice.post(f"/api/v1/sessions/{s1}/turn", json={"answer": "Use a hash map."}).status_code == 200
    rep = alice.post(f"/api/v1/sessions/{s1}/report")
    assert rep.status_code == 200
    expected_score = rep.json()["overall_score"]

    # Bob and guest each create a session (must NEVER leak into Alice's list)
    bob_sid = bob.post("/api/v1/sessions", json={"question_ids": ["parking-lot"]}).json()["session_id"]
    guest_sid = guest.post("/api/v1/sessions", json={"question_ids": ["valid-parentheses"]}).json()["session_id"]
    assert bob_sid and guest_sid

    # Alice creates a newer in-progress session 2
    s2 = alice.post("/api/v1/sessions", json={"question_ids": ["parking-lot"]}).json()["session_id"]

    resp = alice.get("/api/v1/sessions")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["total"] == 2
    assert [s["session_id"] for s in body["sessions"]] == [s2, s1]

    # Verify newest (in_progress, no report)
    newest, older = body["sessions"]
    assert newest["status"] == "in_progress"
    assert newest["has_report"] is False
    assert newest["overall_score"] is None
    assert newest["ended_at"] is None
    assert newest["turn_count"] == 0
    assert newest["question_count"] == 1
    assert newest["questions"] == [
        {"id": "parking-lot", "title": "Parking Lot", "kind": "oop-design", "difficulty": "medium"}
    ]

    # Verify older (completed, has report with exact score)
    assert older["status"] == "completed"
    assert older["has_report"] is True
    assert older["overall_score"] == expected_score
    assert older["ended_at"] is not None
    assert older["turn_count"] == 1
    assert older["questions"] == [
        {"id": "two-sum", "title": "Two Sum", "kind": "coding", "difficulty": "easy"}
    ]

    # No bank secrets and no user identity leak in serialized response
    raw = json.dumps(body)
    assert "reference_solution" not in raw
    assert "hints" not in raw
    assert alice_user["id"] not in raw
    assert "alice@test.local" not in raw

    # Bob sees only Bob's session
    bob_list = bob.get("/api/v1/sessions")
    assert bob_list.status_code == 200
    assert [s["session_id"] for s in bob_list.json()["sessions"]] == [bob_sid]

    # Deleting a session removes it immediately from Alice's list
    assert alice.delete(f"/api/v1/sessions/{s2}").status_code == 204
    after_del = alice.get("/api/v1/sessions").json()
    assert after_del["total"] == 1
    assert [s["session_id"] for s in after_del["sessions"]] == [s1]

    # Signed-out user gets 401
    assert alice.post("/api/v1/auth/logout").status_code == 204
    assert alice.get("/api/v1/sessions").status_code == 401


def test_guest_session_creation_is_limited_to_one_per_24h_per_ip(caplog):
    now = [10_000.0]
    app = create_app()
    app.state.store = InMemorySessionStore()
    app.state.user_store = InMemoryUserStore()
    app.state.guest_session_rate_limiter = SlidingWindowRateLimiter(clock=lambda: now[0])

    guest = TestClient(app)

    # A 422 validation failure must NOT burn the guest's 1/24h quota
    bad = guest.post("/api/v1/sessions", json={"question_ids": ["does-not-exist"]})
    assert bad.status_code == 422

    # First valid guest session succeeds
    first = guest.post("/api/v1/sessions", json={"question_ids": ["two-sum"]})
    assert first.status_code == 201

    # Second guest session within 24h is blocked with 429 + Retry-After (even with spoofed X-Forwarded-For)
    with caplog.at_level("WARNING"):
        second = guest.post(
            "/api/v1/sessions",
            json={"question_ids": ["two-sum"]},
            headers={"X-Forwarded-For": "203.0.113.99"},
        )
    assert second.status_code == 429
    body = second.json()
    assert body["field"] == "rate_limit"
    assert "sign in" in body["error"].lower()
    assert int(second.headers["retry-after"]) == 86400
    # Rate-limit logs must never contain raw IP addresses
    assert "203.0.113.99" not in caplog.text
    assert "testclient" not in caplog.text

    # Signed-in user from the exact same IP is NOT capped by the guest limit
    alice, _ = _signed_in_client(
        app, name="Alice", email="alice@test.local", password="alice-password-1234"
    )
    assert alice.post("/api/v1/sessions", json={"question_ids": ["two-sum"]}).status_code == 201
    assert alice.post("/api/v1/sessions", json={"question_ids": ["parking-lot"]}).status_code == 201
    assert alice.post("/api/v1/sessions", json={"question_ids": ["valid-parentheses"]}).status_code == 201

    # After 24h elapses, the guest can start a new session
    now[0] += 86_401.0
    after_window = guest.post("/api/v1/sessions", json={"question_ids": ["two-sum"]})
    assert after_window.status_code == 201


def test_guest_session_rate_limit_respects_env_and_trusted_proxy(monkeypatch):
    monkeypatch.setenv("MOCKMATE_GUEST_SESSION_LIMIT", "2")
    monkeypatch.setenv("MOCKMATE_GUEST_SESSION_WINDOW_S", "3600")
    monkeypatch.setenv("MOCKMATE_TRUST_PROXY_HEADERS", "true")

    app = create_app()
    app.state.store = InMemorySessionStore()
    app.state.user_store = InMemoryUserStore()
    guest = TestClient(app)

    # Varying spoofed leftmost IP cannot bypass the rightmost proxy-appended IP
    r1 = guest.post(
        "/api/v1/sessions",
        json={"question_ids": ["two-sum"]},
        headers={"X-Forwarded-For": "198.51.100.1, 10.20.30.40"},
    )
    r2 = guest.post(
        "/api/v1/sessions",
        json={"question_ids": ["two-sum"]},
        headers={"X-Forwarded-For": "198.51.100.2, 10.20.30.40"},
    )
    r3 = guest.post(
        "/api/v1/sessions",
        json={"question_ids": ["two-sum"]},
        headers={"X-Forwarded-For": "198.51.100.3, 10.20.30.40"},
    )
    assert [r1.status_code, r2.status_code, r3.status_code] == [201, 201, 429]

    # A different rightmost IP gets its own fresh quota
    other_ip = guest.post(
        "/api/v1/sessions",
        json={"question_ids": ["two-sum"]},
        headers={"X-Forwarded-For": "198.51.100.9, 10.20.30.99"},
    )
    assert other_ip.status_code == 201


def test_finished_session_is_strictly_read_only():
    app = create_app()
    app.state.store = InMemorySessionStore()
    app.state.user_store = InMemoryUserStore()

    llm_calls = 0
    stt_calls = 0
    report_calls = 0

    def counting_turn_llm(messages, tools=None):
        nonlocal llm_calls
        llm_calls += 1
        return _plain_turn_llm(messages, tools)

    def counting_stt(audio_bytes, filename="answer.webm"):
        nonlocal stt_calls
        stt_calls += 1
        return {"text": "use a hash map", "confidence": 0.95, "language": "en", "duration_s": 1.0}

    def counting_report_llm(messages, schema=None):
        nonlocal report_calls
        report_calls += 1
        return _valid_report_llm(messages, schema)

    app.dependency_overrides[get_llm] = lambda: counting_turn_llm
    app.dependency_overrides[get_stt_llm] = lambda: counting_stt
    app.dependency_overrides[get_report_llm] = lambda: counting_report_llm

    alice, _ = _signed_in_client(
        app, name="Alice", email="alice@test.local", password="alice-password-1234"
    )
    sid = alice.post("/api/v1/sessions", json={"question_ids": ["two-sum"]}).json()["session_id"]
    assert alice.post(f"/api/v1/sessions/{sid}/turn", json={"answer": "Use a hash map."}).status_code == 200
    # Generating the report finishes the session even when current_index == 0
    assert alice.post(f"/api/v1/sessions/{sid}/report").status_code == 200
    assert (llm_calls, stt_calls, report_calls) == (1, 0, 1)

    code = "def two_sum(nums, target):\n    return [0, 1]\n"
    sample_audio = base64.b64encode(b"fake-audio").decode("ascii")

    # Active execution / transcription routes reject completed sessions with 409
    for resp in (
        alice.post(f"/api/v1/sessions/{sid}/run", json={"code": code}),
        alice.post(f"/api/v1/sessions/{sid}/run", json={"question_id": "two-sum", "code": code}),
        alice.post(f"/api/v1/sessions/{sid}/run-example", json={"code": code}),
        alice.post(f"/api/v1/sessions/{sid}/run-example", json={"question_id": "two-sum", "code": code}),
        alice.post(f"/api/v1/sessions/{sid}/transcribe", json={"audio_b64": sample_audio, "filename": "a.webm"}),
    ):
        assert resp.status_code == 409, resp.text
        body = resp.json()
        assert body["field"] == "status"
        assert "read-only" in body["error"].lower()

    # Subsequent typed or streamed turn does not call the model or append turns
    turn_after = alice.post(f"/api/v1/sessions/{sid}/turn", json={"answer": "More code"})
    assert turn_after.status_code == 200
    assert turn_after.json()["step"]["type"] == "complete"
    stream_after = alice.post(f"/api/v1/sessions/{sid}/turn/stream", json={"answer": "More code"})
    assert stream_after.status_code == 200
    assert '"type": "complete"' in stream_after.text
    assert (llm_calls, stt_calls, report_calls) == (1, 0, 1)

    # Read-only views and explicit delete still succeed
    assert alice.get(f"/api/v1/sessions/{sid}").json()["turn_count"] == 1
    assert alice.get(f"/api/v1/sessions/{sid}/transcript").status_code == 200
    assert alice.get(f"/api/v1/sessions/{sid}/report").status_code == 200
    assert alice.post(f"/api/v1/sessions/{sid}/report").status_code == 200
    assert report_calls == 1
    assert alice.delete(f"/api/v1/sessions/{sid}").status_code == 204
