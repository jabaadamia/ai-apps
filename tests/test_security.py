"""Security regression tests from Lab 10 red-teaming (Milestone 2 · B2)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from src.app import create_app
from src.services.auth import InMemoryUserStore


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
