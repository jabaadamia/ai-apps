"""Keyless unit tests for PostgresSessionStore, telemetry DB sink, and /health/ready.

No live database or network required: uses a minimal fake ConnectionPool/Cursor that records
executed SQL, parameters, and transaction boundaries.
"""
from __future__ import annotations

import json
from contextlib import contextmanager
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from src.app import app
from src.db.postgres import PostgresSessionStore, create_store, make_telemetry_sink
from src.ingest.bank import load_bank
from src.llm import TBILISI
from src.services.interview import InMemorySessionStore, Session, Turn


class FakeCursor:
    def __init__(self, responses: list | None = None):
        self.executed: list[tuple[str, object]] = []
        self._responses = list(responses or [])
        self.rowcount = 0

    def execute(self, sql: str, params=None):
        self.executed.append((sql.strip(), params))
        if self._responses:
            nxt = self._responses.pop(0)
            if isinstance(nxt, dict) and "rowcount" in nxt:
                self.rowcount = nxt["rowcount"]
                self._current = None
            else:
                self._current = nxt
        else:
            self._current = None

    def executemany(self, sql: str, params_seq):
        self.executed.append((sql.strip(), list(params_seq)))
        self._current = None

    def fetchone(self):
        return self._current

    def fetchall(self):
        return self._current or []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class FakePool:
    def __init__(self, responses: list | None = None):
        self.cursor = FakeCursor(responses)
        self.transactions = 0
        self.closed = False

    @contextmanager
    def connection(self):
        pool = self

        class _Conn:
            @contextmanager
            def transaction(self):
                pool.transactions += 1
                yield

            def cursor(self):
                return pool.cursor

        yield _Conn()

    def close(self):
        self.closed = True


def _serialize_params(params) -> str:
    if isinstance(params, list):
        return " ".join(_serialize_params(row) for row in params)
    parts = []
    for p in params or ():
        parts.append(json.dumps(p.obj) if hasattr(p, "obj") else str(p))
    return " ".join(parts)


# ---------------------------------------------------------------- save / privacy / hydration


def test_save_persists_only_question_ids_never_solutions_hints_or_tests():
    bank = load_bank()
    two_sum = next(q for q in bank if q["id"] == "two-sum")
    fixed_now = datetime(2026, 12, 1, 15, 0, 0, tzinfo=TBILISI)
    pool = FakePool()
    store = PostgresSessionStore(pool, ttl_hours=24, bank_loader=lambda: bank, clock=lambda: fixed_now)

    session = Session(
        id="sess_abc",
        status="in_progress",
        questions=[two_sum],
        current_index=0,
        turns=[Turn(index=0, question_id="two-sum", answer="use a hash map",
                    code_snapshot="def two_sum(n, t): pass", created_at=fixed_now.isoformat(),
                    mode="typed", step_type="reply", interviewer_text="What is the lookup cost?")],
        hints_used={"two-sum": 1},
        created_at=fixed_now.isoformat(),
        time_budget_minutes=25,
        user_hash="a" * 64,
    )
    store.save(session)

    assert pool.transactions == 1
    assert len(pool.cursor.executed) == 2  # 1 session upsert + 1 turn upsert
    all_params = " ".join(_serialize_params(p) for _, p in pool.cursor.executed)
    assert '"two-sum"' in all_params
    assert "use a hash map" in all_params
    assert "What is the lookup cost?" in all_params
    # Privacy invariant (docs/state-contract.md): bank secrets never enter Postgres
    assert two_sum["reference_solution"] not in all_params
    for hint in two_sum["hints"]:
        assert hint not in all_params
    assert "11, 15" not in all_params  # hidden test input

    # user_hash stored on insert (immutable on conflict), time_budget_minutes, and expires_at (fixed_now + 24h)
    insert_sql, session_params = pool.cursor.executed[0]
    assert "user_hash = EXCLUDED.user_hash" not in insert_sql
    assert session_params[1] == "a" * 64
    assert session_params[6] == 25
    assert session_params[9] == fixed_now + timedelta(hours=24)


def test_get_filters_by_expiry_and_hydrates_questions_from_bank():
    bank = load_bank()
    fixed_now = datetime(2026, 12, 1, 15, 0, 0, tzinfo=TBILISI)
    pool = FakePool([
        ("sess_abc", "b" * 64, "in_progress", ["two-sum"], 0, {"two-sum": 1}, 25, fixed_now, None),
        [(0, "two-sum", "typed", "hash map", "def two_sum(): pass", "reply",
          "Good start. What is the complexity?", fixed_now)],
    ])
    store = PostgresSessionStore(pool, bank_loader=lambda: bank, clock=lambda: fixed_now)

    loaded = store.get("sess_abc")
    assert loaded is not None
    assert loaded.id == "sess_abc"
    assert loaded.user_hash == "b" * 64
    assert [q["id"] for q in loaded.questions] == ["two-sum"]
    assert loaded.questions[0]["reference_solution"]  # hydrated from local bank, not DB
    assert loaded.hints_used == {"two-sum": 1}
    assert loaded.time_budget_minutes == 25
    assert loaded.ended_at is None
    assert len(loaded.turns) == 1
    assert loaded.turns[0].answer == "hash map"
    assert loaded.turns[0].mode == "typed"
    assert loaded.turns[0].step_type == "reply"
    assert loaded.turns[0].interviewer_text == "Good start. What is the complexity?"
    assert "expires_at > %s" in pool.cursor.executed[0][0]
    assert pool.cursor.executed[0][1] == ("sess_abc", fixed_now)


def test_get_returns_none_for_expired_or_missing_session_and_fails_loudly_on_unknown_question():
    fixed_now = datetime(2026, 12, 1, 15, 0, 0, tzinfo=TBILISI)
    empty_pool = FakePool([None])
    assert PostgresSessionStore(empty_pool, clock=lambda: fixed_now).get("expired") is None

    stale_pool = FakePool([
        ("sess_old", None, "in_progress", ["removed-question"], 0, {}, 30, fixed_now, None),
        [],
    ])
    store = PostgresSessionStore(stale_pool, bank_loader=load_bank, clock=lambda: fixed_now)
    with pytest.raises(LookupError, match="removed-question"):
        store.get("sess_old")


def test_expire_and_delete_hard_delete_rows_and_return_counts():
    fixed_now = datetime(2026, 12, 1, 15, 0, 0, tzinfo=TBILISI)
    pool = FakePool([
        {"rowcount": 3},       # expire()
        (4,),                  # delete() COUNT(*) turns
        {"rowcount": 1},       # delete() DELETE sessions
        {"rowcount": 2},       # delete_by_user_hash()
    ])
    store = PostgresSessionStore(pool, clock=lambda: fixed_now)

    assert store.expire() == 3
    assert "DELETE FROM sessions WHERE expires_at <= %s" in pool.cursor.executed[0][0]
    assert store.delete("sess_abc") == {"sessions": 1, "turns": 4}
    assert store.delete_by_user_hash("c" * 64) == 2
    assert "DELETE FROM sessions WHERE user_hash = %s" in pool.cursor.executed[3][0]
    assert pool.cursor.executed[3][1] == ("c" * 64,)


# ---------------------------------------------------------------- create_store & fail-loud config


def test_create_store_uses_memory_when_unset_and_fails_loudly_on_bad_url(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert isinstance(create_store(), InMemorySessionStore)
    assert isinstance(create_store(""), InMemorySessionStore)

    with pytest.raises(ValueError, match="DATABASE_URL must start with"):
        create_store("sqlite:///memory.db")


# ---------------------------------------------------------------- durable telemetry sink


def test_telemetry_sink_routes_usage_tool_help_and_rejects_unknown_stream():
    pool = FakePool()
    sink = make_telemetry_sink(pool)

    sink("usage", {
        "ts": "2026-12-01T15:00:00+04:00",
        "kind": "stream",
        "model": "gpt-6-luna-2026-09-22",
        "tokens_in": 100,
        "tokens_out": 20,
        "cost_usd": 0.00002,
        "cost_source": "estimated",
        "latency_ms": 800,
        "ttft_ms": 150,
    })
    sink("tool", {
        "ts": "2026-12-01T15:00:01+04:00",
        "tool": "get_policy",
        "ok": True,
        "latency_ms": 5,
    })
    sink("help", {
        "ts": "2026-12-01T15:00:02+04:00",
        "status": "answered",
        "citations": ["data/corpus/rubric/rubric.md"],
        "reason": None,
    })

    sqls = [sql for sql, _ in pool.cursor.executed]
    assert "INSERT INTO usage_logs" in sqls[0]
    assert "INSERT INTO tool_logs" in sqls[1]
    assert "INSERT INTO help_logs" in sqls[2]

    with pytest.raises(ValueError, match="Unknown telemetry stream"):
        sink("bogus", {})


# ---------------------------------------------------------------- readiness probe


def test_health_ready_reports_memory_postgres_and_503_on_db_outage():
    client = TestClient(app)
    resp = client.get("/health/ready")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ready", "store": "memory"}

    ok_store = PostgresSessionStore(FakePool([(1,)]))
    broken_pool = FakePool([])
    broken_pool.cursor.execute = lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("conn lost"))
    bad_store = PostgresSessionStore(broken_pool)

    previous = app.state.store
    try:
        app.state.store = ok_store
        r_ok = client.get("/health/ready")
        assert r_ok.status_code == 200
        assert r_ok.json() == {"status": "ready", "store": "postgres"}

        app.state.store = bad_store
        r_bad = client.get("/health/ready")
        assert r_bad.status_code == 503
        assert r_bad.json() == {"error": "database is unavailable", "field": "database"}
    finally:
        app.state.store = previous


def test_from_url_configures_neon_idle_recycle_checkout_check_and_keepalives(monkeypatch):
    captured = {}

    class _StubPool:
        check_connection = object()

        def __init__(self, **kwargs):
            captured.update(kwargs)

    monkeypatch.setattr("src.db.postgres.ConnectionPool", _StubPool)
    PostgresSessionStore.from_url("postgresql://user:pw@ep-demo-pooler.neon.tech/neondb")

    assert captured["min_size"] == 0
    assert captured["max_idle"] == 240
    assert captured["check"] is _StubPool.check_connection
    assert captured["kwargs"]["prepare_threshold"] is None
    assert captured["kwargs"]["keepalives"] == 1
