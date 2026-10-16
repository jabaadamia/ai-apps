"""HW1 app: conversational interview sessions over a fixed bank."""

from fastapi import Depends, FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from hw1.jabaadamia.src.interview import (
    InMemorySessionStore,
    SessionStore,
    UnknownQuestionError,
    UnknownSessionError,
    start_session,
    submit_turn,
)


def error_body(message: str, field: str | None = None) -> dict:
    body: dict = {"error": message}
    if field is not None:
        body["field"] = field
    return body


async def validation_error_handler(request, exc: RequestValidationError) -> JSONResponse:
    errors = exc.errors()
    first = errors[0] if errors else {}
    loc = [str(part) for part in first.get("loc", []) if part != "body"]
    field = ".".join(loc) if loc else "request"
    return JSONResponse(status_code=422, content=error_body("Invalid request payload", field))


class SessionCreate(BaseModel):
    question_ids: list[str] | None = None


class ExampleOut(BaseModel):
    input: str
    output: str
    explanation: str | None = None


class QuestionOut(BaseModel):
    id: str
    kind: str
    title: str
    difficulty: str
    statement: str
    topics: list[str] = []
    constraints: list[str] = []
    examples: list[ExampleOut] = []
    requirements: list[str] = []
    deliverables: list[str] = []


class SessionOut(BaseModel):
    session_id: str
    status: str
    current_index: int
    questions: list[QuestionOut]


class TurnCreate(BaseModel):
    answer: str = ""
    code_snapshot: str | None = None


class NextStep(BaseModel):
    type: str
    question: QuestionOut | None = None
    hint: str | None = None
    message: str | None = None


class TurnOut(BaseModel):
    session_id: str
    status: str
    current_index: int
    turn_index: int
    step: NextStep


app = FastAPI(title="HW1 interview session")
app.add_exception_handler(RequestValidationError, validation_error_handler)

_store = InMemorySessionStore()


def get_store() -> SessionStore:
    return _store


@app.post("/sessions", response_model=SessionOut, status_code=201)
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


@app.post("/sessions/{session_id}/turn", response_model=TurnOut)
def create_turn(session_id: str, payload: TurnCreate, store: SessionStore = Depends(get_store)):
    try:
        result = submit_turn(store, session_id, answer=payload.answer, code_snapshot=payload.code_snapshot)
    except UnknownSessionError as exc:
        return JSONResponse(status_code=404, content=error_body(str(exc), field=exc.field))
    session = result["session"]
    step = result["step"]
    question = step.get("question")
    return TurnOut(
        session_id=session.id,
        status=session.status,
        current_index=session.current_index,
        turn_index=result["turn"].index,
        step=NextStep(
            type=step["type"],
            question=QuestionOut(**question) if question else None,
            hint=step.get("hint"),
            message=step.get("message"),
        ),
    )
