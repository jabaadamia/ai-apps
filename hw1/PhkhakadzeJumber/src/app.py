"""HW1 · User Profiles — Jumber Pkhakadze.

Isolated FastAPI app (does not touch team `src/app.py`).
In-memory store, UUID ids, Asia/Tbilisi timestamps.
"""

from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

TBILISI = ZoneInfo("Asia/Tbilisi")

app = FastAPI(title="hw1-user-profiles")

STORE: dict[str, dict] = {}


def _now_iso() -> str:
    return datetime.now(TBILISI).isoformat()


def _field_from_loc(loc: tuple | list) -> str:
    for part in reversed(list(loc)):
        if isinstance(part, str) and part not in ("body", "path", "query"):
            return part
    return "id" if "path" in list(loc) else "body"


@app.exception_handler(RequestValidationError)
async def validation_handler(request, exc: RequestValidationError):  # type: ignore[no-untyped-def]
    errors = exc.errors()
    first = errors[0] if errors else {}
    loc = first.get("loc", ("body",))
    field = _field_from_loc(loc)
    msg = str(first.get("msg", "invalid"))
    return JSONResponse(status_code=422, content={"error": msg, "field": field})


class UserIn(BaseModel):
    display_name: str = Field(min_length=1, max_length=50)
    level: Literal["junior", "middle", "senior"]
    target_role: str = Field(min_length=1, max_length=50)
    focus_areas: list[str] = Field(min_length=1, max_length=5)
    years_experience: int = Field(ge=0, le=50)

    @field_validator("display_name", "target_role")
    @classmethod
    def _strip_non_empty(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("must not be blank")
        return v

    @field_validator("focus_areas")
    @classmethod
    def _strip_areas(cls, v: list[str]) -> list[str]:
        cleaned = [item.strip() for item in v]
        for item in cleaned:
            if not item or len(item) > 30:
                raise ValueError("each focus area must be 1-30 chars, non-blank")
        return cleaned


@app.post("/api/v1/users", status_code=201)
def create_user(payload: UserIn) -> dict:
    user_id = str(uuid4())
    user = {
        "id": user_id,
        "display_name": payload.display_name,
        "level": payload.level,
        "target_role": payload.target_role,
        "focus_areas": payload.focus_areas,
        "years_experience": payload.years_experience,
        "created_at": _now_iso(),
    }
    STORE[user_id] = user
    return user


@app.get("/api/v1/users/{id}")
def get_user(id: UUID) -> dict:  # noqa: A002 - path name must be `id` per spec
    key = str(id)
    user = STORE.get(key)
    if user is None:
        return JSONResponse(
            status_code=404, content={"error": "not found", "field": "id"}
        )
    return user
