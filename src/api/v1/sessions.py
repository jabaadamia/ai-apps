import json

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, StreamingResponse

from src.llm import complete_tools, stream
from src.schemas.errors import error_body
from src.schemas.sessions import SessionCreate, SessionOut, TurnCreate, TurnOut
from src.services.interview import (
    InterviewerUnavailable,
    SessionStore,
    UnknownQuestionError,
    UnknownSessionError,
    start_session,
    submit_turn,
    submit_turn_stream,
    to_out,
    to_turn_out,
)

router = APIRouter(prefix="/sessions", tags=["sessions"])


def get_store(request: Request) -> SessionStore:
    return request.app.state.store


def get_llm():
    """The model the turn endpoint calls. Tests override this dependency, never the network."""
    return complete_tools


def get_stream_llm():
    """The streamed model the streaming turn calls. Tests override it, never the network."""
    return stream


@router.post("", response_model=SessionOut, status_code=201)
def create_session(payload: SessionCreate, store: SessionStore = Depends(get_store)):
    try:
        session = start_session(store, question_ids=payload.question_ids)
    except UnknownQuestionError as exc:
        return JSONResponse(status_code=422, content=error_body(str(exc), field=exc.field))
    return to_out(session)


@router.post("/{session_id}/turn", response_model=TurnOut)
def create_turn(
    session_id: str,
    payload: TurnCreate,
    store: SessionStore = Depends(get_store),
    llm=Depends(get_llm),
):
    try:
        result = submit_turn(
            store,
            session_id,
            answer=payload.answer,
            code_snapshot=payload.code_snapshot,
            llm=llm,
        )
    except UnknownSessionError as exc:
        return JSONResponse(status_code=404, content=error_body(str(exc), field=exc.field))
    except InterviewerUnavailable:
        return JSONResponse(
            status_code=503,
            content=error_body("the interviewer is unavailable right now. Try the same turn again",
                               field="model"),
        )
    return to_turn_out(result)


def sse(events) -> StreamingResponse:
    """Server-Sent Events: one `event:` line, one `data:` line of JSON, then a blank line."""

    def lines():
        for kind, payload in events:
            yield f"event: {kind}\ndata: {json.dumps(payload)}\n\n"

    return StreamingResponse(lines(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/{session_id}/turn/stream")
def create_turn_stream(
    session_id: str,
    payload: TurnCreate,
    store: SessionStore = Depends(get_store),
    llm=Depends(get_stream_llm),
):
    """The same turn as POST /turn, streamed (AC9, docs/decisions/0008).

    Events: `sentence` (one sentence that passed the anti-leak guard), `tool` (name and ok),
    `step` (the same JSON POST /turn returns), `done` (ttft_ms, tokens, cost) and `error`
    ({"error", "field"}). An unknown session is a plain 404 before the stream opens. Typed turns
    only: a voice turn's spoken reply is produced whole.
    """
    try:
        events = submit_turn_stream(
            store,
            session_id,
            answer=payload.answer,
            code_snapshot=payload.code_snapshot,
            llm=llm,
        )
    except UnknownSessionError as exc:
        return JSONResponse(status_code=404, content=error_body(str(exc), field=exc.field))
    return sse(events)
