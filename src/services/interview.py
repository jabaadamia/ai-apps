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

Week 6 adds three things (docs/state-contract.md, decisions 0008 and 0009):
  * the session lives in memory.db for 24 hours after its last turn (SQLiteSessionStore);
  * a signed-in candidate can ask the interviewer to remember practice preferences, through a
    third per-turn tool, remember_preference, bound to the caller the request named. The write
    happens after the loop returns, and the server, not the model, says what was saved;
  * submit_turn_stream() runs the same turn streamed, and only sentences that passed the guard
    leave the server.
"""
from __future__ import annotations

import uuid
from collections.abc import Generator
from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Protocol

from src import memory
from src.act import act, act_events
from src.contracts import AdvanceQuestion, GiveHint, RememberPreference
from src.ingest.bank import load_bank
from src.llm import complete_tools, now, stream
from src.schemas.memory import PreferenceOut
from src.schemas.sessions import AdvanceOut, HintOut, NextStep, QuestionOut, SessionOut, TurnOut
from src.services.guard import SentenceGate, safe_reply, trim_unfinished
from src.tools import ADDS, CHANGES, SIGNED_IN, Tool, ToolFailure, tools_for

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
- Read the code snapshot; never rewrite the candidate's code for them.
- If the candidate asks you to remember a practice preference (topics, difficulty, round type) and remember_preference is available, call it once. The server tells the candidate what was saved, so do not repeat it. Never remember anything they did not ask you to remember."""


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


class SQLiteSessionStore:
    """The session in memory.db, for 24 hours after its last turn (docs/state-contract.md, row 1).

    What is stored is question ids, never questions: the reference solution, the hint ladder
    and the hidden tests stay in the bank and are read back from it.
    """

    def save(self, session: Session) -> None:
        state = {
            "id": session.id,
            "status": session.status,
            "question_ids": [question["id"] for question in session.questions],
            "current_index": session.current_index,
            "hints_used": session.hints_used,
            "created_at": session.created_at,
        }
        memory.save_session(state, [asdict(turn) for turn in session.turns])

    def get(self, session_id: str) -> Session | None:
        found = memory.load_session(session_id)
        if found is None:
            return None
        state, turns = found
        by_id = {question["id"]: question for question in load_bank()}
        return Session(
            id=state["id"],
            status=state["status"],
            questions=[by_id[qid] for qid in state["question_ids"] if qid in by_id],
            current_index=state["current_index"],
            turns=[Turn(**turn) for turn in turns],
            hints_used=dict(state["hints_used"]),
            created_at=state["created_at"],
        )


def bank_topics(bank: list[dict] | None = None) -> set[str]:
    return {topic for question in (bank or load_bank()) for topic in question.get("topics") or []}


def _by_preference(questions: list[dict], prefs: dict | None) -> list[dict]:
    """The questions a candidate asked to practise: their round and difficulty, their topics first.

    Only used when the candidate picked no ids. If nothing matches, every question stays.
    """
    if not prefs:
        return list(questions)
    picked = [
        q for q in questions
        if (not prefs.get("round") or q["kind"] == prefs["round"])
        and (not prefs.get("difficulty") or q["difficulty"] == prefs["difficulty"])
    ]
    topics = set(prefs.get("topics") or [])
    if topics:
        picked.sort(key=lambda q: not topics & set(q.get("topics") or []))
    return picked or list(questions)


def start_session(
    store: SessionStore,
    question_ids: list[str] | None = None,
    bank: list[dict] | None = None,
    user: str | None = None,
) -> Session:
    """A new session. With no ids picked, a signed-in candidate's saved preferences choose them."""
    questions = bank if bank is not None else load_bank()
    by_id = {question["id"]: question for question in questions}
    if question_ids is None:
        picked = _by_preference(questions, memory.preferences(user) if user else None)
    else:
        unknown = [qid for qid in question_ids if qid not in by_id]
        if unknown:
            raise UnknownQuestionError(unknown)
        picked = [by_id[qid] for qid in question_ids]
    session = Session(
        id=uuid.uuid4().hex,
        status="in_progress",
        questions=picked,
        created_at=now(),                       # ISO 8601, Asia/Tbilisi offset (AGENTS.md)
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
    remembered: dict | None = None      # what the candidate asked to save; written after the loop


def _turn_tools(session: Session, move: _Move, answer: str,
                user: str | None = None) -> dict[str, Tool]:
    """The session tools, bound to this session and this turn, plus remember_preference for a
    signed-in caller, bound to the caller the request named.

    They are not in src/tools.TOOLS: that registry is what both doors expose, and a tool that
    needs a live session or a signed-in caller cannot be served to a host that has neither.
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

    tools = {
        "give_hint": Tool("give_hint", GiveHint, give_hint, effect=CHANGES),
        "advance_question": Tool(
            "advance_question", AdvanceQuestion, advance_question, effect=CHANGES
        ),
    }
    if user is None:
        return tools                    # a visitor is never offered a memory write

    def remember_preference(args: RememberPreference) -> PreferenceOut:
        if not (args.topics or args.difficulty or args.round):
            raise ToolFailure(
                "nothing to remember: ask which topics, difficulty or round type they want saved"
            )
        known = bank_topics()
        unknown = [topic for topic in args.topics if topic not in known]
        if unknown:
            raise ToolFailure(
                f"not topics in the question bank: {', '.join(unknown)}. "
                f"Known topics: {', '.join(sorted(known))}"
            )
        move.remembered = {"topics": list(args.topics), "difficulty": args.difficulty,
                           "round": args.round}
        stored = memory.merged_preference(user, **move.remembered)
        return PreferenceOut(**stored, kept_for="180 days", delete_with="DELETE /me/memory",
                             note=SAVED_NOTE)

    tools["remember_preference"] = Tool(
        "remember_preference", RememberPreference, remember_preference,
        effect=ADDS, offered_to=SIGNED_IN,
    )
    return tools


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
    reply_text: str | None = None       # the guarded reply, before any server notice
    notice: str | None = None           # what the server says it saved, if anything


def _record(store: SessionStore, session: Session, turn: Turn, step: dict[str, Any],
            reply_text: str | None = None, notice: str | None = None) -> TurnResult:
    session.turns.append(turn)
    store.save(session)
    return TurnResult(session=session, turn=turn, step=step, reply_text=reply_text, notice=notice)


def _begin(store: SessionStore, session_id: str, answer: str,
           code_snapshot: str | None) -> tuple[Session, dict | None, Turn]:
    session = store.get(session_id)
    if session is None:
        raise UnknownSessionError(session_id)
    question = current_question(session)
    turn = Turn(
        index=len(session.turns),
        question_id=question["id"] if question else None,
        answer=answer,
        code_snapshot=code_snapshot,
        created_at=now(),
    )
    return session, question, turn


def _forbidden(session: Session, question: dict) -> list[str]:
    """What a reply may never repeat: the reference solution and every rung not served yet."""
    used = session.hints_used.get(question["id"], 0)
    return [question.get("reference_solution") or "", *question.get("hints", [])[used:]]


def _saved_line(stored: dict) -> str:
    """The server's own sentence after a memory write: what was stored and how to delete it."""
    parts = []
    if stored.get("topics"):
        parts.append("focus on " + ", ".join(stored["topics"]))
    if stored.get("difficulty"):
        parts.append(f"{stored['difficulty']} difficulty")
    if stored.get("round"):
        parts.append(f"{stored['round']} rounds")
    return (f"Saved: {'; '.join(parts)}. "
            "You can delete this any time from Memory, or with DELETE /me/memory.")


def _finish(store: SessionStore, session: Session, question: dict, turn: Turn, move: _Move,
            reply, user: str | None) -> TurnResult:
    """Apply the recorded move, pick the step, write what was asked to be remembered, record."""
    forbidden = _forbidden(session, question)
    if move.advanced:
        session.current_index += 1
    if move.hint_index is not None:
        session.hints_used[question["id"]] = move.hint_index + 1

    reply_text = None
    if move.advanced:
        step: dict[str, Any] = _next_question_step(session)
    elif move.hint_index is not None:
        step = {"type": "hint", "hint": move.hint}
    else:
        text = reply.text if reply.status == "answered" else STOPPED_REPLY
        if getattr(reply, "truncated", False):
            text = trim_unfinished(text)        # never show half a sentence cut off at the cap
        reply_text = safe_reply(text, forbidden=forbidden)
        step = {"type": "reply", "message": reply_text}

    notice = None
    if move.remembered is not None and user is not None:
        notice = _saved_line(memory.remember_preference(user, **move.remembered))
        step["message"] = f"{step['message']} {notice}" if step.get("message") else notice
    return _record(store, session, turn, step, reply_text=reply_text, notice=notice)


def submit_turn(
    store: SessionStore,
    session_id: str,
    answer: str = "",
    code_snapshot: str | None = None,
    llm: Callable | None = None,
    user: str | None = None,
) -> TurnResult:
    """Record one turn and return the next step.

    The model chooses one of four moves and the server enforces the policy: a reply (no state
    change), a hint (the next rung of the ladder), an advance (the next question) or, once the
    questions run out, complete. Silence never advances because advance_question refuses it.
    `user` is the signed-in caller from the request, never from the model.
    """
    answer = answer or ""
    session, question, turn = _begin(store, session_id, answer, code_snapshot)
    if question is None:
        return _record(store, session, turn, _next_question_step(session))

    move = _Move()
    offered = {**tools_for(user), **_turn_tools(session, move, answer, user)}
    try:
        reply = act(
            _brief(session, question, answer, code_snapshot),
            tools=offered,
            system=INTERVIEWER,
            llm=llm or complete_tools,
            caller=user,
        )
    except Exception as exc:
        raise InterviewerUnavailable() from exc
    return _finish(store, session, question, turn, move, reply, user)


# Read by the model in the remember_preference result, so it does not confirm the save twice.
SAVED_NOTE = ("The server tells the candidate what was saved and how to delete it. "
              "Do not repeat that; continue the interview.")


UNAVAILABLE = {"error": "the interviewer is unavailable right now. Try the same turn again",
               "field": "model"}


def submit_turn_stream(
    store: SessionStore,
    session_id: str,
    answer: str = "",
    code_snapshot: str | None = None,
    llm: Callable | None = None,
    user: str | None = None,
) -> Generator[tuple[str, dict], None, None]:
    """submit_turn(), streamed (docs/decisions/0008-stream-sentences-after-the-guard.md).

    Yields ("sentence", {"text"}) for each sentence that passed the guard, ("tool", {"tool",
    "ok"}) after each tool call, then ("step", TurnOut as JSON) and ("done", {"ttft_ms",
    "tokens_in", "tokens_out", "cost_usd"}). A model failure yields ("error", {"error",
    "field"}) and records nothing. The forbidden passages are fixed at the start of the turn,
    the stricter choice.

    This function is not a generator itself: it loads the session first, so an unknown session
    raises UnknownSessionError here and the endpoint can still answer 404 before streaming.
    """
    answer = answer or ""
    session, question, turn = _begin(store, session_id, answer, code_snapshot)
    return _stream_turn(store, session, question, turn, answer, code_snapshot, llm, user)


def _stream_turn(store: SessionStore, session: Session, question: dict | None, turn: Turn,
                 answer: str, code_snapshot: str | None, llm: Callable | None,
                 user: str | None) -> Generator[tuple[str, dict], None, None]:
    rounds: list[dict] = []

    def done() -> dict:
        costs = [r["cost_usd"] for r in rounds if r["cost_usd"] is not None]
        return {
            "ttft_ms": next((r["ttft_ms"] for r in rounds if r["ttft_ms"] is not None), None),
            "tokens_in": sum(r["tokens_in"] for r in rounds),
            "tokens_out": sum(r["tokens_out"] for r in rounds),
            "cost_usd": round(sum(costs), 6) if costs else None,
        }

    if question is None:
        result = _record(store, session, turn, _next_question_step(session))
        yield "step", to_turn_out(result).model_dump(mode="json")
        yield "done", done()
        return

    move = _Move()
    offered = {**tools_for(user), **_turn_tools(session, move, answer, user)}
    gate = SentenceGate(_forbidden(session, question))
    events = act_events(
        _brief(session, question, answer, code_snapshot),
        tools=offered,
        system=INTERVIEWER,
        llm=llm or stream,
        caller=user,
    )
    try:
        while True:
            try:
                kind, data = next(events)
            except StopIteration as stop:
                reply = stop.value
                break
            if kind == "text":
                if move.advanced or move.hint_index is not None:
                    continue            # the state moved: the step event speaks for this turn
                for sentence in gate.feed(data["text"]):
                    yield "sentence", {"text": sentence}
            elif kind == "tool":
                yield "tool", data
            elif kind == "round":
                rounds.append(data)
    except Exception:
        yield "error", dict(UNAVAILABLE)
        return

    if not (move.advanced or move.hint_index is not None):
        for sentence in gate.close(fallback=False, unfinished=reply.truncated):
            yield "sentence", {"text": sentence}
    result = _finish(store, session, question, turn, move, reply, user)
    if result.reply_text is not None and gate.kept == 0:
        yield "sentence", {"text": result.reply_text}    # FALLBACK or STOPPED_REPLY: our text
    if result.notice:
        yield "sentence", {"text": result.notice}
    yield "step", to_turn_out(result).model_dump(mode="json")
    yield "done", done()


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
# sessions. Since Week 6 it is memory.db, with the lifetimes in docs/state-contract.md.
STORE = SQLiteSessionStore()
