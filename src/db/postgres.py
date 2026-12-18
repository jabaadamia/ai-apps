"""PostgreSQL (Neon) implementation of SessionStore and durable telemetry sink.

Designed for Neon pooled connections (`DATABASE_URL_POOLED`, PgBouncer transaction mode) by
disabling server-side prepared statements (`prepare_threshold=None`).

Privacy invariants (docs/state-contract.md):
  - Only ordered `question_ids` are stored in `sessions`; questions are hydrated from the local
    versioned bank (`data/questions.json`), so reference solutions, hint ladders, and hidden tests
    never enter the database.
  - Telemetry tables store counts/timings/statuses only, never prompt text, answers, or ids.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable

from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from src import telemetry
from src.ingest.bank import load_bank
from src.llm import TBILISI
from src.services.interview import (
    InMemorySessionStore,
    Session,
    SessionStore,
    SessionSummaryRecord,
    Turn,
)

SCHEMA_PATH = Path(__file__).with_name("schema.sql")
DEFAULT_TTL_HOURS = 24
_VALID_SCHEMES = ("postgres://", "postgresql://")


def _now_dt() -> datetime:
    return datetime.now(TBILISI)


def _ttl_hours() -> int:
    raw = (os.environ.get("MOCKMATE_SESSION_TTL_HOURS") or "").strip()
    if not raw:
        return DEFAULT_TTL_HOURS
    hours = int(raw)
    if hours <= 0:
        raise ValueError(f"MOCKMATE_SESSION_TTL_HOURS must be positive, got {hours}")
    return hours


def _validate_url(url: str) -> str:
    cleaned = url.strip()
    if not cleaned.startswith(_VALID_SCHEMES):
        raise ValueError(
            "DATABASE_URL must start with 'postgres://' or 'postgresql://' "
            "(use Neon's DATABASE_URL_POOLED connection string)"
        )
    return cleaned


def _format_ts(value: datetime | str) -> str:
    if isinstance(value, datetime):
        return value.astimezone(TBILISI).isoformat(timespec="seconds")
    return str(value)


class PostgresSessionStore:
    """Durable PostgreSQL SessionStore with TTL expiry and atomic session+turn writes."""

    def __init__(
        self,
        pool: ConnectionPool,
        *,
        ttl_hours: int | None = None,
        bank_loader: Callable[[], list[dict]] = load_bank,
        clock: Callable[[], datetime] = _now_dt,
    ) -> None:
        self._pool = pool
        self._ttl_hours = ttl_hours if ttl_hours is not None else _ttl_hours()
        self._bank_loader = bank_loader
        self._clock = clock

    @classmethod
    def from_url(
        cls,
        database_url: str,
        *,
        min_size: int = 0,
        max_size: int = 5,
        ttl_hours: int | None = None,
    ) -> PostgresSessionStore:
        url = _validate_url(database_url)
        pool = ConnectionPool(
            conninfo=url,
            min_size=min_size,
            max_size=max_size,
            # Neon scales to zero after ~5 minutes of inactivity and closes idle SSL sockets:
            # recycle idle connections before that cutoff and validate on checkout.
            max_idle=240,
            check=ConnectionPool.check_connection,
            # Neon's PgBouncer pooler runs in transaction pooling mode, which does not preserve
            # server-side prepared statements across transactions.
            kwargs={
                "prepare_threshold": None,
                "keepalives": 1,
                "keepalives_idle": 30,
                "keepalives_interval": 10,
                "keepalives_count": 3,
            },
            open=True,
        )
        return cls(pool, ttl_hours=ttl_hours)

    @property
    def pool(self) -> ConnectionPool:
        return self._pool

    def init_schema(self) -> None:
        """Apply idempotent DDL from schema.sql."""
        ddl = SCHEMA_PATH.read_text(encoding="utf-8")
        with self._pool.connection() as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(ddl)

    def ping(self) -> bool:
        """Verify live database connectivity for readiness probes."""
        with self._pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                row = cur.fetchone()
                return row is not None and row[0] == 1

    def save(self, session: Session) -> None:
        """Atomically upsert the session row and all its turns.

        Signed-in sessions (`user_hash is not None`) persist until deleted (`expires_at = None`).
        Anonymous guest sessions (`user_hash is None`) keep a rolling 24h TTL (`expires_at`).
        """
        now_dt = self._clock()
        expires_at = None if session.user_hash is not None else now_dt + timedelta(hours=self._ttl_hours)
        created_at = session.created_at or now_dt.isoformat(timespec="seconds")
        # Persist question IDs only — never reference_solution, hints, or hidden tests.
        question_ids = [q["id"] for q in session.questions]

        with self._pool.connection() as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO sessions (
                            id, user_hash, status, question_ids, current_index, hints_used,
                            time_budget_minutes, created_at, updated_at, expires_at, ended_at
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (id) DO UPDATE SET
                            status = EXCLUDED.status,
                            question_ids = EXCLUDED.question_ids,
                            current_index = EXCLUDED.current_index,
                            hints_used = EXCLUDED.hints_used,
                            time_budget_minutes = EXCLUDED.time_budget_minutes,
                            updated_at = EXCLUDED.updated_at,
                            expires_at = EXCLUDED.expires_at,
                            ended_at = EXCLUDED.ended_at
                        """,
                        (
                            session.id,
                            session.user_hash,
                            session.status,
                            Jsonb(question_ids),
                            session.current_index,
                            Jsonb(session.hints_used),
                            session.time_budget_minutes,
                            created_at,
                            now_dt,
                            expires_at,
                            session.ended_at,
                        ),
                    )
                    if session.turns:
                        cur.executemany(
                            """
                            INSERT INTO turns (
                                session_id, turn_index, question_id, mode, answer,
                                code_snapshot, step_type, interviewer_text, created_at
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (session_id, turn_index) DO UPDATE SET
                                mode = EXCLUDED.mode,
                                answer = EXCLUDED.answer,
                                code_snapshot = EXCLUDED.code_snapshot,
                                step_type = EXCLUDED.step_type,
                                interviewer_text = EXCLUDED.interviewer_text
                            """,
                            [
                                (
                                    session.id,
                                    turn.index,
                                    turn.question_id,
                                    turn.mode,
                                    turn.answer,
                                    turn.code_snapshot,
                                    turn.step_type,
                                    turn.interviewer_text,
                                    turn.created_at,
                                )
                                for turn in session.turns
                            ],
                        )

    def get(self, session_id: str) -> Session | None:
        """Load a non-expired session and its turns, hydrating questions from the local bank."""
        now_dt = self._clock()
        with self._pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id, user_hash, status, question_ids, current_index, hints_used,
                           time_budget_minutes, created_at, ended_at
                    FROM sessions
                    WHERE id = %s AND (user_hash IS NOT NULL OR expires_at IS NULL OR expires_at > %s)
                    """,
                    (session_id, now_dt),
                )
                row = cur.fetchone()
                if row is None:
                    return None
                (
                    sid,
                    owner_hash,
                    status,
                    question_ids,
                    current_index,
                    hints_used,
                    time_budget_minutes,
                    created_at,
                    ended_at,
                ) = row

                cur.execute(
                    """
                    SELECT turn_index, question_id, mode, answer, code_snapshot,
                           step_type, interviewer_text, created_at
                    FROM turns
                    WHERE session_id = %s
                    ORDER BY turn_index ASC
                    """,
                    (session_id,),
                )
                turn_rows = cur.fetchall()

        if isinstance(question_ids, str):
            question_ids = json.loads(question_ids)
        if isinstance(hints_used, str):
            hints_used = json.loads(hints_used)

        by_id = {q["id"]: q for q in self._bank_loader()}
        missing = [qid for qid in question_ids if qid not in by_id]
        if missing:
            raise LookupError(
                f"Session {sid!r} references question ids missing from bank: {', '.join(missing)}"
            )
        questions = [by_id[qid] for qid in question_ids]
        turns = [
            Turn(
                index=t[0],
                question_id=t[1],
                mode=t[2],
                answer=t[3],
                code_snapshot=t[4],
                step_type=t[5],
                interviewer_text=t[6],
                created_at=_format_ts(t[7]),
            )
            for t in turn_rows
        ]
        return Session(
            id=sid,
            status=status,
            questions=questions,
            current_index=current_index,
            turns=turns,
            hints_used=dict(hints_used or {}),
            created_at=_format_ts(created_at),
            time_budget_minutes=time_budget_minutes,
            ended_at=_format_ts(ended_at) if ended_at is not None else None,
            user_hash=owner_hash,
        )

    def list_by_user_hash(self, user_hash: str) -> list[SessionSummaryRecord]:
        """List all persistent sessions owned by `user_hash`, newest first, with turn & report metadata."""
        with self._pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        s.id,
                        s.user_hash,
                        s.status,
                        s.question_ids,
                        s.current_index,
                        s.hints_used,
                        s.time_budget_minutes,
                        s.created_at,
                        s.updated_at,
                        s.ended_at,
                        (SELECT COUNT(*) FROM turns t WHERE t.session_id = s.id) AS turn_count,
                        (r.session_id IS NOT NULL) AS has_report,
                        r.overall_score
                    FROM sessions s
                    LEFT JOIN reports r ON r.session_id = s.id
                    WHERE s.user_hash = %s
                    ORDER BY s.created_at DESC, s.id DESC
                    """,
                    (user_hash,),
                )
                rows = cur.fetchall()

        by_id = {q["id"]: q for q in self._bank_loader()}
        records: list[SessionSummaryRecord] = []
        for row in rows:
            (
                sid,
                owner_hash,
                status,
                question_ids,
                current_index,
                hints_used,
                time_budget_minutes,
                created_at,
                updated_at,
                ended_at,
                turn_count,
                has_report,
                overall_score,
            ) = row
            if isinstance(question_ids, str):
                question_ids = json.loads(question_ids)
            if isinstance(hints_used, str):
                hints_used = json.loads(hints_used)
            questions = [
                by_id.get(
                    qid,
                    {"id": qid, "title": qid, "kind": "unknown", "difficulty": "unknown"},
                )
                for qid in (question_ids or [])
            ]
            created_str = _format_ts(created_at)
            updated_str = _format_ts(updated_at) if updated_at is not None else created_str
            sess = Session(
                id=sid,
                status=status,
                questions=questions,
                current_index=current_index,
                turns=[],
                hints_used=dict(hints_used or {}),
                created_at=created_str,
                updated_at=updated_str,
                time_budget_minutes=time_budget_minutes,
                ended_at=_format_ts(ended_at) if ended_at is not None else None,
                user_hash=owner_hash,
            )
            records.append(
                SessionSummaryRecord(
                    session=sess,
                    updated_at=updated_str,
                    turn_count=int(turn_count or 0),
                    has_report=bool(has_report),
                    overall_score=float(overall_score) if overall_score is not None else None,
                )
            )
        return records

    def expire(self) -> int:
        """Hard-delete expired anonymous guest sessions (turns and reports cascade).

        Signed-in sessions (`user_hash IS NOT NULL`) persist until explicitly deleted.
        """
        now_dt = self._clock()
        with self._pool.connection() as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(
                        "DELETE FROM sessions WHERE user_hash IS NULL AND expires_at IS NOT NULL AND expires_at <= %s",
                        (now_dt,),
                    )
                    return cur.rowcount or 0

    def delete(self, session_id: str) -> dict[str, int]:
        """Hard-delete one session and its turns immediately; returns deleted counts."""
        with self._pool.connection() as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute("SELECT COUNT(*) FROM turns WHERE session_id = %s", (session_id,))
                    turn_count = int((cur.fetchone() or (0,))[0])
                    cur.execute("DELETE FROM sessions WHERE id = %s", (session_id,))
                    session_count = cur.rowcount or 0
        return {"sessions": session_count, "turns": turn_count if session_count else 0}

    def delete_by_user_hash(self, user_hash: str) -> int:
        """Hard-delete all interview sessions owned by `user_hash` (turns and reports cascade)."""
        with self._pool.connection() as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute("DELETE FROM sessions WHERE user_hash = %s", (user_hash,))
                    return cur.rowcount or 0

    def save_report(
        self,
        session_id: str,
        report: dict[str, Any],
        overall_score: float,
        generated_at: str,
    ) -> None:
        """Persist the final rubric report for a session (idempotent upsert)."""
        with self._pool.connection() as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO reports (session_id, report_json, overall_score, generated_at)
                        VALUES (%s, %s, %s, %s)
                        ON CONFLICT (session_id) DO UPDATE SET
                            report_json = EXCLUDED.report_json,
                            overall_score = EXCLUDED.overall_score,
                            generated_at = EXCLUDED.generated_at
                        """,
                        (session_id, Jsonb(report), float(overall_score), generated_at),
                    )

    def get_report(self, session_id: str) -> dict[str, Any] | None:
        """Return the persisted rubric report for a non-expired session, or None."""
        now_dt = self._clock()
        with self._pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT r.report_json
                    FROM reports r
                    JOIN sessions s ON s.id = r.session_id
                    WHERE r.session_id = %s
                      AND (s.user_hash IS NOT NULL OR s.expires_at IS NULL OR s.expires_at > %s)
                    """,
                    (session_id, now_dt),
                )
                row = cur.fetchone()
        if row is None:
            return None
        payload = row[0]
        if isinstance(payload, str):
            payload = json.loads(payload)
        return dict(payload)

    def close(self) -> None:
        self._pool.close()


# ---------------------------------------------------------------- durable telemetry sink


def _insert_usage(cur, line: dict[str, Any]) -> None:
    cur.execute(
        """
        INSERT INTO usage_logs (
            ts, kind, model, tokens_in, tokens_out, audio_tokens_out,
            cost_usd, cost_source, latency_ms, ttft_ms, fallback_used
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            line["ts"],
            line["kind"],
            line["model"],
            line.get("tokens_in", 0),
            line.get("tokens_out", 0),
            line.get("audio_tokens_out"),
            line.get("cost_usd"),
            line["cost_source"],
            line.get("latency_ms", 0),
            line.get("ttft_ms"),
            line.get("fallback_used"),
        ),
    )


def _insert_tool(cur, line: dict[str, Any]) -> None:
    cur.execute(
        """
        INSERT INTO tool_logs (ts, tool, ok, latency_ms, error_kind)
        VALUES (%s, %s, %s, %s, %s)
        """,
        (
            line["ts"],
            line["tool"],
            bool(line["ok"]),
            line.get("latency_ms", 0),
            line.get("error_kind"),
        ),
    )


def _insert_help(cur, line: dict[str, Any]) -> None:
    cur.execute(
        """
        INSERT INTO help_logs (ts, status, citations_json, reason)
        VALUES (%s, %s, %s, %s)
        """,
        (
            line["ts"],
            line["status"],
            Jsonb(line.get("citations") or []),
            line.get("reason"),
        ),
    )


_TELEMETRY_HANDLERS: dict[str, Callable[[Any, dict[str, Any]], None]] = {
    "usage": _insert_usage,
    "tool": _insert_tool,
    "help": _insert_help,
}


def make_telemetry_sink(pool: ConnectionPool) -> telemetry.TelemetrySink:
    """Return a telemetry sink callback that writes non-PII rows to PostgreSQL."""

    def _sink(stream: str, line: dict[str, Any]) -> None:
        handler = _TELEMETRY_HANDLERS.get(stream)
        if handler is None:
            raise ValueError(f"Unknown telemetry stream {stream!r}")
        with pool.connection() as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    handler(cur, line)

    return _sink


def create_store(database_url: str | None = None) -> SessionStore:
    """Build the configured SessionStore.

    - Unset/empty `DATABASE_URL` -> `InMemorySessionStore` (keyless dev/CI).
    - Set `DATABASE_URL` -> validates scheme, connects to Postgres/Neon, applies schema, expires
      stale rows, wires the durable telemetry sink, and returns `PostgresSessionStore`. Fails
      loudly on invalid URL or unreachable database (no silent fallback to memory).
    """
    url = (database_url if database_url is not None else os.environ.get("DATABASE_URL") or "").strip()
    if not url:
        return InMemorySessionStore()
    store = PostgresSessionStore.from_url(url)
    try:
        store.init_schema()
        store.expire()
    except Exception:
        store.close()
        raise
    telemetry.set_db_sink(make_telemetry_sink(store.pool))
    return store
