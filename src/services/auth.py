"""Accounts and sign-in: email and password only (AC11, docs/decisions/0015-email-password-auth.md).

- Passwords are hashed with the standard library's scrypt (a per-user random salt, a memory-hard
  key derivation) and compared in constant time. The password itself is never stored or logged.
- A sign-in session is a random token in an httpOnly cookie. The server keeps only the SHA-256 of
  that token, so a database leak does not hand out working sign-ins. Sessions last
  MOCKMATE_AUTH_SESSION_DAYS (default 7); signing out deletes the row.
- Deleting the account needs the sign-in cookie and the password again; it removes the user and
  every sign-in session of theirs (docs/state-contract.md, "An account").
- Nothing else: no email sending, no password reset, no third-party sign-in.

No new dependency: hashlib, hmac, secrets.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
import secrets
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol

from src.llm import TBILISI

# scrypt cost: 2**14 iterations, block size 8, one lane (~16 MiB, tens of milliseconds per hash).
SCRYPT_N, SCRYPT_R, SCRYPT_P, SCRYPT_DKLEN = 2**14, 8, 1, 64
MIN_PASSWORD = 12
MAX_PASSWORD = 256
DEFAULT_SESSION_DAYS = 7
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def now() -> datetime:
    return datetime.now(TBILISI)


def session_lifetime() -> timedelta:
    raw = (os.environ.get("MOCKMATE_AUTH_SESSION_DAYS") or "").strip()
    days = int(raw) if raw else DEFAULT_SESSION_DAYS
    if days <= 0:
        raise ValueError(f"MOCKMATE_AUTH_SESSION_DAYS must be positive, got {days}")
    return timedelta(days=days)


# ---------------------------------------------------------------- passwords and tokens


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def hash_password(password: str) -> str:
    """'scrypt$n$r$p$salt$hash', all that is needed to verify later, and nothing that reveals the password."""
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=SCRYPT_DKLEN)
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${_b64(salt)}${_b64(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt_b64, digest_b64 = stored.split("$")
        if scheme != "scrypt":
            return False
        salt, expected = base64.b64decode(salt_b64), base64.b64decode(digest_b64)
        actual = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=int(n), r=int(r), p=int(p), dklen=len(expected))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


# Verified against when an email is unknown, so a wrong email costs the same time as a wrong password.
_DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def user_hash(user_id: str) -> str:
    """One-way SHA-256 of a user id for session ownership (never store raw user ids in sessions)."""
    return hashlib.sha256(f"mockmate-user:{user_id}".encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- users and their store


@dataclass(frozen=True)
class User:
    id: str
    email: str
    name: str
    created_at: datetime


class EmailTaken(Exception):
    """An account with this email already exists."""


class InvalidCredentials(Exception):
    """The email or the password is wrong. Deliberately not saying which."""


class NotSignedIn(Exception):
    """No valid sign-in session came with the request."""


class AuthInputError(ValueError):
    """Input that has the right shape but not an acceptable value. `field` names it."""

    def __init__(self, message: str, field: str) -> None:
        super().__init__(message)
        self.field = field


class UserStore(Protocol):
    def create_user(self, *, email: str, name: str, password_hash: str) -> User: ...
    def find_by_email(self, email: str) -> tuple[User, str] | None: ...
    def create_session(self, *, token_hash: str, user_id: str, expires_at: datetime) -> None: ...
    def user_for_session(self, token_hash: str, at: datetime) -> User | None: ...
    def delete_session(self, token_hash: str) -> None: ...
    def delete_user(self, user_id: str) -> bool: ...


class InMemoryUserStore:
    """Keyless dev and tests. The Postgres version is src/db/users.py."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._users: dict[str, tuple[User, str]] = {}          # email -> (user, password hash)
        self._sessions: dict[str, tuple[str, datetime]] = {}   # token hash -> (user id, expires at)

    def create_user(self, *, email: str, name: str, password_hash: str) -> User:
        with self._lock:
            if email in self._users:
                raise EmailTaken(email)
            user = User(id=uuid.uuid4().hex, email=email, name=name, created_at=now())
            self._users[email] = (user, password_hash)
            return user

    def find_by_email(self, email: str) -> tuple[User, str] | None:
        with self._lock:
            return self._users.get(email)

    def create_session(self, *, token_hash: str, user_id: str, expires_at: datetime) -> None:
        with self._lock:
            self._sessions[token_hash] = (user_id, expires_at)

    def user_for_session(self, token_hash: str, at: datetime) -> User | None:
        with self._lock:
            found = self._sessions.get(token_hash)
            if found is None or found[1] <= at:
                return None
            return next((u for u, _ in self._users.values() if u.id == found[0]), None)

    def delete_session(self, token_hash: str) -> None:
        with self._lock:
            self._sessions.pop(token_hash, None)

    def delete_user(self, user_id: str) -> bool:
        """Remove the account and, like Postgres's ON DELETE CASCADE, every sign-in session of it."""
        with self._lock:
            email = next((e for e, (u, _) in self._users.items() if u.id == user_id), None)
            if email is None:
                return False
            del self._users[email]
            for token in [t for t, (uid, _) in self._sessions.items() if uid == user_id]:
                del self._sessions[token]
            return True


# ---------------------------------------------------------------- the operations


def normalize_email(email: str) -> str:
    return email.strip().lower()


def _start_session(store: UserStore, user: User, at: datetime) -> str:
    token = new_token()
    store.create_session(token_hash=token_hash(token), user_id=user.id, expires_at=at + session_lifetime())
    return token


def register(store: UserStore, *, name: str, email: str, password: str) -> User:
    """Create an account. It does not sign in: the person signs in next, with the email and password."""
    name = " ".join(name.split())
    email = normalize_email(email)
    if not name:
        raise AuthInputError("Enter your name.", "name")
    if not EMAIL.fullmatch(email):
        raise AuthInputError("Enter a valid email address.", "email")
    if len(password) < MIN_PASSWORD:
        raise AuthInputError(f"Use at least {MIN_PASSWORD} characters.", "password")
    return store.create_user(email=email, name=name, password_hash=hash_password(password))


def login(store: UserStore, *, email: str, password: str) -> tuple[User, str]:
    found = store.find_by_email(normalize_email(email))
    if found is None:
        verify_password(password, _DUMMY_HASH)
        raise InvalidCredentials()
    user, stored = found
    if not verify_password(password, stored):
        raise InvalidCredentials()
    return user, _start_session(store, user, now())


def current_user(store: UserStore, token: str | None) -> User | None:
    if not token:
        return None
    return store.user_for_session(token_hash(token), now())


def logout(store: UserStore, token: str | None) -> None:
    if token:
        store.delete_session(token_hash(token))


def delete_account(store: UserStore, token: str | None, password: str) -> User:
    """Delete the signed-in person's account, after they confirm with their password.

    Needs both: the session says who is asking, the password proves it is really them (a cookie
    left on a shared computer is not enough). The account row goes, and its sign-in sessions with
    it. Raises NotSignedIn without a valid session, InvalidCredentials for a wrong password.
    Returns the deleted User so callers can clean up owned ephemeral sessions.
    """
    user = current_user(store, token)
    if user is None:
        raise NotSignedIn()
    found = store.find_by_email(user.email)
    if found is None or not verify_password(password, found[1]):
        raise InvalidCredentials()
    store.delete_user(user.id)
    return user


# One store per process for keyless dev and CI; app startup swaps in Postgres when DATABASE_URL is set.
USER_STORE = InMemoryUserStore()
