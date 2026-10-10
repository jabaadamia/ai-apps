import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Protocol

from src.ingest.bank import load_bank


class UnknownQuestionError(ValueError):
    field = "question_ids"

    def __init__(self, unknown: list[str]) -> None:
        super().__init__(f"unknown question ids: {', '.join(unknown)}")
        self.unknown = unknown


@dataclass
class Session:
    id: str
    status: str
    questions: list[dict] = field(default_factory=list)
    current_index: int = 0
    created_at: str = ""


class SessionStore(Protocol):
    def save(self, session: Session) -> None: ...
    def get(self, session_id: str) -> Session | None: ...


class InMemorySessionStore:
    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}

    def save(self, session: Session) -> None:
        self._sessions[session.id] = session

    def get(self, session_id: str) -> Session | None:
        return self._sessions.get(session_id)


def start_session(
    store: SessionStore,
    question_ids: list[str] | None = None,
    bank: list[dict] | None = None,
) -> Session:
    questions = bank if bank is not None else load_bank()
    by_id = {question["id"]: question for question in questions}
    if question_ids is None:
        picked = list(questions)
    else:
        unknown = [qid for qid in question_ids if qid not in by_id]
        if unknown:
            raise UnknownQuestionError(unknown)
        picked = [by_id[qid] for qid in question_ids]
    session = Session(
        id=uuid.uuid4().hex,
        status="in_progress",
        questions=picked,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    store.save(session)
    return session
