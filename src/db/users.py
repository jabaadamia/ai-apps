"""PostgreSQL (Neon) UserStore (AC11, docs/decisions/0015-email-password-auth.md).

Shares the session store's connection pool. Stores the email lowercased, the password only as its
scrypt hash, and a sign-in session only as the SHA-256 of its cookie token.
"""
from __future__ import annotations

import uuid
from datetime import datetime

from psycopg import errors
from psycopg_pool import ConnectionPool

from src.services.auth import EmailTaken, User, now


class PostgresUserStore:
    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def create_user(self, *, email: str, name: str, password_hash: str) -> User:
        user = User(id=uuid.uuid4().hex, email=email, name=name, created_at=now())
        try:
            with self._pool.connection() as conn, conn.transaction(), conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO users (id, email, name, password_hash, created_at) VALUES (%s, %s, %s, %s, %s)",
                    (user.id, user.email, user.name, password_hash, user.created_at),
                )
        except errors.UniqueViolation:
            raise EmailTaken(email) from None
        return user

    def find_by_email(self, email: str) -> tuple[User, str] | None:
        with self._pool.connection() as conn, conn.cursor() as cur:
            cur.execute("SELECT id, email, name, created_at, password_hash FROM users WHERE email = %s", (email,))
            row = cur.fetchone()
        if row is None:
            return None
        return User(id=row[0], email=row[1], name=row[2], created_at=row[3]), row[4]

    def create_session(self, *, token_hash: str, user_id: str, expires_at: datetime) -> None:
        with self._pool.connection() as conn, conn.transaction(), conn.cursor() as cur:
            cur.execute(
                "INSERT INTO auth_sessions (token_hash, user_id, created_at, expires_at) VALUES (%s, %s, %s, %s)",
                (token_hash, user_id, now(), expires_at),
            )

    def user_for_session(self, token_hash: str, at: datetime) -> User | None:
        with self._pool.connection() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT u.id, u.email, u.name, u.created_at FROM auth_sessions s "
                "JOIN users u ON u.id = s.user_id WHERE s.token_hash = %s AND s.expires_at > %s",
                (token_hash, at),
            )
            row = cur.fetchone()
        return None if row is None else User(id=row[0], email=row[1], name=row[2], created_at=row[3])

    def delete_session(self, token_hash: str) -> None:
        with self._pool.connection() as conn, conn.transaction(), conn.cursor() as cur:
            cur.execute("DELETE FROM auth_sessions WHERE token_hash = %s", (token_hash,))

    def delete_user(self, user_id: str) -> bool:
        """Delete the account. Its auth_sessions rows go with it (ON DELETE CASCADE, schema.sql)."""
        with self._pool.connection() as conn, conn.transaction(), conn.cursor() as cur:
            cur.execute("DELETE FROM users WHERE id = %s", (user_id,))
            return (cur.rowcount or 0) > 0

    def expire(self) -> int:
        """Delete sign-in sessions past their lifetime. Reads already ignore them."""
        with self._pool.connection() as conn, conn.transaction(), conn.cursor() as cur:
            cur.execute("DELETE FROM auth_sessions WHERE expires_at <= %s", (now(),))
            return cur.rowcount or 0
