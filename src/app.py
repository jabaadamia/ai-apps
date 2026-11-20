from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError

from src import memory
from src.api.me import router as me_router
from src.api.v1.sessions import router as sessions_router
from src.schemas.errors import validation_error_handler


@asynccontextmanager
async def lifespan(app: FastAPI):
    memory.expire()        # rows past their lifetime go at startup; reads already ignore them
    yield


app = FastAPI(title="MockMate", lifespan=lifespan)
app.add_exception_handler(RequestValidationError, validation_error_handler)
app.include_router(sessions_router, prefix="/api/v1")
app.include_router(me_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
