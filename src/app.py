import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from src import telemetry
from src.api.v1.auth import router as auth_router
from src.api.v1.help import router as help_router
from src.api.v1.questions import router as questions_router
from src.api.v1.sessions import router as sessions_router
from src.db.postgres import PostgresSessionStore, create_store
from src.db.rate_limits import PostgresRateLimiter
from src.db.users import PostgresUserStore
from src.schemas.errors import error_body, validation_error_handler
from src.services.auth import USER_STORE
from src.services.interview import STORE
from src.services.rate_limit import SlidingWindowRateLimiter, guest_session_rate_limits

DEFAULT_CORS_ORIGINS = ("http://localhost:3000", "http://localhost:8000")


def _cors_origins() -> list[str]:
    """Allowed browser origins from CORS_ORIGINS (comma-separated). 'none' disables CORS."""
    raw = os.environ.get("CORS_ORIGINS")
    if raw is None or not raw.strip():
        return list(DEFAULT_CORS_ORIGINS)
    if raw.strip().lower() == "none":
        return []
    return [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    previous = application.state.store
    previous_users = application.state.user_store
    previous_guest_limiter = application.state.guest_session_rate_limiter
    store = create_store()
    try:
        if isinstance(store, PostgresSessionStore):
            application.state.store = store
            # Accounts share the session store's pool (src/db/users.py, AC11).
            users = PostgresUserStore(store.pool)
            application.state.user_store = users
            # Inside the try: if startup expiry fails, the finally still closes the pool.
            users.expire()
            # The guest cap (1 session per 24h) must survive restarts: Cloud Run stops an idle API.
            guest_limiter = PostgresRateLimiter(store.pool)
            application.state.guest_session_rate_limiter = guest_limiter
            guest_limiter.expire(guest_session_rate_limits().window_seconds)
        yield
    finally:
        if isinstance(store, PostgresSessionStore):
            telemetry.set_db_sink(None)
            store.close()
            application.state.store = previous
            application.state.user_store = previous_users
            application.state.guest_session_rate_limiter = previous_guest_limiter


def create_app() -> FastAPI:
    application = FastAPI(title="MockMate", lifespan=lifespan)
    application.state.store = STORE
    application.state.user_store = USER_STORE
    application.state.auth_rate_limiter = SlidingWindowRateLimiter()
    application.state.guest_session_rate_limiter = SlidingWindowRateLimiter()

    origins = _cors_origins()
    if origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_credentials="*" not in origins,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Content-Type", "Authorization", "X-User-Id", "X-Session-Id"],
        )

    application.add_exception_handler(RequestValidationError, validation_error_handler)
    application.include_router(sessions_router, prefix="/api/v1")
    application.include_router(questions_router, prefix="/api/v1")
    application.include_router(auth_router, prefix="/api/v1")
    application.include_router(help_router, prefix="/api/v1")

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @application.get("/health/ready")
    def health_ready(request: Request):
        store = request.app.state.store
        if isinstance(store, PostgresSessionStore):
            try:
                ok = store.ping()
            except Exception:
                ok = False
            if not ok:
                return JSONResponse(
                    status_code=503,
                    content=error_body("database is unavailable", field="database"),
                )
            return {"status": "ready", "store": "postgres"}
        return {"status": "ready", "store": "memory"}

    return application


app = create_app()
