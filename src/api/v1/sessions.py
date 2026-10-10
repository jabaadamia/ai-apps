from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from src.schemas.errors import error_body
from src.schemas.sessions import QuestionOut, SessionCreate, SessionOut
from src.services.interview import InMemorySessionStore, SessionStore, UnknownQuestionError, start_session

router = APIRouter(prefix="/sessions", tags=["sessions"])

_store = InMemorySessionStore()


def get_store() -> SessionStore:
    return _store


@router.post("", response_model=SessionOut, status_code=201)
def create_session(payload: SessionCreate, store: SessionStore = Depends(get_store)):
    try:
        session = start_session(store, question_ids=payload.question_ids)
    except UnknownQuestionError as exc:
        return JSONResponse(status_code=422, content=error_body(str(exc), field=exc.field))
    return SessionOut(
        session_id=session.id,
        status=session.status,
        current_index=session.current_index,
        questions=[QuestionOut(**question) for question in session.questions],
    )
