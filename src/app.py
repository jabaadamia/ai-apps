from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from src import telemetry
from src.api.v1.sessions import router as sessions_router
from src.db.postgres import PostgresSessionStore, create_store
from src.schemas.errors import error_body, validation_error_handler
from src.services.interview import STORE


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    previous = application.state.store
    store = create_store()
    if isinstance(store, PostgresSessionStore):
        application.state.store = store
    try:
        yield
    finally:
        if isinstance(store, PostgresSessionStore):
            telemetry.set_db_sink(None)
            store.close()
            application.state.store = previous


app = FastAPI(title="MockMate", lifespan=lifespan)
app.state.store = STORE
app.add_exception_handler(RequestValidationError, validation_error_handler)
app.include_router(sessions_router, prefix="/api/v1")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready")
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
