"""CORS configuration tests: allowed frontend origins pass preflight; unknown origins do not."""
from fastapi.testclient import TestClient

from src.app import create_app


def test_default_cors_allows_localhost_frontend_and_rejects_unknown_origin(monkeypatch):
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    client = TestClient(create_app())

    ok = client.options(
        "/api/v1/sessions/demo/turn/stream",
        headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "POST"},
    )
    assert ok.status_code == 200
    assert ok.headers["access-control-allow-origin"] == "http://localhost:3000"

    blocked = client.options(
        "/api/v1/sessions/demo/turn/stream",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
    )
    assert "access-control-allow-origin" not in blocked.headers


def test_cors_origins_env_configures_deployed_frontend_and_supports_disable(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "https://mockmate.vercel.app/, http://localhost:3000")
    client = TestClient(create_app())

    resp = client.get("/health", headers={"Origin": "https://mockmate.vercel.app"})
    assert resp.status_code == 200
    assert resp.headers["access-control-allow-origin"] == "https://mockmate.vercel.app"

    monkeypatch.setenv("CORS_ORIGINS", "none")
    disabled_client = TestClient(create_app())
    disabled = disabled_client.get("/health", headers={"Origin": "http://localhost:3000"})
    assert "access-control-allow-origin" not in disabled.headers
