"""Deployment behind the web's proxy (#80, docs/decisions/0016-deployment.md).

In production the browser talks only to the Vercel site, and web/src/proxy.ts forwards /api/v1/*
to Cloud Run with the visitor's IP in `x-mockmate-client-ip` and a shared secret in
`x-mockmate-proxy-key`. These tests pin the two promises that keeps:

1. The rules stay the same: a guest gets 1 session per 24 hours *per visitor*, signed-in users have
   no session limit. Behind the proxy every request comes from Vercel, so without the header all
   guests would share one cap.
2. The header is trusted only with the right secret, so calling Cloud Run directly with a made-up
   IP does not buy another guest session.

Plus the Neon-backed guest counter (src/db/rate_limits.py), which survives restarts.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from src.app import create_app
from src.db.rate_limits import PostgresRateLimiter, bucket_id
from src.services.auth import InMemoryUserStore

SECRET = "test-proxy-secret-0123456789abcdef"
NEW_SESSION = {"question_ids": ["two-sum"]}


def via_proxy(ip: str, key: str = SECRET) -> dict[str, str]:
    return {"x-mockmate-client-ip": ip, "x-mockmate-proxy-key": key}


@pytest.fixture()
def web(monkeypatch) -> TestClient:
    monkeypatch.setenv("MOCKMATE_PROXY_SECRET", SECRET)
    application = create_app()
    application.state.user_store = InMemoryUserStore()
    return TestClient(application)


def start(client: TestClient, headers: dict[str, str] | None = None) -> int:
    return client.post("/api/v1/sessions", json=NEW_SESSION, headers=headers or {}).status_code


# ---------------------------------------------------------------- the guest cap, per visitor


def test_each_visitor_behind_the_proxy_gets_their_own_guest_session(web):
    assert start(web, via_proxy("85.1.2.3")) == 201
    assert start(web, via_proxy("85.1.2.3")) == 429  # same visitor, same 24 hours
    assert start(web, via_proxy("91.4.5.6")) == 201  # another visitor is not blocked by the first


def test_a_wrong_or_missing_secret_means_the_ip_header_is_ignored(web):
    """Someone calling Cloud Run directly can send any header; without the secret they all count as
    the one address the request really came from, so inventing IPs gets nothing."""
    assert start(web, via_proxy("85.1.2.3", key="guess")) == 201
    assert start(web, via_proxy("91.4.5.6", key="guess")) == 429
    assert start(web, {"x-mockmate-client-ip": "100.7.8.9"}) == 429


def test_the_header_is_ignored_when_no_secret_is_configured(monkeypatch):
    monkeypatch.delenv("MOCKMATE_PROXY_SECRET", raising=False)
    client = TestClient(create_app())
    assert start(client, via_proxy("85.1.2.3", key="")) == 201
    assert start(client, via_proxy("91.4.5.6", key="")) == 429


def test_a_malformed_ip_is_not_used_as_a_key_even_with_the_secret(web):
    assert start(web, via_proxy("not-an-ip")) == 201
    assert start(web, via_proxy("also not an ip; DROP TABLE")) == 429  # both fall back to one address


def test_ipv6_visitors_are_counted_by_their_64_block(web):
    """A home connection gets a whole IPv6 /64 and can pick any address in it; a new address in the
    same block is the same visitor. A different block is a different visitor."""
    assert start(web, via_proxy("2a0b:6204:1:2:aaaa::1")) == 201
    assert start(web, via_proxy("2a0b:6204:1:2:ffff:ffff:ffff:ffff")) == 429
    assert start(web, via_proxy("2a0b:6204:1:3::1")) == 201


def test_visitor_address_keeps_ipv4_and_unwraps_ipv4_mapped_ipv6():
    from src.services.rate_limit import visitor_address

    assert visitor_address("85.1.2.3") == "85.1.2.3"
    assert visitor_address("::ffff:85.1.2.3") == "85.1.2.3"
    assert visitor_address("2a0b:6204:1:2:aaaa::1") == "2a0b:6204:1:2::/64"
    assert visitor_address("testclient") == "testclient"  # not an address: unchanged


def test_signed_in_users_have_no_session_limit_behind_the_proxy(web):
    headers = via_proxy("85.1.2.3")
    assert web.post("/api/v1/auth/register", headers=headers,
                    json={"name": "Nino", "email": "nino@example.com", "password": "long-enough-pw-1"}).status_code == 201
    assert web.post("/api/v1/auth/login", headers=headers,
                    json={"email": "nino@example.com", "password": "long-enough-pw-1"}).status_code == 200
    assert [start(web, headers) for _ in range(3)] == [201, 201, 201]


def test_sign_in_limits_also_count_per_visitor_behind_the_proxy(monkeypatch, web):
    monkeypatch.setenv("MOCKMATE_AUTH_RATE_LIMIT_IP", "2")
    wrong = {"email": "someone@example.com", "password": "wrong-password-123"}
    first = [web.post("/api/v1/auth/login", json=wrong, headers=via_proxy("85.1.2.3")).status_code for _ in range(3)]
    other = web.post("/api/v1/auth/login", json=wrong, headers=via_proxy("91.4.5.6")).status_code
    assert first == [401, 401, 429]
    assert other == 401


# ---------------------------------------------------------------- the guest counter in Neon


class TableCursor:
    """Just enough of Postgres to run PostgresRateLimiter's statements against a list of rows."""

    def __init__(self, rows: list[tuple[str, datetime]], log: list[str]):
        self.rows, self.log, self.rowcount, self._result = rows, log, 0, None

    def execute(self, sql: str, params=()):
        sql = " ".join(sql.split())
        self.log.append(sql)
        if sql.startswith("SELECT pg_advisory_xact_lock"):
            self._result = (None,)
        elif sql.startswith("SELECT COUNT(*), MIN(hit_at) FROM rate_limit_hits WHERE bucket = %s AND hit_at > %s"):
            self._result = self._count(lambda b, t: b == params[0] and t > params[1])
        elif sql.startswith("SELECT COUNT(*), MIN(hit_at) FROM rate_limit_hits WHERE bucket = %s"):
            self._result = self._count(lambda b, t: b == params[0])
        elif sql.startswith("INSERT INTO rate_limit_hits"):
            self.rows.append((params[0], params[1]))
        elif sql.startswith("DELETE FROM rate_limit_hits WHERE bucket = %s AND hit_at <= %s"):
            self._delete(lambda b, t: b == params[0] and t <= params[1])
        elif sql.startswith("DELETE FROM rate_limit_hits WHERE bucket = %s"):
            self._delete(lambda b, t: b == params[0])
        elif sql.startswith("DELETE FROM rate_limit_hits WHERE hit_at <= %s"):
            self._delete(lambda b, t: t <= params[0])
        else:
            raise AssertionError(f"unexpected SQL: {sql}")

    def _count(self, keep):
        times = [t for b, t in self.rows if keep(b, t)]
        return (len(times), min(times) if times else None)

    def _delete(self, drop):
        before = len(self.rows)
        self.rows[:] = [(b, t) for b, t in self.rows if not drop(b, t)]
        self.rowcount = before - len(self.rows)

    def fetchone(self):
        return self._result

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class TablePool:
    def __init__(self):
        self.rows: list[tuple[str, datetime]] = []
        self.log: list[str] = []
        self.transactions = 0

    @contextmanager
    def connection(self):
        pool = self

        class _Conn:
            @contextmanager
            def transaction(self):
                pool.transactions += 1
                yield

            def cursor(self):
                return TableCursor(pool.rows, pool.log)

        yield _Conn()


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.now


DAY = 24 * 60 * 60


def test_postgres_limiter_allows_one_guest_session_per_day_and_then_again():
    pool, clock = TablePool(), Clock()
    limiter = PostgresRateLimiter(pool, clock=clock)
    key = "guest-session:ip:85.1.2.3"

    assert limiter.hit(key, limit=1, window_seconds=DAY).allowed
    blocked = limiter.hit(key, limit=1, window_seconds=DAY)
    assert not blocked.allowed and blocked.retry_after == DAY

    clock.now += timedelta(hours=23)
    assert not limiter.check(key, limit=1, window_seconds=DAY).allowed
    assert limiter.check(key, limit=1, window_seconds=DAY).retry_after == 60 * 60

    clock.now += timedelta(hours=1, seconds=1)
    assert limiter.check(key, limit=1, window_seconds=DAY).allowed
    assert limiter.hit(key, limit=1, window_seconds=DAY).allowed
    assert len(pool.rows) == 1, "the old hit was deleted when the bucket was used again"


def test_postgres_limiter_check_does_not_use_a_slot_and_buckets_are_separate():
    limiter = PostgresRateLimiter(TablePool(), clock=Clock())
    for _ in range(3):
        assert limiter.check("guest-session:ip:85.1.2.3", limit=1, window_seconds=DAY).allowed
    assert limiter.hit("guest-session:ip:85.1.2.3", limit=1, window_seconds=DAY).allowed
    assert limiter.hit("guest-session:ip:91.4.5.6", limit=1, window_seconds=DAY).allowed


def test_postgres_limiter_hit_locks_the_bucket_inside_one_transaction():
    pool = TablePool()
    PostgresRateLimiter(pool, clock=Clock()).hit("k", limit=1, window_seconds=DAY)
    assert pool.transactions == 1
    assert pool.log[0].startswith("SELECT pg_advisory_xact_lock")


def test_postgres_limiter_stores_a_keyed_hash_never_the_ip(monkeypatch):
    pool = TablePool()
    limiter = PostgresRateLimiter(pool, clock=Clock())
    limiter.hit("guest-session:ip:85.1.2.3", limit=1, window_seconds=DAY)
    stored = pool.rows[0][0]
    assert "85.1.2.3" not in stored and len(stored) == 64
    monkeypatch.setenv("MOCKMATE_PROXY_SECRET", SECRET)
    assert bucket_id("guest-session:ip:85.1.2.3") != stored, "with a secret the hash is keyed by it"


def test_postgres_limiter_reset_record_and_startup_expiry():
    pool, clock = TablePool(), Clock()
    limiter = PostgresRateLimiter(pool, clock=clock)
    limiter.record("a", window_seconds=DAY)
    limiter.hit("b", limit=5, window_seconds=DAY)
    limiter.reset("a")
    assert len(pool.rows) == 1
    clock.now += timedelta(days=2)
    limiter.hit("c", limit=5, window_seconds=DAY)
    assert limiter.expire(DAY) == 1  # "b" is two days old; "c" is new
    assert len(pool.rows) == 1


def test_postgres_limiter_rejects_bad_limits_like_the_memory_one():
    limiter = PostgresRateLimiter(TablePool(), clock=Clock())
    with pytest.raises(ValueError):
        limiter.hit("k", limit=0, window_seconds=DAY)
    with pytest.raises(ValueError):
        limiter.check("k", limit=1, window_seconds=0)
