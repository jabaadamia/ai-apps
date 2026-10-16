"""Interview sessions: deterministic state machine, no model calls.

Stub policy (stands in for the future interviewer): a plain answer advances
to the next question; an answer that reads as stuck serves the next rung of
the bank's hint ladder without advancing; think-aloud, approval-seeking,
clarifying questions, and silence get a conversational reply that stays on
the current question. The last answer completes the session.
"""

import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Protocol

from hw1.jabaadamia.src.bank import load_bank


class UnknownQuestionError(ValueError):
    field = "question_ids"

    def __init__(self, unknown: list[str]) -> None:
        super().__init__(f"unknown question ids: {', '.join(unknown)}")
        self.unknown = unknown


class UnknownSessionError(LookupError):
    field = "session_id"

    def __init__(self, session_id: str) -> None:
        super().__init__(f"unknown session id: {session_id}")
        self.session_id = session_id


@dataclass
class Turn:
    index: int
    question_id: str | None
    answer: str
    code_snapshot: str | None
    created_at: str = ""


@dataclass
class Session:
    id: str
    status: str
    questions: list[dict] = field(default_factory=list)
    current_index: int = 0
    turns: list[Turn] = field(default_factory=list)
    hints_used: dict[str, int] = field(default_factory=dict)
    created_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @staticmethod
    def from_dict(raw: dict[str, Any]) -> "Session":
        turns = [Turn(**turn) for turn in raw.get("turns", [])]
        return Session(
            id=raw["id"],
            status=raw["status"],
            questions=raw.get("questions", []),
            current_index=raw.get("current_index", 0),
            turns=turns,
            hints_used=raw.get("hints_used", {}),
            created_at=raw.get("created_at", ""),
        )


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


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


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
    session = Session(id=uuid.uuid4().hex, status="in_progress", questions=picked, created_at=_now())
    store.save(session)
    return session


def _next_question_step(session: Session) -> dict[str, Any]:
    if session.current_index < len(session.questions):
        return {"type": "question", "question": session.questions[session.current_index]}
    return {"type": "complete", "message": "all questions answered, request the report"}


HINT_SIGNALS = ("hint", "stuck", "don't know", "dont know", "help", "confused", "no idea")
REPLY_SIGNALS = ("?", "is this", "should i", "can i", "does this", "what if", "do you mean")


def _asks_for_hint(answer: str) -> bool:
    lowered = answer.lower()
    return any(signal in lowered for signal in HINT_SIGNALS)


def _seeks_response(answer: str) -> bool:
    lowered = answer.lower()
    return any(signal in lowered for signal in REPLY_SIGNALS)


def submit_turn(
    store: SessionStore,
    session_id: str,
    answer: str = "",
    code_snapshot: str | None = None,
) -> dict[str, Any]:
    session = store.get(session_id)
    if session is None:
        raise UnknownSessionError(session_id)
    if session.current_index < len(session.questions):
        question_id: str | None = session.questions[session.current_index]["id"]
    else:
        question_id = None
    turn = Turn(
        index=len(session.turns),
        question_id=question_id,
        answer=answer,
        code_snapshot=code_snapshot,
        created_at=_now(),
    )
    session.turns.append(turn)
    if question_id is not None and not answer.strip():
        step: dict[str, Any] = {
            "type": "reply",
            "message": "Take your time — walk me through your thinking so far.",
        }
    elif question_id is not None and _asks_for_hint(answer):
        ladder = session.questions[session.current_index].get("hints", [])
        used = session.hints_used.get(question_id, 0)
        if used < len(ladder):
            session.hints_used[question_id] = used + 1
            step = {"type": "hint", "hint": ladder[used]}
        else:
            step = {"type": "hint", "message": "hint ladder exhausted for this question"}
    elif question_id is not None and _seeks_response(answer):
        step = {"type": "reply", "message": "Understood — continue with the current question."}
    else:
        if question_id is not None:
            session.current_index += 1
        step = _next_question_step(session)
    store.save(session)
    return {"session": session, "step": step, "turn": turn}
