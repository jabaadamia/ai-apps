"""PostgreSQL (Neon) rate limiter for the guest session cap (#80, docs/decisions/0016-deployment.md).

The guest rule is "1 session per 24 hours". In memory it resets whenever the API restarts, and
Cloud Run stops an idle API after a few minutes, so in production the counter lives in Neon.
Same `RateLimiter` interface and the same sliding window as `SlidingWindowRateLimiter`.

What is stored: a keyed hash of the bucket key (the key holds the visitor's IP, the hash does not)
and the time of each hit. Rows older than the window are deleted on every hit to their bucket and
at startup (`expire`), so nothing outlives the window by more than one restart.
"""
from __future__ import annotations

import hashlib
import hmac
import math
from datetime import datetime, timedelta, timezone
from typing import Callable

from psycopg_pool import ConnectionPool

from src.services.rate_limit import RateLimitDecision, SlidingWindowRateLimiter, proxy_secret

_DEFAULT_HASH_KEY = b"mockmate-rate-limit"


def bucket_id(key: str) -> str:
    """HMAC-SHA256 of the bucket key. Keyed with MOCKMATE_PROXY_SECRET when set, because an
    unkeyed hash of an IPv4 address can be reversed by trying all 4 billion of them."""
    secret = proxy_secret().encode("utf-8") or _DEFAULT_HASH_KEY
    return hmac.new(secret, key.encode("utf-8"), hashlib.sha256).hexdigest()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _decision(count: int, oldest: datetime | None, *, now: datetime, limit: int,
              window_seconds: int) -> RateLimitDecision:
    if count >= limit and oldest is not None:
        retry_after = max(1, math.ceil((oldest + timedelta(seconds=window_seconds) - now).total_seconds()))
        return RateLimitDecision(allowed=False, retry_after=retry_after, remaining=0, limit=limit)
    return RateLimitDecision(allowed=True, retry_after=0, remaining=limit - count, limit=limit)


class PostgresRateLimiter:
    """Sliding-window limiter whose hits are rows in `rate_limit_hits`."""

    def __init__(self, pool: ConnectionPool, *, clock: Callable[[], datetime] = _utcnow) -> None:
        self._pool = pool
        self._clock = clock

    def check(self, key: str, *, limit: int, window_seconds: int) -> RateLimitDecision:
        """Whether `key` is under `limit` now, without using a slot."""
        SlidingWindowRateLimiter._validate(limit, window_seconds)
        now = self._clock()
        with self._pool.connection() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*), MIN(hit_at) FROM rate_limit_hits WHERE bucket = %s AND hit_at > %s",
                (bucket_id(key), now - timedelta(seconds=window_seconds)),
            )
            count, oldest = cur.fetchone()
        return _decision(count, oldest, now=now, limit=limit, window_seconds=window_seconds)

    def hit(self, key: str, *, limit: int, window_seconds: int) -> RateLimitDecision:
        """Check and use one slot in one transaction. The advisory lock makes two requests for the
        same bucket take turns, so both cannot see "0 used" and both get in."""
        SlidingWindowRateLimiter._validate(limit, window_seconds)
        now = self._clock()
        bucket = bucket_id(key)
        with self._pool.connection() as conn, conn.transaction(), conn.cursor() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (bucket,))
            cur.execute(
                "DELETE FROM rate_limit_hits WHERE bucket = %s AND hit_at <= %s",
                (bucket, now - timedelta(seconds=window_seconds)),
            )
            cur.execute("SELECT COUNT(*), MIN(hit_at) FROM rate_limit_hits WHERE bucket = %s", (bucket,))
            count, oldest = cur.fetchone()
            if count >= limit:
                return _decision(count, oldest, now=now, limit=limit, window_seconds=window_seconds)
            cur.execute("INSERT INTO rate_limit_hits (bucket, hit_at) VALUES (%s, %s)", (bucket, now))
        return RateLimitDecision(allowed=True, retry_after=0, remaining=limit - count - 1, limit=limit)

    def record(self, key: str, *, window_seconds: int) -> None:
        SlidingWindowRateLimiter._validate(1, window_seconds)
        with self._pool.connection() as conn, conn.transaction(), conn.cursor() as cur:
            cur.execute("INSERT INTO rate_limit_hits (bucket, hit_at) VALUES (%s, %s)",
                        (bucket_id(key), self._clock()))

    def reset(self, key: str) -> None:
        with self._pool.connection() as conn, conn.transaction(), conn.cursor() as cur:
            cur.execute("DELETE FROM rate_limit_hits WHERE bucket = %s", (bucket_id(key),))

    def expire(self, older_than_seconds: int) -> int:
        """Delete every hit older than the window. Run at startup; returns rows removed."""
        with self._pool.connection() as conn, conn.transaction(), conn.cursor() as cur:
            cur.execute("DELETE FROM rate_limit_hits WHERE hit_at <= %s",
                        (self._clock() - timedelta(seconds=older_than_seconds),))
            return cur.rowcount
