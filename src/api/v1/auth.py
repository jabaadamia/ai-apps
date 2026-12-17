"""Register, sign in, sign out, who am I, and delete my account (AC11,
docs/decisions/0015-email-password-auth.md).

The sign-in session travels in an httpOnly cookie, so browser JavaScript never sees the token.
SameSite is Lax by default; MOCKMATE_COOKIE_SAMESITE=none allows a cross-site web origin in
production, and only together with MOCKMATE_COOKIE_SECURE=true, because browsers drop a
SameSite=None cookie that is not Secure. Set MOCKMATE_COOKIE_SECURE=true in production so the
cookie is only sent over HTTPS.
"""
import logging
import os
from typing import Literal

from fastapi import APIRouter, Cookie, Depends, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.schemas.auth import DeleteAccountIn, LoginIn, RegisterIn, UserOut
from src.schemas.errors import error_body, error_response
from src.services import auth
from src.services.auth import AuthInputError, EmailTaken, InvalidCredentials, NotSignedIn, User, UserStore
from src.services.rate_limit import (
    RateLimitDecision,
    RateLimiter,
    account_bucket_key,
    auth_rate_limits,
    client_ip,
)


log = logging.getLogger("mockmate.auth")


class _ReadableErrors(APIRoute):
    """Turn an unexpected failure (a database outage, say) into our JSON error shape *inside* the
    app, so the CORS middleware still adds its headers. An uncaught exception becomes a bare 500
    that the browser blocks, and the page can then only say it could not reach the API."""

    def get_route_handler(self):
        handler = super().get_route_handler()

        async def guarded(request):
            try:
                return await handler(request)
            except (RequestValidationError, StarletteHTTPException):
                raise  # FastAPI's own answers (422 shape, 404...) keep their usual handling
            except Exception as exc:
                # The path and the error type only: a database message can quote an email.
                log.error("auth endpoint failed: %s (%s)", request.url.path, type(exc).__name__)
                return error_response(503, "Sign-in is unavailable right now. Try again in a moment.")

        return guarded


router = APIRouter(prefix="/auth", tags=["auth"], route_class=_ReadableErrors)

COOKIE = "mockmate_session"
SAMESITE_VALUES = ("lax", "strict", "none")


def get_user_store(request: Request) -> UserStore:
    return request.app.state.user_store


def get_rate_limiter(request: Request) -> RateLimiter:
    return request.app.state.auth_rate_limiter


def _rate_limited(request: Request, bucket: str, decision: RateLimitDecision) -> JSONResponse:
    """Standard 429 in MockMate's error shape; logs path and bucket kind only, never IP or email."""
    log.warning("auth rate limit hit: %s (bucket=%s)", request.url.path, bucket)
    return JSONResponse(
        status_code=429,
        content=error_body("Too many attempts. Wait a moment and try again.", field="rate_limit"),
        headers={
            "Retry-After": str(decision.retry_after),
            "X-RateLimit-Limit": str(decision.limit),
            "X-RateLimit-Remaining": "0",
        },
    )


def _secure() -> bool:
    return (os.environ.get("MOCKMATE_COOKIE_SECURE") or "").strip().lower() in {"1", "true", "yes"}


def _samesite() -> Literal["lax", "strict", "none"]:
    """MOCKMATE_COOKIE_SAMESITE, default "lax". "none" only with a Secure cookie; otherwise "lax"."""
    value = (os.environ.get("MOCKMATE_COOKIE_SAMESITE") or "lax").strip().lower()
    if value not in SAMESITE_VALUES:
        log.warning("MOCKMATE_COOKIE_SAMESITE=%r is not lax, strict or none; using lax", value[:20])
        return "lax"
    if value == "none" and not _secure():
        log.warning("MOCKMATE_COOKIE_SAMESITE=none needs MOCKMATE_COOKIE_SECURE=true; using lax")
        return "lax"
    return value  # type: ignore[return-value]


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(auth.session_lifetime().total_seconds()),
        httponly=True,
        samesite=_samesite(),
        secure=_secure(),
        path="/",
    )


def _cleared(status_code: int = 204) -> Response:
    """An empty answer that also tells the browser to drop the session cookie."""
    response = Response(status_code=status_code)
    response.delete_cookie(COOKIE, path="/", httponly=True, samesite=_samesite(), secure=_secure())
    return response


def _out(user: User) -> UserOut:
    return UserOut(id=user.id, name=user.name, email=user.email)


@router.post("/register", response_model=UserOut, status_code=201)
def register(
    payload: RegisterIn,
    request: Request,
    store: UserStore = Depends(get_user_store),
    limiter: RateLimiter = Depends(get_rate_limiter),
):
    """Create the account. No session and no cookie: the person signs in next (POST /login)."""
    limits = auth_rate_limits()
    ip_decision = limiter.hit(
        f"ip:{client_ip(request)}", limit=limits.ip_limit, window_seconds=limits.window_seconds
    )
    if not ip_decision.allowed:
        return _rate_limited(request, "ip", ip_decision)
    try:
        user = auth.register(store, name=payload.name, email=payload.email, password=payload.password)
    except AuthInputError as exc:
        return error_response(422, str(exc), field=exc.field)
    except EmailTaken:
        return error_response(409, "An account with this email already exists. Sign in instead.", field="email")
    return _out(user)


@router.post("/login", response_model=UserOut)
def login(
    payload: LoginIn,
    request: Request,
    response: Response,
    store: UserStore = Depends(get_user_store),
    limiter: RateLimiter = Depends(get_rate_limiter),
):
    limits = auth_rate_limits()
    # Enforce IP and hashed-account limits BEFORE scrypt runs (prevents CPU/RAM DoS and brute force).
    ip_decision = limiter.hit(
        f"ip:{client_ip(request)}", limit=limits.ip_limit, window_seconds=limits.window_seconds
    )
    if not ip_decision.allowed:
        return _rate_limited(request, "ip", ip_decision)

    acct_key = account_bucket_key(payload.email)
    acct_decision = limiter.check(
        acct_key, limit=limits.account_limit, window_seconds=limits.window_seconds
    )
    if not acct_decision.allowed:
        return _rate_limited(request, "account", acct_decision)

    try:
        user, token = auth.login(store, email=payload.email, password=payload.password)
    except InvalidCredentials:
        limiter.record(acct_key, window_seconds=limits.window_seconds)
        return error_response(401, "Email or password is incorrect.", field="password")

    limiter.reset(acct_key)
    _set_session_cookie(response, token)
    return _out(user)


@router.post("/logout", status_code=204)
def logout(
    store: UserStore = Depends(get_user_store),
    session: str | None = Cookie(default=None, alias=COOKIE),
):
    auth.logout(store, session)
    return _cleared()


@router.get("/me", response_model=UserOut)
def me(
    store: UserStore = Depends(get_user_store),
    session: str | None = Cookie(default=None, alias=COOKIE),
):
    user = auth.current_user(store, session)
    if user is None:
        return error_response(401, "Not signed in.", field="session")
    return _out(user)


@router.delete("/me", status_code=204)
def delete_me(
    payload: DeleteAccountIn,
    request: Request,
    store: UserStore = Depends(get_user_store),
    limiter: RateLimiter = Depends(get_rate_limiter),
    session: str | None = Cookie(default=None, alias=COOKIE),
):
    """Delete the signed-in account, confirmed with the password (AGENTS.md: nothing is deleted
    without a person confirming it). The user row goes, and every sign-in session of it."""
    limits = auth_rate_limits()
    ip_decision = limiter.hit(
        f"ip:{client_ip(request)}", limit=limits.ip_limit, window_seconds=limits.window_seconds
    )
    if not ip_decision.allowed:
        return _rate_limited(request, "ip", ip_decision)
    try:
        deleted_user = auth.delete_account(store, session, payload.password)
    except NotSignedIn:
        return error_response(401, "Not signed in.", field="session")
    except InvalidCredentials:
        return error_response(401, "That password is incorrect. Your account was not deleted.", field="password")
    session_store = getattr(request.app.state, "store", None)
    if session_store is not None and hasattr(session_store, "delete_by_user_hash"):
        session_store.delete_by_user_hash(auth.user_hash(deleted_user.id))
    return _cleared()
