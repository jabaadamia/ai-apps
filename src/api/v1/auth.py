"""Register, sign in, sign out, and who am I (AC11, docs/decisions/0015-email-password-auth.md).

The sign-in session travels in an httpOnly, SameSite=Lax cookie, so browser JavaScript never sees
the token. Set MOCKMATE_COOKIE_SECURE=true in production so it is only sent over HTTPS.
"""
import logging
import os

from fastapi import APIRouter, Cookie, Depends, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.schemas.auth import LoginIn, RegisterIn, UserOut
from src.schemas.errors import error_response
from src.services import auth
from src.services.auth import AuthInputError, EmailTaken, InvalidCredentials, User, UserStore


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


def get_user_store(request: Request) -> UserStore:
    return request.app.state.user_store


def _secure() -> bool:
    return (os.environ.get("MOCKMATE_COOKIE_SECURE") or "").strip().lower() in {"1", "true", "yes"}


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(auth.session_lifetime().total_seconds()),
        httponly=True,
        samesite="lax",
        secure=_secure(),
        path="/",
    )


def _out(user: User) -> UserOut:
    return UserOut(id=user.id, name=user.name, email=user.email)


@router.post("/register", response_model=UserOut, status_code=201)
def register(payload: RegisterIn, store: UserStore = Depends(get_user_store)):
    """Create the account. No session and no cookie: the person signs in next (POST /login)."""
    try:
        user = auth.register(store, name=payload.name, email=payload.email, password=payload.password)
    except AuthInputError as exc:
        return error_response(422, str(exc), field=exc.field)
    except EmailTaken:
        return error_response(409, "An account with this email already exists. Sign in instead.", field="email")
    return _out(user)


@router.post("/login", response_model=UserOut)
def login(payload: LoginIn, response: Response, store: UserStore = Depends(get_user_store)):
    try:
        user, token = auth.login(store, email=payload.email, password=payload.password)
    except InvalidCredentials:
        return error_response(401, "Email or password is incorrect.", field="password")
    _set_session_cookie(response, token)
    return _out(user)


@router.post("/logout", status_code=204)
def logout(
    store: UserStore = Depends(get_user_store),
    session: str | None = Cookie(default=None, alias=COOKIE),
):
    auth.logout(store, session)
    response = Response(status_code=204)
    response.delete_cookie(COOKIE, path="/", httponly=True, samesite="lax", secure=_secure())
    return response


@router.get("/me", response_model=UserOut)
def me(
    store: UserStore = Depends(get_user_store),
    session: str | None = Cookie(default=None, alias=COOKIE),
):
    user = auth.current_user(store, session)
    if user is None:
        return JSONResponse(status_code=401, content={"error": "Not signed in.", "field": "session"})
    return _out(user)
