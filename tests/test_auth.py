"""Accounts and sign-in (AC11, docs/decisions/0015-email-password-auth.md). Keyless: in-memory
store for the API, a fake connection pool for the Postgres store."""
from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from psycopg import errors

from src.api.v1.auth import COOKIE
from src.app import app
from src.db.users import PostgresUserStore
from src.services import auth
from src.services.auth import EmailTaken, InMemoryUserStore, hash_password, token_hash, verify_password
from src.services.rate_limit import SlidingWindowRateLimiter
from test_postgres_store import FakePool

PASSWORD = "correct horse battery"
ALICE = {"name": "Alice Example", "email": "Alice@Example.com", "password": PASSWORD}


@pytest.fixture()
def store(monkeypatch) -> InMemoryUserStore:
    fresh = InMemoryUserStore()
    monkeypatch.setattr(app.state, "user_store", fresh)
    monkeypatch.setattr(app.state, "auth_rate_limiter", SlidingWindowRateLimiter())
    return fresh


@pytest.fixture()
def web(store) -> TestClient:
    return TestClient(app)


def register(web: TestClient, **overrides):
    return web.post("/api/v1/auth/register", json={**ALICE, **overrides})


def sign_in(web: TestClient, email: str = ALICE["email"], password: str = PASSWORD):
    return web.post("/api/v1/auth/login", json={"email": email, "password": password})


# ---------------------------------------------------------------- register


def test_register_creates_the_account_but_does_not_sign_in(web, store):
    resp = register(web)
    assert resp.status_code == 201
    body = resp.json()
    assert set(body) == {"id", "name", "email"}
    assert body["email"] == "alice@example.com" and body["name"] == "Alice Example"
    assert "set-cookie" not in resp.headers and store._sessions == {}
    assert web.get("/api/v1/auth/me").status_code == 401


def test_after_registering_the_person_signs_in_with_the_same_email_and_password(web):
    created = register(web).json()
    resp = sign_in(web)
    assert resp.status_code == 200 and resp.json() == created
    assert web.get("/api/v1/auth/me").json() == created


def test_the_session_cookie_is_httponly_samesite_lax_and_lasts_seven_days(web):
    register(web)
    cookie = sign_in(web).headers["set-cookie"]
    assert cookie.startswith(f"{COOKIE}=")
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie and "Path=/" in cookie
    assert f"Max-Age={7 * 24 * 3600}" in cookie
    assert "Secure" not in cookie


def test_the_cookie_is_secure_when_configured(web, monkeypatch):
    monkeypatch.setenv("MOCKMATE_COOKIE_SECURE", "true")
    register(web)
    assert "Secure" in sign_in(web).headers["set-cookie"]


def test_one_account_per_email_whatever_the_case(web):
    assert register(web).status_code == 201
    again = register(web, email="  ALICE@example.COM ")
    assert again.status_code == 409
    assert again.json() == {"error": "An account with this email already exists. Sign in instead.", "field": "email"}


@pytest.mark.parametrize("override, field, message", [
    ({"password": "elevenchars"}, "password", "Use at least 12 characters."),
    ({"email": "not-an-email"}, "email", "Enter a valid email address."),
    ({"name": "   "}, "name", "Enter your name."),
])
def test_bad_input_names_the_field_and_says_what_to_do(web, override, field, message):
    resp = register(web, **override)
    assert resp.status_code == 422
    assert resp.json() == {"error": message, "field": field}
    assert web.get("/api/v1/auth/me").status_code == 401


@pytest.mark.parametrize("payload, field", [
    ({**ALICE, "user_id": "u-1"}, "user_id"),
    ({**ALICE, "password": "x" * 257}, "password"),
    ({"name": "A", "email": "a@b.co"}, "password"),
])
def test_the_wrong_shape_is_a_422_in_the_team_error_shape(web, payload, field):
    resp = web.post("/api/v1/auth/register", json=payload)
    assert resp.status_code == 422 and resp.json()["field"] == field


# ---------------------------------------------------------------- login and logout


def test_login_with_the_right_password_signs_in(web):
    register(web)
    other = TestClient(app)
    resp = other.post("/api/v1/auth/login", json={"email": "ALICE@example.com", "password": PASSWORD})
    assert resp.status_code == 200 and resp.json()["email"] == "alice@example.com"
    assert other.get("/api/v1/auth/me").status_code == 200


def test_a_wrong_password_and_an_unknown_email_get_the_same_answer(web):
    register(web)
    wrong = web.post("/api/v1/auth/login", json={"email": ALICE["email"], "password": "not the password"})
    unknown = web.post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": PASSWORD})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json() == {"error": "Email or password is incorrect.", "field": "password"}
    assert "set-cookie" not in wrong.headers


def test_logout_ends_the_session_on_the_server_not_only_in_the_browser(web):
    register(web)
    sign_in(web)
    token = web.cookies[COOKIE]
    resp = web.post("/api/v1/auth/logout")
    assert resp.status_code == 204
    assert f'{COOKIE}=""' in resp.headers["set-cookie"] or "Max-Age=0" in resp.headers["set-cookie"]
    # Even if the browser kept the old cookie, the server no longer accepts it.
    stale = TestClient(app, cookies={COOKIE: token})
    assert stale.get("/api/v1/auth/me").status_code == 401


def test_a_session_past_its_lifetime_is_refused(web, monkeypatch):
    register(web)
    sign_in(web)
    assert web.get("/api/v1/auth/me").status_code == 200
    later = auth.now() + timedelta(days=7, seconds=1)
    monkeypatch.setattr(auth, "now", lambda: later)
    assert web.get("/api/v1/auth/me").status_code == 401


def test_me_without_a_cookie_is_401(web):
    resp = web.get("/api/v1/auth/me")
    assert resp.status_code == 401 and resp.json()["field"] == "session"


# ---------------------------------------------------------------- what is stored


def test_the_password_is_stored_only_as_a_salted_scrypt_hash(web, store):
    register(web)
    register(web, email="bob@example.com", name="Bob")
    _, alice_hash = store.find_by_email("alice@example.com")
    _, bob_hash = store.find_by_email("bob@example.com")
    assert alice_hash.startswith("scrypt$") and PASSWORD not in alice_hash
    assert alice_hash != bob_hash  # same password, different salts
    assert verify_password(PASSWORD, alice_hash) and not verify_password("wrong", alice_hash)


def test_the_server_keeps_only_a_hash_of_the_session_token(web, store):
    register(web)
    sign_in(web)
    token = web.cookies[COOKIE]
    assert token not in store._sessions
    assert token_hash(token) in store._sessions


def test_verify_password_refuses_a_malformed_hash():
    assert not verify_password(PASSWORD, "plain-text-password")
    assert not verify_password(PASSWORD, "bcrypt$1$2$3$x$y")


def test_the_web_origin_may_send_the_cookie():
    resp = TestClient(app).options(
        "/api/v1/auth/login",
        headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "POST"},
    )
    assert resp.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert resp.headers["access-control-allow-credentials"] == "true"


# ---------------------------------------------------------------- the Postgres store


def test_postgres_store_writes_the_hash_never_the_password():
    pool = FakePool()
    user = PostgresUserStore(pool).create_user(email="a@b.co", name="A", password_hash=hash_password(PASSWORD))
    sql, params = pool.cursor.executed[-1]
    assert sql.startswith("INSERT INTO users") and user.id in params
    assert PASSWORD not in " ".join(str(p) for p in params)


def test_postgres_store_turns_a_unique_violation_into_email_taken():
    class Duplicate(FakePool):
        def __init__(self):
            super().__init__()

            def boom(sql, params=None):
                raise errors.UniqueViolation("duplicate key value violates unique constraint")

            self.cursor.execute = boom

    with pytest.raises(EmailTaken):
        PostgresUserStore(Duplicate()).create_user(email="a@b.co", name="A", password_hash="h")


def test_postgres_store_reads_sessions_only_before_they_expire():
    now = auth.now()
    pool = FakePool(responses=[("u1", "a@b.co", "A", now)])
    user = PostgresUserStore(pool).user_for_session("hash", now)
    sql, params = pool.cursor.executed[-1]
    assert "s.expires_at > %s" in sql and params == ("hash", now)
    assert user is not None and user.email == "a@b.co"


def test_postgres_store_expire_deletes_old_sessions():
    pool = FakePool(responses=[{"rowcount": 3}])
    assert PostgresUserStore(pool).expire() == 3
    assert pool.cursor.executed[-1][0].startswith("DELETE FROM auth_sessions WHERE expires_at <=")


# ---------------------------------------------------------------- failures the browser can read


class BrokenStore(InMemoryUserStore):
    """A database that is down: every call fails."""

    def find_by_email(self, email):
        raise RuntimeError("connection refused to db at 10.0.0.1, user alice@example.com")

    create_user = user_for_session = find_by_email


def test_an_unexpected_failure_is_a_503_the_browser_can_read(monkeypatch, caplog):
    monkeypatch.setattr(app.state, "user_store", BrokenStore())
    resp = TestClient(app, raise_server_exceptions=False).post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": PASSWORD},
        headers={"Origin": "http://localhost:3000"},
    )
    assert resp.status_code == 503
    assert resp.json() == {"error": "Sign-in is unavailable right now. Try again in a moment."}
    # Answered inside the app, so the CORS middleware added its header and the page can show it.
    assert resp.headers["access-control-allow-origin"] == "http://localhost:3000"
    # The log names the endpoint and the error type, never the message (it quoted an email).
    assert "/api/v1/auth/login (RuntimeError)" in caplog.text
    assert "alice@example.com" not in caplog.text


def test_validation_errors_still_get_the_usual_422(web):
    resp = web.post("/api/v1/auth/login", json={"email": "a@b.co"})
    assert resp.status_code == 422 and resp.json()["field"] == "password"


@pytest.mark.parametrize("length", [12, 13, 64])
def test_a_password_of_twelve_or_more_characters_is_accepted_and_signs_in(web, length):
    """The rule is "at least 12": 12 itself counts, and longer is always fine."""
    password = "p" * length
    assert register(web, password=password).status_code == 201
    assert sign_in(web, password=password).status_code == 200


# ---------------------------------------------------------------- deleting the account (Milestone 2 B3)


def delete_account(web: TestClient, password: str = PASSWORD):
    # DELETE with a JSON body: TestClient.delete takes no body, so use request().
    return web.request("DELETE", "/api/v1/auth/me", json={"password": password})


def test_deleting_the_account_removes_it_and_every_sign_in_session(web, store):
    register(web)
    sign_in(web)
    other_browser = TestClient(app)
    other_browser.post("/api/v1/auth/login", json={"email": ALICE["email"], "password": PASSWORD})
    assert len(store._sessions) == 2

    resp = delete_account(web)
    assert resp.status_code == 204 and resp.content == b""
    assert store._users == {} and store._sessions == {}             # the cascade: both sessions gone
    assert other_browser.get("/api/v1/auth/me").status_code == 401  # signed out everywhere
    assert sign_in(web).status_code == 401                           # the account no longer exists


def test_deleting_the_account_clears_the_session_cookie(web):
    register(web)
    sign_in(web)
    cookie = delete_account(web).headers["set-cookie"]
    assert cookie.startswith(f'{COOKIE}=""') and "Max-Age=0" in cookie
    assert "HttpOnly" in cookie and "Path=/" in cookie
    assert web.get("/api/v1/auth/me").status_code == 401


def test_a_wrong_password_deletes_nothing(web, store):
    register(web)
    sign_in(web)
    resp = delete_account(web, password="not my password at all")
    assert resp.status_code == 401
    assert resp.json() == {"error": "That password is incorrect. Your account was not deleted.", "field": "password"}
    assert "set-cookie" not in resp.headers
    assert len(store._users) == 1 and len(store._sessions) == 1
    assert web.get("/api/v1/auth/me").status_code == 200            # still signed in


def test_deleting_without_signing_in_is_401(web, store):
    register(web)
    resp = delete_account(web)
    assert resp.status_code == 401 and resp.json()["field"] == "session"
    assert len(store._users) == 1


def test_a_password_alone_cannot_delete_someone_else(web, store):
    """The session says whose account it is; a password typed for another account does nothing."""
    register(web)
    register(web, name="Bob", email="bob@example.com", password="bob's long password")
    sign_in(web)                                                     # signed in as Alice
    resp = delete_account(web, password="bob's long password")
    assert resp.status_code == 401
    assert len(store._users) == 2


def test_the_password_is_required_to_delete(web, store):
    register(web)
    sign_in(web)
    resp = web.request("DELETE", "/api/v1/auth/me", json={})
    assert resp.status_code == 422 and resp.json()["field"] == "password"
    assert len(store._users) == 1


def test_the_same_email_can_register_again_after_deletion(web):
    register(web)
    sign_in(web)
    delete_account(web)
    assert register(web).status_code == 201


def test_postgres_store_deletes_the_user_and_lets_the_cascade_take_the_sessions():
    pool = FakePool(responses=[{"rowcount": 1}])
    assert PostgresUserStore(pool).delete_user("u1") is True
    assert pool.cursor.executed[-1] == ("DELETE FROM users WHERE id = %s", ("u1",))
    assert pool.transactions == 1


def test_postgres_store_reports_when_there_was_no_such_user():
    assert PostgresUserStore(FakePool(responses=[{"rowcount": 0}])).delete_user("nobody") is False


def test_the_schema_cascades_sign_in_sessions_when_a_user_is_deleted():
    """delete_user relies on this line of src/db/schema.sql; if it changed, sessions would outlive the account."""
    from pathlib import Path

    schema = (Path(__file__).resolve().parents[1] / "src" / "db" / "schema.sql").read_text(encoding="utf-8")
    assert "user_id             TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE" in schema


# ---------------------------------------------------------------- SameSite, configurable


@pytest.mark.parametrize("env, secure, expected", [
    ({}, False, "SameSite=lax"),
    ({"MOCKMATE_COOKIE_SAMESITE": "strict"}, False, "SameSite=strict"),
    ({"MOCKMATE_COOKIE_SAMESITE": "none", "MOCKMATE_COOKIE_SECURE": "true"}, True, "SameSite=none"),
    ({"MOCKMATE_COOKIE_SAMESITE": "none"}, False, "SameSite=lax"),       # None without Secure: browsers drop it
    ({"MOCKMATE_COOKIE_SAMESITE": "sideways"}, False, "SameSite=lax"),   # unknown value: the safe default
])
def test_the_cookie_samesite_comes_from_the_environment(web, monkeypatch, env, secure, expected):
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    register(web)
    cookie = sign_in(web).headers["set-cookie"]
    assert expected in cookie
    assert ("Secure" in cookie) is secure


# ---------------------------------------------------------------- startup


def test_a_failed_startup_expiry_still_closes_the_database_pool(monkeypatch):
    import src.app as app_module
    from src.db.postgres import PostgresSessionStore

    class Down(FakePool):
        def __init__(self):
            super().__init__()

            def boom(sql, params=None):
                raise RuntimeError("database went away during startup")

            self.cursor.execute = boom

    pool = Down()
    monkeypatch.setattr(app_module, "create_store", lambda: PostgresSessionStore(pool))
    with pytest.raises(RuntimeError, match="went away"):
        with TestClient(app):
            pass
    assert pool.closed
    assert not isinstance(app.state.user_store, PostgresUserStore)      # the previous store is back
