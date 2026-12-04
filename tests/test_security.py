"""Security regression tests from Lab 10 red-teaming (Milestone 2 · B2)."""
from __future__ import annotations

import logging

from fastapi.testclient import TestClient

from src.app import create_app
from src.services import auth as auth_service
from src.services.auth import InMemoryUserStore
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

