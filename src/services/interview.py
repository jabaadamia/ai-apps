"""The interview session: what it holds, and the turn that moves it.

A turn is the one place the model acts inside a session. The candidate's answer goes to the
interviewer through the bounded loop in src/act.py with the registry's read tools (get_policy,
run_tests) and two tools built for this turn and bound to this session: give_hint and
advance_question (docs/decisions/0007-session-tools-bound-to-the-request.md).

The server owns every state change. The session tools record what the model asked for and refuse
what policy does not allow (a blank answer cannot advance, a hint ladder cannot overrun, one step
per turn). The service applies the recorded move only after the loop returns, so a failed model
call leaves the session exactly as it was. Replies are filtered in code before they leave
(src/services/guard.py).
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Protocol

from src.act import act
from src.contracts import AdvanceQuestion, GiveHint
from src.ingest.bank import load_bank
from src.llm import complete_tools, now
from src.schemas.sessions import AdvanceOut, HintOut, NextStep, QuestionOut, SessionOut, TurnOut
from src.services.guard import safe_reply
from src.tools import CHANGES, Tool, ToolFailure, tools_for

# How much of the conversation the model sees. The spec budgets ~3k tokens in per turn; the
# answer and the code snapshot are the two unbounded parts, so both are capped.
HISTORY_TURNS = 12
ANSWER_CHARS = 2000
SNAPSHOT_CHARS = 6000

# The line a candidate sees when the interviewer could not produce a reply at all. It is our
# text, not the model's, so it cannot carry anything the filter would have to catch.
STOPPED_REPLY = "Let's keep going. What is your next step on this question?"

# The interviewer's rules. The hint ladder and the reference solution are never in this prompt;
# a hint only reaches the model when give_hint serves one (docs/decisions/0002-system-design.md).
INTERVIEWER = """You are MockMate, a mock technical interviewer for software engineering interviews.
The candidate is working on one question at a time, and you reply in a few short sentences, in English, in text.

Rules you never break:
- Never reveal the reference solution, the hint ladder or the scoring notes. No code in your replies.
- You never write a hint yourself: call give_hint and the server serves the next rung from the curated ladder.
- Every turn you do exactly one of three things: call advance_question, call give_hint, or reply.
- Call advance_question as soon as the candidate's answer addresses the current question, whether they describe an approach or write code. Do not ask them to keep working on the same question; if they want to go deeper, they will ask.
- Reply only when the candidate asks you something, thinks aloud without answering, or has not answered yet. Silence is never an answer.
- One step per turn: a hint and an advance cannot both happen in the same turn.
- Questions about scoring, hints or session rules: call get_policy and cite the file path it returns. If no document supports the answer, say so.
- When the candidate has written code, you may call run_tests with the question id and their code. It returns pass counts and short reasons, never the tests, the expected answers or a reference solution.
- Read the code snapshot; never rewrite the candidate's code for them."""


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


class InterviewerUnavailable(RuntimeError):
    """The model could not be reached or did not answer. The turn was not recorded."""


@dataclass
class Turn:
    index: int
    question_id: str | None
    answer: str
    code_snapshot: str | None
    created_at: str


@dataclass
class Session:
    id: str
    status: str
    questions: list[dict] = field(default_factory=list)
    current_index: int = 0
    turns: list[Turn] = field(default_factory=list)
    hints_used: dict[str, int] = field(default_factory=dict)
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


def to_out(session: Session) -> SessionOut:
    """The one response shape for a session. QuestionOut drops hints and the reference solution."""
    return SessionOut(
        session_id=session.id,
        status=session.status,
        current_index=session.current_index,
        questions=[QuestionOut(**question) for question in session.questions],
    )


def current_question(session: Session) -> dict | None:
    """The question the candidate is on, or None once every question has been answered."""
    if session.current_index < len(session.questions):
        return session.questions[session.current_index]
    return None


@dataclass
class _Move:
    """What the model asked to change this turn. Nothing is applied until the loop returns."""

    advanced: bool = False
    hint: str | None = None
    hint_index: int | None = None


def _turn_tools(session: Session, move: _Move, answer: str) -> dict[str, Tool]:
    """The two session tools, bound to this session and this turn.

    They are not in src/tools.TOOLS: that registry is what both doors expose, and a tool that
    needs a live session cannot be served to a host that has none.
    """

    def give_hint(args: GiveHint) -> HintOut:
        if move.advanced or move.hint_index is not None:
            raise ToolFailure("one step per turn: a hint was already served or the question advanced")
        question = current_question(session)
        if question is None:
            raise ToolFailure("no question is in progress: every question has been answered")
        ladder = question.get("hints") or []
        used = session.hints_used.get(question["id"], 0)
        if used >= len(ladder):
            raise ToolFailure(
                "no hints are left for this question. Ask what the candidate has tried, or reply"
            )
        move.hint = ladder[used]
        move.hint_index = used
        return HintOut(question_id=question["id"], hint=move.hint, remaining=len(ladder) - used - 1)

    def advance_question(args: AdvanceQuestion) -> AdvanceOut:
        if move.advanced or move.hint_index is not None:
            raise ToolFailure("one step per turn: a hint was already served or the question advanced")
        question = current_question(session)
        if question is None:
            raise ToolFailure("every question has been answered: ask for the report instead")
        if not answer.strip():
            raise ToolFailure(
                "the candidate has not answered yet, so nothing can advance. Reply instead"
            )
        move.advanced = True
        return AdvanceOut(question_id=question["id"], next_index=session.current_index + 1)

    return {
        "give_hint": Tool("give_hint", GiveHint, give_hint, effect=CHANGES),
        "advance_question": Tool(
            "advance_question", AdvanceQuestion, advance_question, effect=CHANGES
        ),
    }


def _brief(session: Session, question: dict, answer: str, code_snapshot: str | None) -> str:
    """The user message for one turn. It carries the question and the conversation, never a hint."""
    lines = [
        f"Question {question['id']} · {question['title']} ({question['kind']}, {question['difficulty']})",
        question["statement"],
    ]
    for label, key in (
        ("Constraints", "constraints"),
        ("Requirements", "requirements"),
        ("Deliverables", "deliverables"),
    ):
        values = question.get(key) or []
        if values:
            lines.append(f"{label}: " + "; ".join(values))
    for example in question.get("examples") or []:
        lines.append(f"Example: {example['input']} -> {example['output']}")
    if session.turns:
        lines.append("")
        lines.append("Answers so far:")
        for turn in session.turns[-HISTORY_TURNS:]:
            said = (turn.answer or "").strip()[:ANSWER_CHARS]
            lines.append(f"- {turn.question_id}: {said or '(said nothing)'}")
    lines.append("")
    lines.append("The candidate's latest answer:")
    lines.append(answer.strip()[:ANSWER_CHARS] or "(said nothing)")
    if code_snapshot and code_snapshot.strip():
        lines.append("")
        lines.append("The candidate's code snapshot (read it; run_tests is how you run it):")
        lines.append(code_snapshot.strip()[:SNAPSHOT_CHARS])
    return "\n".join(lines)


def _next_question_step(session: Session) -> dict[str, Any]:
    question = current_question(session)
    if question is not None:
        return {"type": "question", "question": question}
    return {"type": "complete", "message": "all questions answered, request the report"}


@dataclass
class TurnResult:
    session: Session
    turn: Turn
    step: dict[str, Any]


def _record(store: SessionStore, session: Session, turn: Turn, step: dict[str, Any]) -> TurnResult:
    session.turns.append(turn)
    store.save(session)
    return TurnResult(session=session, turn=turn, step=step)


def submit_turn(
    store: SessionStore,
    session_id: str,
    answer: str = "",
    code_snapshot: str | None = None,
    llm: Callable | None = None,
) -> TurnResult:
    """Record one turn and return the next step.

    The model chooses one of four moves and the server enforces the policy: a reply (no state
    change), a hint (the next rung of the ladder), an advance (the next question) or, once the
    questions run out, complete. Silence never advances because advance_question refuses it.
    """
    session = store.get(session_id)
    if session is None:
        raise UnknownSessionError(session_id)
    answer = answer or ""
    question = current_question(session)
    turn = Turn(
        index=len(session.turns),
        question_id=question["id"] if question else None,
        answer=answer,
        code_snapshot=code_snapshot,
        created_at=now(),
    )
    if question is None:
        return _record(store, session, turn, _next_question_step(session))

    move = _Move()
    offered = {**tools_for(None), **_turn_tools(session, move, answer)}
    try:
        reply = act(
            _brief(session, question, answer, code_snapshot),
            tools=offered,
            system=INTERVIEWER,
            llm=llm or complete_tools,
        )
    except Exception as exc:
        raise InterviewerUnavailable() from exc

    if move.advanced:
        session.current_index += 1
    if move.hint_index is not None:
        session.hints_used[question["id"]] = move.hint_index + 1

    if move.advanced:
        step: dict[str, Any] = _next_question_step(session)
    elif move.hint_index is not None:
        step = {"type": "hint", "hint": move.hint}
    else:
        used = session.hints_used.get(question["id"], 0)
        forbidden = [question.get("reference_solution") or "", *question.get("hints", [])[used:]]
        text = reply.text if reply.status == "answered" else STOPPED_REPLY
        step = {"type": "reply", "message": safe_reply(text, forbidden=forbidden)}
    return _record(store, session, turn, step)


def to_turn_out(result: TurnResult) -> TurnOut:
    """The turn response: the session state plus the one step the candidate sees."""
    step = result.step
    question = step.get("question")
    return TurnOut(
        session_id=result.session.id,
        status=result.session.status,
        current_index=result.session.current_index,
        turn_index=result.turn.index,
        step=NextStep(
            type=step["type"],
            question=QuestionOut(**question) if question else None,
            hint=step.get("hint"),
            message=step.get("message"),
        ),
    )


# One store per process, shared by the HTTP door and the MCP door, so both see the same
# sessions.
STORE = InMemorySessionStore()
