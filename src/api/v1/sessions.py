from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from src.schemas.errors import error_body
from src.schemas.sessions import SessionCreate, SessionOut
from src.services.interview import STORE, SessionStore, UnknownQuestionError, start_session, to_out

router = APIRouter(prefix="/sessions", tags=["sessions"])


def get_store() -> SessionStore:
    return STORE


@router.post("", response_model=SessionOut, status_code=201)
def create_session(payload: SessionCreate, store: SessionStore = Depends(get_store)):
    try:
        session = start_session(store, question_ids=payload.question_ids)
    except UnknownQuestionError as exc:
        return JSONResponse(status_code=422, content=error_body(str(exc), field=exc.field))
    return to_out(session)
