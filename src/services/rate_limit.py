"""Production sliding-window rate limiter for authentication endpoints (AC11, Milestone 2 B2).

Defends against password brute-forcing and `hashlib.scrypt` CPU/RAM exhaustion before password
hashing ever runs:
  - True sliding window (`deque` of monotonic timestamps) avoids fixed-window boundary bursts.
  - Thread-safe (`threading.Lock`) and bounded memory (`max_keys`, evicting expired/stalest
    buckets so random-IP or random-email floods cannot OOM a replica).
  - Dual-key strategy: per-IP bucket stops spraying/DoS; per-hashed-email bucket stops
    distributed credential stuffing without storing plaintext emails in memory or logs.
  - `RateLimiter` Protocol keeps a clean drop-in boundary if we later back it with Redis/Postgres.
"""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import math
import os
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Callable, Protocol

from fastapi import Request

DEFAULT_WINDOW_SECONDS = 60
DEFAULT_IP_LIMIT = 20
DEFAULT_ACCOUNT_LIMIT = 10
DEFAULT_GUEST_SESSION_WINDOW_SECONDS = 24 * 60 * 60
DEFAULT_GUEST_SESSION_LIMIT = 1
DEFAULT_MAX_KEYS = 10_000


def _positive_int(name: str, default: int) -> int:
    raw = (os.environ.get(name) or "").strip()
    if not raw:
        return default
    value = int(raw)
    if value <= 0:
        raise ValueError(f"{name} must be positive, got {value}")
    return value


@dataclass(frozen=True)
class AuthRateLimits:
    window_seconds: int
    ip_limit: int
    account_limit: int


def auth_rate_limits() -> AuthRateLimits:
    """Resolve auth rate-limit configuration from env vars (fail-loud on invalid values)."""
    return AuthRateLimits(
        window_seconds=_positive_int("MOCKMATE_AUTH_RATE_LIMIT_WINDOW_S", DEFAULT_WINDOW_SECONDS),
        ip_limit=_positive_int("MOCKMATE_AUTH_RATE_LIMIT_IP", DEFAULT_IP_LIMIT),
        account_limit=_positive_int("MOCKMATE_AUTH_RATE_LIMIT_ACCOUNT", DEFAULT_ACCOUNT_LIMIT),
    )


@dataclass(frozen=True)
class GuestSessionRateLimits:
    window_seconds: int
    ip_limit: int


def guest_session_rate_limits() -> GuestSessionRateLimits:
    """Resolve guest session creation limit from env vars (default: 1 session per 24h per IP)."""
    return GuestSessionRateLimits(
        window_seconds=_positive_int(
            "MOCKMATE_GUEST_SESSION_WINDOW_S", DEFAULT_GUEST_SESSION_WINDOW_SECONDS
        ),
        ip_limit=_positive_int("MOCKMATE_GUEST_SESSION_LIMIT", DEFAULT_GUEST_SESSION_LIMIT),
    )


@dataclass(frozen=True)
class RateLimitDecision:
    allowed: bool
    retry_after: int
    remaining: int
    limit: int


class RateLimiter(Protocol):
    def check(self, key: str, *, limit: int, window_seconds: int) -> RateLimitDecision: ...
    def hit(self, key: str, *, limit: int, window_seconds: int) -> RateLimitDecision: ...
    def record(self, key: str, *, window_seconds: int) -> None: ...
    def reset(self, key: str) -> None: ...


class SlidingWindowRateLimiter:
    """Thread-safe, bounded-memory in-memory sliding-window rate limiter."""

    def __init__(
        self,
        *,
        max_keys: int = DEFAULT_MAX_KEYS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if max_keys <= 0:
            raise ValueError(f"max_keys must be positive, got {max_keys}")
        self._max_keys = max_keys
        self._clock = clock
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = {}

    @staticmethod
    def _validate(limit: int, window_seconds: int) -> None:
        if limit <= 0:
            raise ValueError(f"limit must be positive, got {limit}")
        if window_seconds <= 0:
            raise ValueError(f"window_seconds must be positive, got {window_seconds}")

    def _prune(self, dq: deque[float], cutoff: float) -> None:
        while dq and dq[0] <= cutoff:
            dq.popleft()

    def _ensure_capacity(self, cutoff: float) -> None:
        if len(self._buckets) < self._max_keys:
            return
        # First sweep expired buckets; if still full, evict the bucket with the oldest last hit.
        stale = [k for k, dq in self._buckets.items() if not dq or dq[-1] <= cutoff]
        for k in stale:
            del self._buckets[k]
        if len(self._buckets) >= self._max_keys:
            oldest_key = min(self._buckets, key=lambda k: self._buckets[k][-1])
            del self._buckets[oldest_key]

    def _decision(
        self, dq: deque[float], *, now: float, limit: int, window_seconds: int
    ) -> RateLimitDecision:
        count = len(dq)
        if count >= limit:
            retry_after = max(1, math.ceil((dq[0] + window_seconds) - now))
            return RateLimitDecision(allowed=False, retry_after=retry_after, remaining=0, limit=limit)
        return RateLimitDecision(allowed=True, retry_after=0, remaining=limit - count, limit=limit)

    def check(self, key: str, *, limit: int, window_seconds: int) -> RateLimitDecision:
        """Inspect whether `key` is currently under `limit` without consuming a slot."""
        self._validate(limit, window_seconds)
        now = self._clock()
        cutoff = now - window_seconds
        with self._lock:
            dq = self._buckets.get(key)
            if dq is None:
                return RateLimitDecision(allowed=True, retry_after=0, remaining=limit, limit=limit)
            self._prune(dq, cutoff)
            if not dq:
                del self._buckets[key]
                return RateLimitDecision(allowed=True, retry_after=0, remaining=limit, limit=limit)
            return self._decision(dq, now=now, limit=limit, window_seconds=window_seconds)

    def hit(self, key: str, *, limit: int, window_seconds: int) -> RateLimitDecision:
        """Atomically check and consume one slot if allowed."""
        self._validate(limit, window_seconds)
        now = self._clock()
        cutoff = now - window_seconds
        with self._lock:
            dq = self._buckets.get(key)
            if dq is not None:
                self._prune(dq, cutoff)
                if not dq:
                    del self._buckets[key]
                    dq = None
            if dq is not None and len(dq) >= limit:
                return self._decision(dq, now=now, limit=limit, window_seconds=window_seconds)
            if dq is None:
                self._ensure_capacity(cutoff)
                dq = deque()
                self._buckets[key] = dq
            dq.append(now)
            return RateLimitDecision(
                allowed=True, retry_after=0, remaining=limit - len(dq), limit=limit
            )

    def record(self, key: str, *, window_seconds: int) -> None:
        """Record an event (e.g. a failed login) into `key`'s sliding window."""
        self._validate(1, window_seconds)
        now = self._clock()
        cutoff = now - window_seconds
        with self._lock:
            dq = self._buckets.get(key)
            if dq is None:
                self._ensure_capacity(cutoff)
                dq = deque()
                self._buckets[key] = dq
            else:
                self._prune(dq, cutoff)
            dq.append(now)

    def reset(self, key: str) -> None:
        """Clear a bucket (e.g. after a successful login)."""
        with self._lock:
            self._buckets.pop(key, None)


def account_bucket_key(email: str) -> str:
    """Hashed account key so plaintext emails never sit in rate-limiter state or logs."""
    digest = hashlib.sha256(email.strip().lower().encode("utf-8")).hexdigest()[:16]
    return f"acct:{digest}"


def _trust_proxy_headers() -> bool:
    return (os.environ.get("MOCKMATE_TRUST_PROXY_HEADERS") or "").strip().lower() in {
        "1",
        "true",
        "yes",
    }


PROXY_CLIENT_IP_HEADER = "x-mockmate-client-ip"
PROXY_KEY_HEADER = "x-mockmate-proxy-key"


def proxy_secret() -> str:
    """MOCKMATE_PROXY_SECRET: shared only by the web's proxy (web/src/proxy.ts) and this API."""
    return (os.environ.get("MOCKMATE_PROXY_SECRET") or "").strip()


def _proxied_client_ip(request: Request) -> str | None:
    """The visitor's IP as our own web proxy reports it, or None if the request did not come
    through that proxy: the header counts only next to the right secret, so a caller who reaches
    the API directly cannot pick their own IP (docs/deploy.md, #80)."""
    secret = proxy_secret()
    if not secret:
        return None
    given = request.headers.get(PROXY_KEY_HEADER, "")
    if not hmac.compare_digest(given.encode("utf-8"), secret.encode("utf-8")):
        return None
    try:
        return str(ipaddress.ip_address(request.headers.get(PROXY_CLIENT_IP_HEADER, "").strip()))
    except ValueError:
        return None


IPV6_VISITOR_PREFIX = 64


def visitor_address(ip: str) -> str:
    """The address a visitor is counted by. IPv4 as is. IPv6 by its /64 network: one home or phone
    connection gets a whole /64 and its devices rotate addresses inside it, so counting exact IPv6
    addresses would let anyone start a new guest session from a new address in the same block."""
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    if isinstance(address, ipaddress.IPv6Address):
        if address.ipv4_mapped is not None:
            return str(address.ipv4_mapped)
        return str(ipaddress.ip_network(f"{address}/{IPV6_VISITOR_PREFIX}", strict=False))
    return str(address)


def client_ip(request: Request) -> str:
    """Resolve the caller's address safely, as counted for rate limits (see `visitor_address`).

    Behind the web's proxy (Vercel → Cloud Run), the visitor's IP arrives in
    `x-mockmate-client-ip`, trusted only with the matching `x-mockmate-proxy-key`.

    Otherwise ignores `X-Forwarded-For` by default so clients cannot spoof random IPs to bypass
    rate limits. When `MOCKMATE_TRUST_PROXY_HEADERS=true` (behind a single trusted reverse proxy such
    as Cloud Run's front end), reads the *rightmost* `X-Forwarded-For` entry appended by that
    proxy rather than the client-controlled leftmost entry.
    """
    proxied = _proxied_client_ip(request)
    if proxied is not None:
        return visitor_address(proxied)
    if _trust_proxy_headers():
        forwarded = request.headers.get("x-forwarded-for", "")
        hops = [part.strip() for part in forwarded.split(",") if part.strip()]
        if hops:
            return visitor_address(hops[-1])
    if request.client and request.client.host:
        return visitor_address(request.client.host)
    return "unknown"
