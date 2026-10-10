from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError

from src.api.v1.sessions import router as sessions_router
from src.schemas.errors import validation_error_handler

app = FastAPI(title="MockMate")
app.add_exception_handler(RequestValidationError, validation_error_handler)
app.include_router(sessions_router, prefix="/api/v1")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
