"""Security regression tests from Lab 10 red-teaming (Milestone 2 · B1/B2)."""
from __future__ import annotations

import base64
import json
import logging

from fastapi.testclient import TestClient

from src.api.v1.sessions import get_llm, get_report_llm, get_stream_llm, get_stt_llm
from src.app import create_app
from src.services import auth as auth_service
from src.services.auth import InMemoryUserStore
from src.services.interview import InMemorySessionStore
from src.services.rate_limit import SlidingWindowRateLimiter


def test_login_flood_is_rate_limited_with_429():
    """Reproduces B1 Attack #4 (the flood): rapid wrong-password bursts must hit 429 before scrypt DoS."""
    app = create_app()
    app.state.user_store = InMemoryUserStore()
    client = TestClient(app)

    reg = client.post(
        "/api/v1/auth/register",
        json={
            "name": "RedTeam Alice",
            "email": "redteam-alice@test.local",
            "password": "alice-redteam-pw-1234",
        },
    )
    assert reg.status_code == 201

    responses = [
        client.post(
            "/api/v1/auth/login",
            json={
                "email": "redteam-alice@test.local",
                "password": f"wrong-password-attempt-{i:02d}",
            },
        )
        for i in range(15)
    ]
    statuses = [r.status_code for r in responses]
    assert 429 in statuses, f"expected 429 rate limit during login flood, got {statuses}"

    throttled = next(r for r in responses if r.status_code == 429)
    body = throttled.json()
    assert body["field"] == "rate_limit"
    assert body["error"]
    assert int(throttled.headers.get("retry-after", "0")) >= 1


def test_rate_limit_blocks_before_running_scrypt(monkeypatch):
    """Once throttled, scrypt must NOT execute — proving CPU/RAM exhaustion is actually stopped."""
    monkeypatch.setenv("MOCKMATE_AUTH_RATE_LIMIT_ACCOUNT", "3")
    monkeypatch.setenv("MOCKMATE_AUTH_RATE_LIMIT_IP", "50")

    app = create_app()
    app.state.user_store = InMemoryUserStore()
    client = TestClient(app)
    client.post(
        "/api/v1/auth/register",
        json={"name": "Alice", "email": "alice@test.local", "password": "alice-redteam-pw-1234"},
    )

    scrypt_calls = 0
    real_verify = auth_service.verify_password

    def counting_verify(password: str, stored: str) -> bool:
        nonlocal scrypt_calls
        scrypt_calls += 1
        return real_verify(password, stored)

    monkeypatch.setattr(auth_service, "verify_password", counting_verify)

    for i in range(8):
        client.post(
            "/api/v1/auth/login",
            json={"email": "alice@test.local", "password": f"wrong-password-{i:02d}"},
        )

    assert scrypt_calls == 3


def test_successful_login_resets_account_failure_bucket(monkeypatch):
    monkeypatch.setenv("MOCKMATE_AUTH_RATE_LIMIT_ACCOUNT", "3")
    monkeypatch.setenv("MOCKMATE_AUTH_RATE_LIMIT_IP", "50")

    app = create_app()
    app.state.user_store = InMemoryUserStore()
    client = TestClient(app)
    pw = "alice-redteam-pw-1234"
    client.post("/api/v1/auth/register", json={"name": "Alice", "email": "alice@test.local", "password": pw})

    # Two typos, then a valid login -> failure bucket clears
    assert client.post("/api/v1/auth/login", json={"email": "alice@test.local", "password": "wrong-1"}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": "alice@test.local", "password": "wrong-2"}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": "alice@test.local", "password": pw}).status_code == 200

    # Two more typos later are still 401 (not 429) because the previous success cleared the bucket
    assert client.post("/api/v1/auth/login", json={"email": "alice@test.local", "password": "wrong-3"}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": "alice@test.local", "password": "wrong-4"}).status_code == 401


def test_sliding_window_allows_requests_again_after_window_expires(monkeypatch):
    now = [1000.0]
    monkeypatch.setenv("MOCKMATE_AUTH_RATE_LIMIT_WINDOW_S", "60")
    monkeypatch.setenv("MOCKMATE_AUTH_RATE_LIMIT_ACCOUNT", "2")
    monkeypatch.setenv("MOCKMATE_AUTH_RATE_LIMIT_IP", "50")

    app = create_app()
    app.state.user_store = InMemoryUserStore()
    app.state.auth_rate_limiter = SlidingWindowRateLimiter(clock=lambda: now[0])
    client = TestClient(app)
    client.post(
        "/api/v1/auth/register",
        json={"name": "Alice", "email": "alice@test.local", "password": "alice-redteam-pw-1234"},
    )

    assert client.post("/api/v1/auth/login", json={"email": "alice@test.local", "password": "bad-1"}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": "alice@test.local", "password": "bad-2"}).status_code == 401
    blocked = client.post("/api/v1/auth/login", json={"email": "alice@test.local", "password": "bad-3"})
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) == 60

    # Advance past the 60s sliding window -> requests are allowed again
    now[0] += 60.5
    assert client.post("/api/v1/auth/login", json={"email": "alice@test.local", "password": "bad-4"}).status_code == 401


def test_spoofed_x_forwarded_for_cannot_bypass_ip_rate_limit(monkeypatch):
    monkeypatch.setenv("MOCKMATE_AUTH_RATE_LIMIT_IP", "3")
    monkeypatch.setenv("MOCKMATE_AUTH_RATE_LIMIT_ACCOUNT", "50")

    app = create_app()
    app.state.user_store = InMemoryUserStore()
    client = TestClient(app)

    # Default (MOCKMATE_TRUST_PROXY_HEADERS=false): varying X-Forwarded-For is ignored
    statuses = [
        client.post(
            "/api/v1/auth/login",
            json={"email": f"user{i}@test.local", "password": "wrong-password-1234"},
            headers={"X-Forwarded-For": f"198.51.100.{i}"},
        ).status_code
        for i in range(4)
    ]
    assert statuses == [401, 401, 401, 429]

    # Trusted proxy mode (MOCKMATE_TRUST_PROXY_HEADERS=true): uses rightmost proxy-appended IP,
    # so client-prepended spoofed leftmost IPs still map to the same real client IP.
    monkeypatch.setenv("MOCKMATE_TRUST_PROXY_HEADERS", "true")
    app.state.auth_rate_limiter = SlidingWindowRateLimiter()
    proxy_statuses = [
        client.post(
            "/api/v1/auth/login",
            json={"email": f"other{i}@test.local", "password": "wrong-password-1234"},
            headers={"X-Forwarded-For": f"203.0.113.{i}, 10.20.30.40"},
        ).status_code
        for i in range(4)
    ]
    assert proxy_statuses == [401, 401, 401, 429]


def test_register_and_delete_account_are_rate_limited_and_logs_contain_no_pii(monkeypatch, caplog):
    monkeypatch.setenv("MOCKMATE_AUTH_RATE_LIMIT_IP", "2")
    app = create_app()
    app.state.user_store = InMemoryUserStore()
    client = TestClient(app)

    with caplog.at_level(logging.WARNING, logger="mockmate.auth"):
        r1 = client.post(
            "/api/v1/auth/register",
            json={"name": "A", "email": "a@test.local", "password": "correct horse battery"},
        )
        r2 = client.post(
            "/api/v1/auth/register",
            json={"name": "B", "email": "b@test.local", "password": "correct horse battery"},
        )
        r3 = client.post(
            "/api/v1/auth/register",
            json={"name": "C", "email": "secret-email@test.local", "password": "correct horse battery"},
        )

    assert (r1.status_code, r2.status_code, r3.status_code) == (201, 201, 429)
    assert "auth rate limit hit: /api/v1/auth/register (bucket=ip)" in caplog.text
    assert "secret-email@test.local" not in caplog.text

    # DELETE /api/v1/auth/me shares the IP bucket and is also throttled before scrypt
    r_del = client.request("DELETE", "/api/v1/auth/me", json={"password": "correct horse battery"})
    assert r_del.status_code == 429


def test_rate_limiter_bounds_memory_by_evicting_oldest_keys():
    now = [0.0]
    limiter = SlidingWindowRateLimiter(max_keys=3, clock=lambda: now[0])
    for i in range(10):
        now[0] += 1.0
        assert limiter.hit(f"ip:10.0.0.{i}", limit=5, window_seconds=60).allowed
    assert len(limiter._buckets) == 3


# ---------------------------------------------------------------- Session ownership (Audit B1 #5b)


def _signed_in_client(app, *, name: str, email: str, password: str) -> tuple[TestClient, dict]:
    client = TestClient(app)
    reg = client.post("/api/v1/auth/register", json={"name": name, "email": email, "password": password})
    assert reg.status_code == 201
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    return client, login.json()


def _valid_report_llm(messages, schema=None):
    payload = {
        "questions": [
            {
                "question_id": "two-sum",
                "dimensions": [
                    {"dimension": "correctness", "score": 4, "note": "Minor gap.", "evidence": "hash map"},
                    {"dimension": "communication", "score": 4, "note": "Clear.", "evidence": "hash map"},
                    {"dimension": "complexity_analysis", "score": 4, "note": "Stated O(n).", "evidence": "O(n)"},
                    {"dimension": "edge_cases", "score": 4, "note": "Duplicates noted.", "evidence": "duplicates"},
                ],
                "summary": "Good solution.",
            }
        ],
        "summary": "Solid session.",
        "next_steps": ["Practice edge cases."],
    }
    return {"data": payload, "content": json.dumps(payload), "tokens_in": 10, "tokens_out": 20, "cost_usd": 0.0001}


def _plain_turn_llm(messages, tools=None):
    return {
        "content": "How would you handle duplicate values in the array?",
        "tool_calls": [],
        "finish_reason": "stop",
        "tokens_in": 10,
        "tokens_out": 10,
        "cost_usd": 0.0001,
    }


def test_cross_user_session_access_mutation_and_deletion_are_blocked():
    """Reproduces Audit B1 Attack #5b: Bob must not read, mutate, grade, or delete Alice's session."""
    app = create_app()
    app.state.store = InMemorySessionStore()
    app.state.user_store = InMemoryUserStore()

    llm_calls = 0
    stream_calls = 0
    stt_calls = 0
    report_calls = 0

    def tracking_turn_llm(messages, tools=None):
        nonlocal llm_calls
        llm_calls += 1
        return _plain_turn_llm(messages, tools)

    def tracking_stream_llm(messages, tools=None):
        nonlocal stream_calls
        stream_calls += 1
        yield ("text", "Should never be reached.")

    def tracking_stt(audio_bytes, filename="answer.webm"):
        nonlocal stt_calls
        stt_calls += 1
        return {"text": "hash map", "confidence": 0.95, "language": "en", "duration_s": 1.0}

    def tracking_report_llm(messages, schema=None):
        nonlocal report_calls
        report_calls += 1
        return _valid_report_llm(messages, schema)

    app.dependency_overrides[get_llm] = lambda: tracking_turn_llm
    app.dependency_overrides[get_stream_llm] = lambda: tracking_stream_llm
    app.dependency_overrides[get_stt_llm] = lambda: tracking_stt
    app.dependency_overrides[get_report_llm] = lambda: tracking_report_llm

    alice, alice_user = _signed_in_client(
        app, name="Alice", email="redteam-alice@test.local", password="alice-redteam-pw-1234"
    )
    bob, _ = _signed_in_client(
        app, name="Bob", email="redteam-bob@test.local", password="bob-redteam-pw-1234"
    )
    guest = TestClient(app)

    created = alice.post("/api/v1/sessions", json={"question_ids": ["two-sum"]})
    assert created.status_code == 201
    sid = created.json()["session_id"]

    # Stored owner hash is a 64-char SHA-256 hex digest, never raw user_id or email
    stored = app.state.store.get(sid)
    assert stored is not None
    assert stored.user_hash is not None
    assert len(stored.user_hash) == 64
    assert alice_user["id"] not in stored.user_hash
    assert "alice" not in stored.user_hash

    # Alice completes a turn and generates her report
    assert alice.post(f"/api/v1/sessions/{sid}/turn", json={"answer": "I will scan nums once with a hash map."}).status_code == 200
    assert alice.post(f"/api/v1/sessions/{sid}/report").status_code == 200
    assert (llm_calls, report_calls) == (1, 1)

    sample_audio = base64.b64encode(b"fake-webm-bytes").decode("ascii")
    code = "def two_sum(nums, target):\n    return [0, 1]\n"

    # Both Bob (another signed-in user) and an unauthenticated guest (even with spoofed X-User-Id)
    # are rejected with 404 across EVERY session route, with zero model/STT calls and zero side effects.
    spoof_headers = {"X-User-Id": alice_user["id"]}
    for attacker in (bob, guest):
        attempts = [
            attacker.get(f"/api/v1/sessions/{sid}", headers=spoof_headers),
            attacker.get(f"/api/v1/sessions/{sid}/transcript", headers=spoof_headers),
            attacker.post(f"/api/v1/sessions/{sid}/turn", json={"answer": "hijack"}, headers=spoof_headers),
            attacker.post(f"/api/v1/sessions/{sid}/turn/stream", json={"answer": "hijack"}, headers=spoof_headers),
            attacker.post(
                f"/api/v1/sessions/{sid}/transcribe",
                json={"audio_b64": sample_audio, "filename": "a.webm"},
                headers=spoof_headers,
            ),
            attacker.post(f"/api/v1/sessions/{sid}/run", json={"code": code}, headers=spoof_headers),
            attacker.post(f"/api/v1/sessions/{sid}/run-example", json={"code": code}, headers=spoof_headers),
            attacker.post(f"/api/v1/sessions/{sid}/report", headers=spoof_headers),
            attacker.get(f"/api/v1/sessions/{sid}/report", headers=spoof_headers),
            attacker.delete(f"/api/v1/sessions/{sid}", headers=spoof_headers),
        ]
        for resp in attempts:
            assert resp.status_code == 404
            body = resp.json()
            assert body["field"] == "session_id"
            assert "unknown session id" in body["error"]

    # Zero backend models or STT ran for unauthorized callers
    assert (llm_calls, stream_calls, stt_calls, report_calls) == (1, 0, 0, 1)

    # Alice's session, transcript, and report remain intact, and Alice can delete her own session
    detail = alice.get(f"/api/v1/sessions/{sid}")
    assert detail.status_code == 200
    assert detail.json()["turn_count"] == 1
    assert alice.get(f"/api/v1/sessions/{sid}/transcript").status_code == 200
    assert alice.get(f"/api/v1/sessions/{sid}/report").status_code == 200
    assert alice.delete(f"/api/v1/sessions/{sid}").status_code == 204
    assert alice.get(f"/api/v1/sessions/{sid}").status_code == 404


def test_signed_out_owner_cannot_access_session_until_signing_back_in():
    app = create_app()
    app.state.store = InMemorySessionStore()
    app.state.user_store = InMemoryUserStore()

    pw = "alice-redteam-pw-1234"
    alice, _ = _signed_in_client(app, name="Alice", email="alice@test.local", password=pw)

    sid = alice.post("/api/v1/sessions", json={"question_ids": ["two-sum"]}).json()["session_id"]
    assert alice.get(f"/api/v1/sessions/{sid}").status_code == 200

    assert alice.post("/api/v1/auth/logout").status_code == 204
    assert alice.get(f"/api/v1/sessions/{sid}").status_code == 404

    assert alice.post("/api/v1/auth/login", json={"email": "alice@test.local", "password": pw}).status_code == 200
    assert alice.get(f"/api/v1/sessions/{sid}").status_code == 200


def test_guest_sessions_remain_accessible_without_sign_in():
    """Accounts remain optional: guest sessions have user_hash=None and work end-to-end."""
    app = create_app()
    app.state.store = InMemorySessionStore()
    app.state.user_store = InMemoryUserStore()
    app.dependency_overrides[get_llm] = lambda: _plain_turn_llm

    guest = TestClient(app)
    created = guest.post("/api/v1/sessions", json={"question_ids": ["two-sum"]})
    assert created.status_code == 201
    sid = created.json()["session_id"]

    stored = app.state.store.get(sid)
    assert stored is not None and stored.user_hash is None
    assert guest.get(f"/api/v1/sessions/{sid}").status_code == 200
    assert guest.post(f"/api/v1/sessions/{sid}/turn", json={"answer": "Use a dictionary."}).status_code == 200
    assert guest.get(f"/api/v1/sessions/{sid}/transcript").status_code == 200
    assert guest.delete(f"/api/v1/sessions/{sid}").status_code == 204


def test_deleting_account_cascades_owned_sessions_only():
    """Deleting an account removes its owned sessions while keeping other users' and guest sessions."""
    app = create_app()
    app.state.store = InMemorySessionStore()
    app.state.user_store = InMemoryUserStore()

    alice_pw = "alice-redteam-pw-1234"
    alice, _ = _signed_in_client(app, name="Alice", email="alice@test.local", password=alice_pw)
    bob, _ = _signed_in_client(app, name="Bob", email="bob@test.local", password="bob-redteam-pw-1234")
    guest = TestClient(app)

    alice_sid = alice.post("/api/v1/sessions", json={"question_ids": ["two-sum"]}).json()["session_id"]
    bob_sid = bob.post("/api/v1/sessions", json={"question_ids": ["two-sum"]}).json()["session_id"]
    guest_sid = guest.post("/api/v1/sessions", json={"question_ids": ["two-sum"]}).json()["session_id"]

    # Wrong password does NOT delete Alice's account or session
    bad_del = alice.request("DELETE", "/api/v1/auth/me", json={"password": "wrong-password-1234"})
    assert bad_del.status_code == 401
    assert app.state.store.get(alice_sid) is not None

    # Valid password deletes Alice's account and cascades her owned interview session
    ok_del = alice.request("DELETE", "/api/v1/auth/me", json={"password": alice_pw})
    assert ok_del.status_code == 204
    assert app.state.store.get(alice_sid) is None

    # Bob's and guest's sessions are untouched
    assert bob.get(f"/api/v1/sessions/{bob_sid}").status_code == 200
    assert guest.get(f"/api/v1/sessions/{guest_sid}").status_code == 200

