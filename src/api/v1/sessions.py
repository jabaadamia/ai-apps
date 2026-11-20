from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from src.llm import complete_tools
from src.schemas.errors import error_body
from src.schemas.sessions import SessionCreate, SessionOut, TurnCreate, TurnOut
from src.services.interview import (
    STORE,
    InterviewerUnavailable,
    SessionStore,
    UnknownQuestionError,
    UnknownSessionError,
    start_session,
    submit_turn,
    to_out,
    to_turn_out,
)

router = APIRouter(prefix="/sessions", tags=["sessions"])


def get_store() -> SessionStore:
    return STORE


def get_llm():
    """The model the turn endpoint calls. Tests override this dependency, never the network."""
    return complete_tools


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
