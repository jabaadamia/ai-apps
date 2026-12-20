"""Test-wide setup: keep every log line out of the repository.

The tool tests run the real call path, and the real path appends to logs/tools.jsonl. A test
run must not change files in the working tree, so both log paths point at a throwaway
directory for the whole session. A test that needs to read the lines asks for a path of its
own instead (see tests/test_act.py::log_at), and that per-test patch still wins because it is
applied later.

The teardown is also the proof that no test calls a real model: every model call writes
logs/usage.jsonl, and a test that reached the gateway without patching USAGE_LOG would leave a
line here. Tests that exercise the gateway patch the path themselves (tests/test_llm.py).
"""
import pytest
from fastapi.testclient import TestClient

from src import act, llm, telemetry
from src.app import app
from src.services import help as help_service
from src.services.rate_limit import SlidingWindowRateLimiter


@pytest.fixture(scope="session", autouse=True)
def logs_in_a_temp_dir(tmp_path_factory):
    logs = tmp_path_factory.mktemp("logs")
    patch = pytest.MonkeyPatch()
    patch.setattr(act, "TOOL_LOG", logs / "tools.jsonl")
    patch.setattr(llm, "USAGE_LOG", logs / "usage.jsonl")
    patch.setattr(help_service, "HELP_LOG", logs / "help.jsonl")
    # Isolate keyless tests from whatever provider/database credentials a developer has in local .env.
    patch.setenv("LLM_PROVIDER", "openrouter")
    for var in (
        "OPENROUTER_API_KEY",
        "AZURE_OPENAI_ENDPOINT",
        "AZURE_OPENAI_API_KEY",
        "MODEL_ID",
        "VOICE_MODEL",
        "STT_MODEL",
        "JUDGE_MODEL",
        "MOCKMATE_REASONING_EFFORT",
        "MOCKMATE_COST_RATES_JSON",
        "MOCKMATE_LOG_STDOUT",
        "DATABASE_URL",
        "MOCKMATE_SESSION_TTL_HOURS",
        "CORS_ORIGINS",
        "MOCKMATE_AUTH_SESSION_DAYS",
        "MOCKMATE_COOKIE_SECURE",
        "MOCKMATE_COOKIE_SAMESITE",
        "MOCKMATE_AUTH_RATE_LIMIT_WINDOW_S",
        "MOCKMATE_AUTH_RATE_LIMIT_IP",
        "MOCKMATE_AUTH_RATE_LIMIT_ACCOUNT",
        "MOCKMATE_GUEST_SESSION_LIMIT",
        "MOCKMATE_GUEST_SESSION_WINDOW_S",
        "MOCKMATE_TRUST_PROXY_HEADERS",
        "MOCKMATE_PROXY_SECRET",
    ):
        patch.delenv(var, raising=False)
    llm.reset_clients()
    telemetry.set_db_sink(None)
    yield logs
    telemetry.set_db_sink(None)
    llm.reset_clients()
    patch.undo()
    assert not (logs / "usage.jsonl").exists(), "a test called the real model: no test may spend a key"


@pytest.fixture(autouse=True)
def reset_shared_app_rate_limiters():
    """Keep tests using the shared module-level `app` isolated from each other's rate-limit state."""
    app.state.auth_rate_limiter = SlidingWindowRateLimiter()
    app.state.guest_session_rate_limiter = SlidingWindowRateLimiter()


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture()
def make_session(client: TestClient):
    """A real session from the bank, so a turn test starts from the same place the app does."""

    def _make(question_ids: list[str] | None = None) -> dict:
        # Allow turn/stream tests (e.g. cross-session isolation) to create multiple fixture sessions.
        app.state.guest_session_rate_limiter = SlidingWindowRateLimiter()
        payload: dict = {} if question_ids is None else {"question_ids": question_ids}
        resp = client.post("/api/v1/sessions", json=payload)
        assert resp.status_code == 201, resp.text
        return resp.json()

    return _make
