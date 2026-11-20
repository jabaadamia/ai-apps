"""What MockMate holds about the caller, and "Forget me" (AC10, docs/state-contract.md).

GET /me/memory shows it; DELETE /me/memory deletes it. Neither calls a model, so deleting works
when the model is down, over budget or would misread the request. The session comes from
X-Session-Id and the caller from X-User-Id (the stand-in for real sign-in, docs/decisions/0009).
"""
from fastapi import APIRouter, Header

from src import memory
from src.schemas.errors import error_response

router = APIRouter(prefix="/me", tags=["memory"])

SessionId = Header(default=None, alias="X-Session-Id", pattern=r"^[a-f0-9]{32}$")
UserId = Header(default=None, alias="X-User-Id", min_length=1, max_length=128)

NOTHING_TO_FIND = "send X-Session-Id, X-User-Id or both: memory is only ever read per session or per caller"


@router.get("/memory")
def my_memory(session_id: str | None = SessionId, user: str | None = UserId):
    if not session_id and not user:
        return error_response(422, NOTHING_TO_FIND, field="headers")
    prefs = memory.preferences(user) if user else None
    return {
        "session": memory.session_summary(session_id) if session_id else None,
        "preferences": None if prefs is None else {**prefs, "expires_at": memory.preference_expiry(user)},
        "lifetimes": memory.LIFETIMES,
        "delete_with": "DELETE /me/memory",
    }


@router.delete("/memory")
def forget_me(session_id: str | None = SessionId, user: str | None = UserId):
    """Every row for this session and this caller, now. Returns {"turns", "sessions", "preferences"}."""
    if not session_id and not user:
        return error_response(422, NOTHING_TO_FIND, field="headers")
    return memory.forget(user, session_id)
