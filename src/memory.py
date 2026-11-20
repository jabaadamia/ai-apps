"""Session State: everything MockMate remembers across turns, with its scope, lifetime and deletion.

docs/state-contract.md is the human-readable version of this file; the two must agree.

  kind         key               scope            lifetime                       written when
  session      session:<id>      one session      24 h after the last turn       every turn, by the server
  turn         session:<id>      one session      24 h after the last turn       every turn, by the server
  preference   user:<hash>       one candidate    180 days after last stated     only when the candidate asks

Rules that hold everywhere in this file:
  * a user is stored as user_key(id), a 12-character hash, never the id itself.
  * every read filters by key AND by expiry. There is no "all rows" read in the product.
  * a session row holds question ids, never the questions: the reference solution, the hint
    ladder and the hidden tests stay in data/questions.json.
  * forget() deletes rows; it never sets a flag. Deleting needs no model.

Storage: SQLite through the standard library (no new dependency), one file at
$MOCKMATE_STATE_DIR/memory.db (default state/memory.db). $MOCKMATE_NOW pins the clock for the
lifetime tests. Times are ISO 8601 with the Asia/Tbilisi offset, so stored times compare as text.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path

from src.llm import TBILISI

SESSION_LIFETIME = timedelta(hours=24)      # a session is ~30 minutes; a day covers a late report
PREFERENCE_LIFETIME = timedelta(days=180)   # refreshed every time the candidate says it again
MAX_TOPICS = 5

LIFETIMES = {"session": "24 hours after the last turn", "preferences": "180 days after last stated"}


def _db_path() -> Path:
    return Path(os.environ.get("MOCKMATE_STATE_DIR", "state")) / "memory.db"


def now() -> datetime:
    """Now, in the product timezone. MOCKMATE_NOW pins it for the lifetime tests."""
    pinned = os.environ.get("MOCKMATE_NOW")
    moment = datetime.fromisoformat(pinned) if pinned else datetime.now(TBILISI)
    return moment.astimezone(TBILISI)


def user_key(user: str) -> str:
    """The only form of a user id that is ever stored or logged."""
    return hashlib.sha256(user.encode("utf-8")).hexdigest()[:12]


@contextmanager
def _conn():
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("""CREATE TABLE IF NOT EXISTS memory (
            id INTEGER PRIMARY KEY, key TEXT NOT NULL, kind TEXT NOT NULL,
            value TEXT NOT NULL, created_at TEXT NOT NULL, expires_at TEXT NOT NULL)""")
        conn.execute("CREATE INDEX IF NOT EXISTS memory_key ON memory(key, kind, expires_at)")
        yield conn
        conn.commit()
    finally:
        conn.close()


def _session_key(session_id: str) -> str:
    return f"session:{session_id}"


def _user_key(user: str) -> str:
    return f"user:{user_key(user)}"


# ---------------------------------------------------------------- the session (scope: one session)

def save_session(state: dict, turns: list[dict]) -> None:
    """Write the session and any turns not stored yet, and restart the 24-hour clock for all of it.

    `state` is {"id", "status", "question_ids", "current_index", "hints_used", "created_at"};
    each turn is {"index", "question_id", "answer", "code_snapshot", "created_at"}.
    """
    t = now()
    key = _session_key(state["id"])
    expires = (t + SESSION_LIFETIME).isoformat()
    with _conn() as c:
        c.execute("DELETE FROM memory WHERE key=? AND kind='session'", (key,))
        c.execute("INSERT INTO memory (key, kind, value, created_at, expires_at) VALUES (?,?,?,?,?)",
                  (key, "session", json.dumps(state), t.isoformat(), expires))
        stored = {json.loads(r["value"])["index"]
                  for r in c.execute("SELECT value FROM memory WHERE key=? AND kind='turn'", (key,))}
        for turn in turns:
            if turn["index"] not in stored:
                c.execute("INSERT INTO memory (key, kind, value, created_at, expires_at) "
                          "VALUES (?,?,?,?,?)", (key, "turn", json.dumps(turn), t.isoformat(), expires))
        c.execute("UPDATE memory SET expires_at=? WHERE key=?", (expires, key))


def load_session(session_id: str) -> tuple[dict, list[dict]] | None:
    """The session and its turns in order, or None when it never existed or has expired."""
    key = _session_key(session_id)
    with _conn() as c:
        row = c.execute("SELECT value FROM memory WHERE key=? AND kind='session' AND expires_at>?",
                        (key, now().isoformat())).fetchone()
        if row is None:
            return None
        turns = [json.loads(r["value"]) for r in c.execute(
            "SELECT value FROM memory WHERE key=? AND kind='turn' AND expires_at>?",
            (key, now().isoformat()))]
    return json.loads(row["value"]), sorted(turns, key=lambda turn: turn["index"])


def session_summary(session_id: str) -> dict | None:
    """What GET /me/memory shows about a session: how many turns, and when it all expires."""
    key = _session_key(session_id)
    with _conn() as c:
        row = c.execute("SELECT expires_at FROM memory WHERE key=? AND kind='session' AND expires_at>?",
                        (key, now().isoformat())).fetchone()
        if row is None:
            return None
        count = c.execute("SELECT COUNT(*) FROM memory WHERE key=? AND kind='turn' AND expires_at>?",
                          (key, now().isoformat())).fetchone()[0]
    return {"turns": count, "expires_at": row["expires_at"]}


# ---------------------------------------------------------------- preferences (scope: one candidate)

def merged_preference(user: str, topics: list[str] | None = None, difficulty: str | None = None,
                      round: str | None = None) -> dict:
    """What would be stored if this were saved now. Reads only.

    Fields not given keep their stored value; topics are added to the stored ones (the most recent
    MAX_TOPICS are kept).
    """
    current = preferences(user) or {"topics": [], "difficulty": None, "round": None}
    merged_topics = list(current["topics"])
    for topic in topics or []:
        if topic in merged_topics:
            merged_topics.remove(topic)
        merged_topics.append(topic)
    return {
        "topics": merged_topics[-MAX_TOPICS:],
        "difficulty": difficulty or current["difficulty"],
        "round": round or current["round"],
    }


def remember_preference(user: str, topics: list[str] | None = None, difficulty: str | None = None,
                        round: str | None = None) -> dict:
    """Store what the candidate asked to be remembered. Only the remember_preference tool's turn
    calls this, after the loop returns. Saying it again refreshes the 180-day clock.
    Returns what is now stored.
    """
    value = merged_preference(user, topics, difficulty, round)
    t = now()
    key = _user_key(user)
    with _conn() as c:
        c.execute("DELETE FROM memory WHERE key=? AND kind='preference'", (key,))
        c.execute("INSERT INTO memory (key, kind, value, created_at, expires_at) VALUES (?,?,?,?,?)",
                  (key, "preference", json.dumps(value), t.isoformat(),
                   (t + PREFERENCE_LIFETIME).isoformat()))
    return value


def preferences(user: str) -> dict | None:
    """This candidate's preferences, or None. Never anyone else's: the key is their hash."""
    with _conn() as c:
        row = c.execute("SELECT value FROM memory WHERE key=? AND kind='preference' AND expires_at>?",
                        (_user_key(user), now().isoformat())).fetchone()
    return json.loads(row["value"]) if row else None


def preference_expiry(user: str) -> str | None:
    with _conn() as c:
        row = c.execute("SELECT expires_at FROM memory WHERE key=? AND kind='preference' AND expires_at>?",
                        (_user_key(user), now().isoformat())).fetchone()
    return row["expires_at"] if row else None


# ---------------------------------------------------------------- deletion and expiry

def forget(user: str | None, session_id: str | None) -> dict:
    """Everything for this candidate and this session, now. Rows are deleted, not flagged.

    Called by DELETE /me/memory. Returns the counts: {"turns", "sessions", "preferences"}.
    """
    counts = {"turns": 0, "sessions": 0, "preferences": 0}
    with _conn() as c:
        if session_id:
            key = _session_key(session_id)
            counts["turns"] = c.execute("DELETE FROM memory WHERE key=? AND kind='turn'", (key,)).rowcount
            counts["sessions"] = c.execute("DELETE FROM memory WHERE key=? AND kind='session'",
                                           (key,)).rowcount
        if user:
            counts["preferences"] = c.execute("DELETE FROM memory WHERE key=? AND kind='preference'",
                                              (_user_key(user),)).rowcount
    return counts


def expire() -> int:
    """Delete every row past its lifetime. Runs at startup; reads already ignore such rows."""
    with _conn() as c:
        return c.execute("DELETE FROM memory WHERE expires_at<=?", (now().isoformat(),)).rowcount
