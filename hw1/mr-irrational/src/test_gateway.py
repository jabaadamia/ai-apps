"""HW1 tests for the usage-log slice.

Runs with `pytest hw1/mr-irrational` from the repo root. Fully
offline: the model is a deterministic fake transport, no key, no
network. conftest.py puts src/ on sys.path.
"""

from fastapi.testclient import TestClient

from app import app
from decide import decide
from gateway import (
    PRICES_PER_1M,
    UsageLog,
    complete,
    default_fake_transport,
    estimate_tokens,
    price_call,
)

client = TestClient(app)


# ---------- gateway (pure, no HTTP) ----------

def test_cost_math_matches_price_table():
    model = "google/gemini-3.8-flash"
    p = PRICES_PER_1M[model]
    # 100k in, 50k out at 0.10/0.40 per 1M
    cost = price_call(model, 100_000, 50_000)
    assert cost == round(100_000 / 1e6 * p["input"] + 50_000 / 1e6 * p["output"], 6)
    assert cost == 0.03  # 0.010 + 0.020


def test_complete_returns_record_and_appends_one_line():
    log = UsageLog()
    rec = complete(default_fake_transport, prompt="hello world", model="google/gemini-3.8-flash", usage_log=log)
    assert log.lines and len(log.lines) == 1
    (line,) = log.lines
    parsed = __import__("json").loads(line)
    # the five fields from AC5, all present, and the record matches
    for field in ("model", "tokens_in", "tokens_out", "cost_usd", "latency_ms"):
        assert field in parsed
    assert parsed["tokens_in"] == estimate_tokens("hello world")
    assert rec["cost_usd"] == parsed["cost_usd"]


def test_two_calls_two_lines():
    log = UsageLog()
    complete(default_fake_transport, prompt="one", usage_log=log)
    complete(default_fake_transport, prompt="two", usage_log=log)
    assert len(log.lines) == 2


def test_unknown_model_rejected_before_spend():
    try:
        price_call("fake/model", 1000, 1000)
        assert False, "should have raised"
    except ValueError as exc:
        assert "unknown model" in str(exc)
