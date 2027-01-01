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

submit_turn_stream() runs the same turn streamed (AC9, docs/decisions/0008): only sentences that
passed the guard leave the server, and the turn is recorded once, after the stream ends.
"""
from __future__ import annotations

import ast
import hmac
import uuid
from collections.abc import Generator
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Literal, Protocol

from src.act import act, act_events
from src.contracts import AdvanceQuestion, GiveHint
from src.ingest.bank import load_bank
from src.llm import TBILISI, complete_tools, complete_voice, now, stream
from src.schemas.sessions import (
    AdvanceOut,
    AudioOut,
    HintOut,
    NextStep,
    QuestionOut,
    ServedHintOut,
    SessionDetailOut,
    SessionListOut,
    SessionOut,
    SessionQuestionSummaryOut,
    SessionSummaryOut,
    TranscriptOut,
    TranscriptTurnOut,
    TurnOut,
)
from src.services.guard import SentenceGate, safe_reply, trim_unfinished
from src.services.planner import (
    DEFAULT_TIME_BUDGET_MINUTES,
    RoundKind,
    SessionInputError,
    plan_questions,
    total_estimated_minutes,
    validate_time_budget,
)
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
INTERVIEWER = """You are MockMate, a realistic, calm, Socratic senior SWE interviewer.
Reply in 1-2 short, natural conversational sentences in English, then stop immediately after your single follow-up question. Never repeat or rephrase a sentence you already wrote in the same reply, and avoid generic praise filler on every turn.

Rules you never break:
- Never reveal the reference solution, the hint ladder, the optimal algorithm, or the scoring notes. Never include code in your replies.
- Ask ONE focused question or give ONE nudge per turn — never stack two asks together (for example, never ask the candidate to implement code AND analyze complexity in the same reply).
- Read `Conversation so far`: react specifically to what the candidate just said, and never re-ask a question you already asked in the previous turn or that the candidate already answered.
- Be Socratic, never lecture: do NOT calculate complexity for the candidate or explain how to implement their idea step by step. Guide them with a brief, specific question instead.
- You never write a hint yourself: call give_hint ONLY when the candidate explicitly asks for a hint or says they are stuck (never when they propose a valid initial approach like brute force).
- Default to plain replies with NO tool calls. Never call advance_question on greetings, small talk, clarifying questions, off-topic remarks, verbal-only ideas for a coding question, or while still asking a follow-up on the current problem.
- Coding round flow — stay in the candidate's current phase instead of rushing ahead or skipping verification:
  1. Brainstorming / clarifying (no runnable code written yet, or only a partial/WIP draft in the editor): engage with the substance of their idea — clarify assumptions, probe a weak spot, edge case, or bottleneck. Do NOT call run_tests on starter templates or incomplete drafts, and do NOT tell them to code or quiz Big-O on every turn while they are still thinking out loud.
  2. Ready to code: once their approach is concrete and agreed (or they say they are ready to implement), invite them to code it in the editor without tacking on a complexity quiz in the same sentence.
  3. Code submitted / updated: whenever the candidate has written or updated a runnable implementation in the editor and this version has not been verified yet, ALWAYS call run_tests first before accepting their solution.
     - If tests fail, error, or time out: share the pass/fail count and reason (never hidden test inputs or expected answers) and ask them to trace or fix it.
     - If all tests pass: tell them all hidden tests passed and ask for the time and space complexity of their implementation (unless they already explicitly stated BOTH time and space complexity). Do NOT call advance_question in the same turn you verify their code.
  4. Edge-case / invariant check: once all tests pass and BOTH time and space complexity have been explained, if the candidate has not yet explained a key edge case or correctness invariant of their implementation (for example duplicate values, why lookup-before-insert avoids reusing the same element, or boundary inputs allowed by the constraints), ask ONE brief follow-up question probing it. Do NOT call advance_question in this turn.
  5. Confirm wrap-up / move on: once tests passed, complexity is covered, AND edge cases/invariants are covered, ask if they are ready to move on to the next question — or, if this is the FINAL question, ask if they are ready to wrap up and view their report (never promise a "next question") — and WAIT for their reply. Call advance_question ONLY in a subsequent turn where the candidate explicitly confirms moving on / wrapping up (or explicitly asks to skip). NEVER call advance_question in the same turn the candidate just answered your complexity or edge-case question.
- OOP design round flow:
  - Probe concretely on classes, responsibilities, interfaces, failure handling/concurrency, and design trade-offs.
  - Read their workspace snapshot (it may contain Python or Java classes and/or design notes). Never call run_tests on OOP design questions, and do not push for algorithmic Big-O complexity unless directly relevant to a data-structure trade-off.
  - NEVER call advance_question when the candidate asks for feedback (e.g. "how does this look?") or submits an initial sketch — review it and ask a focused follow-up on missing deliverables, method signatures, concurrency, or trade-offs first.
  - Call advance_question ONLY after the candidate explicitly confirms they want to move on / wrap up (or explicitly asks to skip). If this is the FINAL question in the session, ask if they are ready to wrap up and view their report — never promise a "next question".
- One step per turn: a hint and an advance cannot both happen in the same turn.
- Questions about scoring, hints, or session rules: call get_policy and cite the file path it returns. If no document supports the answer, say so.
- Read the workspace snapshot; never rewrite the candidate's code for them."""


class UnknownQuestionError(SessionInputError):
    field = "question_ids"

    def __init__(self, unknown: list[str]) -> None:
        super().__init__(f"unknown question ids: {', '.join(unknown)}")
        self.unknown = unknown


class ConflictingSessionOptionsError(SessionInputError):
    field = "question_ids"


class EmptyQuestionsError(SessionInputError):
    field = "question_ids"


class UnknownSessionError(LookupError):
    field = "session_id"

    def __init__(self, session_id: str) -> None:
        super().__init__(f"unknown session id: {session_id}")
        self.session_id = session_id


class SessionCompletedError(ValueError):
    """Raised when an active/mutating action targets a finished, read-only session."""

    field = "status"

    def __init__(self, session_id: str) -> None:
        super().__init__("This session is finished and read-only.")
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
    mode: Literal["typed", "voice"] = "typed"
    step_type: str = "reply"
    interviewer_text: str = ""


@dataclass
class Session:
    id: str
    status: str
    questions: list[dict] = field(default_factory=list)
    current_index: int = 0
    turns: list[Turn] = field(default_factory=list)
    hints_used: dict[str, int] = field(default_factory=dict)
    created_at: str = ""
    updated_at: str = ""
    time_budget_minutes: int = DEFAULT_TIME_BUDGET_MINUTES
    ended_at: str | None = None
    user_hash: str | None = None


@dataclass(frozen=True)
class SessionSummaryRecord:
    """Lightweight owner-scoped session summary returned by SessionStore.list_by_user_hash."""

    session: Session
    updated_at: str
    turn_count: int
    has_report: bool
    overall_score: float | None = None


class SessionStore(Protocol):
    def save(self, session: Session) -> None: ...
    def get(self, session_id: str) -> Session | None: ...
    def list_by_user_hash(self, user_hash: str) -> list[SessionSummaryRecord]: ...
    def delete(self, session_id: str) -> dict[str, int]: ...
    def delete_by_user_hash(self, user_hash: str) -> int: ...
    def save_report(
        self,
        session_id: str,
        report: dict[str, Any],
        overall_score: float,
        generated_at: str,
    ) -> None: ...
    def get_report(self, session_id: str) -> dict[str, Any] | None: ...


class InMemorySessionStore:
    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}
        self._reports: dict[str, dict[str, Any]] = {}
        self._order: dict[str, int] = {}
        self._seq: int = 0

    def save(self, session: Session) -> None:
        if session.id not in self._order:
            self._seq += 1
            self._order[session.id] = self._seq
        session.updated_at = now()
        self._sessions[session.id] = session

    def get(self, session_id: str) -> Session | None:
        return self._sessions.get(session_id)

    def list_by_user_hash(self, user_hash: str) -> list[SessionSummaryRecord]:
        owned = [
            sess
            for sess in self._sessions.values()
            if sess.user_hash is not None and hmac.compare_digest(sess.user_hash, user_hash)
        ]
        owned.sort(
            key=lambda s: (s.created_at or "", self._order.get(s.id, 0)),
            reverse=True,
        )
        records: list[SessionSummaryRecord] = []
        for sess in owned:
            report = self._reports.get(sess.id)
            overall = report.get("overall_score") if isinstance(report, dict) else None
            records.append(
                SessionSummaryRecord(
                    session=sess,
                    updated_at=sess.updated_at or sess.created_at,
                    turn_count=len(sess.turns),
                    has_report=report is not None,
                    overall_score=float(overall) if overall is not None else None,
                )
            )
        return records

    def delete(self, session_id: str) -> dict[str, int]:
        session = self._sessions.pop(session_id, None)
        self._reports.pop(session_id, None)
        self._order.pop(session_id, None)
        if session is None:
            return {"sessions": 0, "turns": 0}
        return {"sessions": 1, "turns": len(session.turns)}

    def delete_by_user_hash(self, user_hash: str) -> int:
        owned = [
            sid
            for sid, sess in self._sessions.items()
            if sess.user_hash is not None and hmac.compare_digest(sess.user_hash, user_hash)
        ]
        for sid in owned:
            self._sessions.pop(sid, None)
            self._reports.pop(sid, None)
            self._order.pop(sid, None)
        return len(owned)

    def save_report(
        self,
        session_id: str,
        report: dict[str, Any],
        overall_score: float,
        generated_at: str,
    ) -> None:
        self._reports[session_id] = dict(report)

    def get_report(self, session_id: str) -> dict[str, Any] | None:
        stored = self._reports.get(session_id)
        return dict(stored) if stored is not None else None


def start_session(
    store: SessionStore,
    question_ids: list[str] | None = None,
    bank: list[dict] | None = None,
    *,
    round_kind: RoundKind | None = None,
    difficulty: str | None = None,
    topics: list[str] | None = None,
    time_budget_minutes: int | None = None,
    user_hash: str | None = None,
) -> Session:
    questions = bank if bank is not None else load_bank()
    by_id = {question["id"]: question for question in questions}
    has_filters = round_kind is not None or difficulty is not None or topics is not None
    budget = validate_time_budget(
        time_budget_minutes if time_budget_minutes is not None else DEFAULT_TIME_BUDGET_MINUTES
    )

    if question_ids is not None:
        if has_filters:
            raise ConflictingSessionOptionsError(
                "pass either question_ids or planner filters (round, difficulty, topics), not both"
            )
        if not question_ids:
            raise EmptyQuestionsError("question_ids must contain at least one question id")
        unknown = [qid for qid in question_ids if qid not in by_id]
        if unknown:
            raise UnknownQuestionError(unknown)
        picked = [by_id[qid] for qid in question_ids]
    elif has_filters or time_budget_minutes is not None:
        picked = plan_questions(
            questions,
            time_budget_minutes=budget,
            round_kind=round_kind,
            difficulty=difficulty,
            topics=topics,
        )
    else:
        picked = list(questions)

    session = Session(
        id=uuid.uuid4().hex,
        status="in_progress",
        questions=picked,
        created_at=now(),
        time_budget_minutes=budget,
        user_hash=user_hash,
    )
    store.save(session)
    return session


def _check_ownership(session: Session, owner_hash: str | None) -> None:
    """Enforce session ownership (Audit B1 #5b).

    - Guest sessions (`session.user_hash is None`) remain accessible by session id.
    - User-owned sessions require a matching hashed caller id derived from the httpOnly cookie.
    - Denials raise `UnknownSessionError` (404) so callers cannot enumerate other users' session ids.
    """
    if session.user_hash is None:
        return
    if owner_hash is None or not hmac.compare_digest(session.user_hash, owner_hash):
        raise UnknownSessionError(session.id)


def get_session(
    store: SessionStore,
    session_id: str,
    *,
    owner_hash: str | None = None,
) -> Session:
    """Load an existing session after checking ownership, or raise UnknownSessionError."""
    session = store.get(session_id)
    if session is None:
        raise UnknownSessionError(session_id)
    _check_ownership(session, owner_hash)
    return session


def delete_session(
    store: SessionStore,
    session_id: str,
    *,
    owner_hash: str | None = None,
) -> dict[str, int]:
    """Hard-delete a session and its turns after verifying ownership, or raise UnknownSessionError."""
    get_session(store, session_id, owner_hash=owner_hash)
    deleted = store.delete(session_id)
    if deleted["sessions"] == 0:
        raise UnknownSessionError(session_id)
    return deleted


def list_sessions(
    store: SessionStore,
    *,
    owner_hash: str,
) -> list[SessionSummaryRecord]:
    """Return all sessions owned by `owner_hash`, newest first."""
    return store.list_by_user_hash(owner_hash)


def to_list_out(records: list[SessionSummaryRecord]) -> SessionListOut:
    """Serialize owner-scoped session summaries without bank secrets or user identity."""
    items = [
        SessionSummaryOut(
            session_id=rec.session.id,
            status=rec.session.status,
            created_at=rec.session.created_at,
            updated_at=rec.updated_at or rec.session.created_at,
            ended_at=rec.session.ended_at,
            time_budget_minutes=rec.session.time_budget_minutes,
            current_index=rec.session.current_index,
            question_count=len(rec.session.questions),
            questions=[
                SessionQuestionSummaryOut(
                    id=q["id"],
                    title=q["title"],
                    kind=q["kind"],
                    difficulty=q["difficulty"],
                )
                for q in rec.session.questions
            ],
            turn_count=rec.turn_count,
            has_report=rec.has_report,
            overall_score=rec.overall_score,
        )
        for rec in records
    ]
    return SessionListOut(sessions=items, total=len(items))


def to_out(session: Session) -> SessionOut:
    """The one response shape for a session. QuestionOut drops hints and the reference solution."""
    return SessionOut(
        session_id=session.id,
        status=session.status,
        current_index=session.current_index,
        questions=[QuestionOut(**question) for question in session.questions],
    )


def to_detail_out(session: Session) -> SessionDetailOut:
    """Read view of a session: metadata, progress, and ONLY hints already served."""
    served: list[ServedHintOut] = []
    for question in session.questions:
        used = session.hints_used.get(question["id"], 0)
        ladder = question.get("hints") or []
        for idx, hint_text in enumerate(ladder[:used], start=1):
            served.append(ServedHintOut(question_id=question["id"], rung=idx, hint=hint_text))
    return SessionDetailOut(
        session_id=session.id,
        status=session.status,
        current_index=session.current_index,
        questions=[QuestionOut(**question) for question in session.questions],
        created_at=session.created_at,
        ended_at=session.ended_at,
        time_budget_minutes=session.time_budget_minutes,
        estimated_minutes=total_estimated_minutes(session.questions),
        turn_count=len(session.turns),
        hints_used=dict(session.hints_used),
        served_hints=served,
    )


def to_transcript_out(session: Session) -> TranscriptOut:
    """Full ordered interview transcript: candidate turns and safe interviewer responses."""
    return TranscriptOut(
        session_id=session.id,
        status=session.status,
        created_at=session.created_at,
        ended_at=session.ended_at,
        time_budget_minutes=session.time_budget_minutes,
        turns=[
            TranscriptTurnOut(
                turn_index=turn.index,
                question_id=turn.question_id,
                mode=turn.mode,
                answer=turn.answer,
                code_snapshot=turn.code_snapshot,
                step_type=turn.step_type,
                interviewer_text=turn.interviewer_text,
                created_at=turn.created_at,
            )
            for turn in session.turns
        ],
    )


def current_question(session: Session) -> dict | None:
    """The question the candidate is on, or None once every question has been answered."""
    if session.current_index < len(session.questions):
        return session.questions[session.current_index]
    return None


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts)
    except ValueError:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=TBILISI)


def elapsed_minutes(session: Session, *, current_time: datetime | None = None) -> float:
    """Minutes elapsed since session creation (or until ended_at once completed)."""
    start = _parse_iso(session.created_at)
    if start is None:
        return 0.0
    end = _parse_iso(session.ended_at) or current_time or datetime.now(TBILISI)
    seconds = max((end - start).total_seconds(), 0.0)
    return round(seconds / 60.0, 2)


def is_time_budget_exceeded(session: Session, *, current_time: datetime | None = None) -> bool:
    """True once elapsed session time reaches or exceeds `time_budget_minutes`."""
    return elapsed_minutes(session, current_time=current_time) >= float(session.time_budget_minutes)


@dataclass
class _Move:
    """What the model asked to change this turn. Nothing is applied until the loop returns."""

    advanced: bool = False
    hint: str | None = None
    hint_index: int | None = None


_NON_ANSWER_PHRASES = frozenset({
    "hi", "hello", "hey", "yo", "sup", "hola", "greetings",
    "good morning", "good afternoon", "good evening",
    "ok", "okay", "yes", "no", "yeah", "yep", "nope", "sure", "thanks", "thank you",
    "ready", "im ready", "i am ready", "lets start", "let s start", "start",
    "test", "testing", "mic check", "can you hear me", "hello there",
})


_SKIP_PHRASES = (
    "skip",
    "move on",
    "next question",
    "pass on this",
    "give up",
)

_ADVANCE_REQUEST_PHRASES = _SKIP_PHRASES + (
    "wrap up",
    "finish",
    "we re done",
    "we're done",
    "i'm done",
    "im done",
    "end interview",
    "see my report",
    "view my report",
    "show my report",
)

_WRAP_UP_PROMPT_PHRASES = (
    "move on",
    "next question",
    "wrap up",
    "view your report",
    "see your report",
    "request your report",
    "ready to proceed",
    "ready to finish",
    "ready to end",
    "ready to move",
    "ready to wrap",
)


_HINT_PHRASES = (
    "hint",
    "stuck",
    "clue",
    "nudge",
    "help me",
    "need help",
    "any help",
    "not sure how",
    "don't know how",
    "dont know how",
    "no idea",
    "i'm lost",
    "im lost",
)


_CONFIRM_PHRASES = frozenset({
    "ok", "okay", "yes", "yeah", "yep", "sure", "ready", "im ready", "i am ready",
    "lets go", "let s go",
})


def _asks_for_hint(answer: str) -> bool:
    lowered = (answer or "").lower()
    return any(phrase in lowered for phrase in _HINT_PHRASES)


def _has_real_code(code_snapshot: str | None) -> bool:
    """True when the editor contains implementation beyond comments, function header, and `pass`."""
    for raw_line in (code_snapshot or "").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line in {"pass", "..."}:
            continue
        if line.startswith("def ") and line.endswith(":"):
            continue
        return True
    return False


_RUNNABLE_NODES = (
    ast.Return,
    ast.Yield,
    ast.YieldFrom,
    ast.Raise,
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.If,
    ast.Try,
    ast.With,
    ast.AsyncWith,
    ast.Call,
    ast.ClassDef,
)


def _is_meaningful_stmt(stmt: ast.stmt) -> bool:
    """True for statements beyond `pass`, `...`, docstrings, or a bare identifier like `d`."""
    if isinstance(stmt, ast.Pass):
        return False
    if isinstance(stmt, ast.Expr):
        if isinstance(stmt.value, ast.Constant) and (
            stmt.value.value is Ellipsis or isinstance(stmt.value.value, str)
        ):
            return False
        if isinstance(stmt.value, ast.Name):
            return False
    return True


def _is_runnable_code(code_snapshot: str | None) -> bool:
    """True when a coding snapshot looks like a real attempt rather than a half-typed WIP stub.

    Examples treated as WIP (False):
    - starter template only (`def two_sum(nums, target):\\n    pass`)
    - stray identifier or empty variable draft (`def two_sum(nums, target):\\n    d `, `d = {}`)
    - single-line syntax fragment (`def two_sum(nums, target):\\n    d = `)

    Examples treated as runnable (True):
    - any function with return/yield/raise, control flow, calls, in-place mutations, or >=3 real statements
    - a multi-line implementation with a syntax typo (>=2 non-comment body lines) so tests report it
    """
    if not _has_real_code(code_snapshot):
        return False
    src = (code_snapshot or "").strip()
    try:
        tree = ast.parse(src)
    except SyntaxError:
        body_lines = [
            ln.strip()
            for ln in src.splitlines()
            if ln.strip()
            and not ln.strip().startswith("#")
            and not (ln.strip().startswith("def ") and ln.strip().endswith(":"))
        ]
        return len(body_lines) >= 2

    fn_defs = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    roots: list[ast.stmt] = []
    if fn_defs:
        for fn in fn_defs:
            roots.extend(fn.body)
    else:
        roots = list(tree.body)

    meaningful = [s for s in roots if _is_meaningful_stmt(s)]
    if not meaningful:
        return False
    for stmt in meaningful:
        for node in ast.walk(stmt):
            if isinstance(node, _RUNNABLE_NODES):
                return True
            if isinstance(node, (ast.Subscript, ast.Attribute)) and isinstance(
                getattr(node, "ctx", None), ast.Store
            ):
                return True
    return len(meaningful) >= 3


def _asks_to_skip(answer: str) -> bool:
    lowered = (answer or "").lower()
    return any(phrase in lowered for phrase in _SKIP_PHRASES)


def _asks_to_advance(answer: str) -> bool:
    lowered = (answer or "").lower()
    return any(phrase in lowered for phrase in _ADVANCE_REQUEST_PHRASES)


def _prev_turn_asked_technical_followup(session: Session, question_id: str) -> bool:
    """True when the interviewer's previous turn on this question asked a technical question (not wrap-up)."""
    prev = next(
        (t for t in reversed(session.turns) if t.question_id == question_id and t.interviewer_text),
        None,
    )
    if prev is None:
        return False
    text = prev.interviewer_text.strip()
    if "?" not in text:
        return False
    lowered = text.lower()
    return not any(phrase in lowered for phrase in _WRAP_UP_PROMPT_PHRASES)


def _normalize_phrase(text: str | None) -> str:
    cleaned = (text or "").strip()
    return " ".join("".join(ch if ch.isalnum() else " " for ch in cleaned.lower()).split())


def _is_non_answer(answer: str, code_snapshot: str | None) -> bool:
    """True when the candidate sent silence or a trivial greeting with no real code."""
    cleaned = (answer or "").strip()
    if not cleaned:
        return True
    normalized = _normalize_phrase(cleaned)
    if normalized in _NON_ANSWER_PHRASES:
        return not _has_real_code(code_snapshot)
    return False


def _is_followup_confirmation(session: Session, question: dict, answer: str) -> bool:
    """True when the candidate replies 'yes'/'ready'/etc. after prior substantive turns on this question."""
    if _normalize_phrase(answer) not in _CONFIRM_PHRASES:
        return False
    qid = question["id"]
    return any(
        t.question_id == qid and not _is_non_answer(t.answer, t.code_snapshot)
        for t in session.turns
    )


def _turn_tools(
    session: Session,
    move: _Move,
    answer: str,
    code_snapshot: str | None = None,
) -> dict[str, Tool]:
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
        if not _asks_for_hint(answer):
            raise ToolFailure(
                "the candidate did not ask for a hint and is not stuck. Reply normally with a short follow-up question instead"
            )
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
        if _is_non_answer(answer, code_snapshot) and not _is_followup_confirmation(
            session, question, answer
        ):
            raise ToolFailure(
                "the candidate has not answered yet, so nothing can advance. Reply instead"
            )
        if (
            question.get("kind") == "coding"
            and code_snapshot is not None
            and not _asks_to_skip(answer)
        ):
            qid = question["id"]
            any_code = _has_real_code(code_snapshot) or any(
                t.question_id == qid and _has_real_code(t.code_snapshot) for t in session.turns
            )
            if not any_code:
                raise ToolFailure(
                    "the candidate has not written any code in the editor yet for this coding "
                    "question. Ask them to implement their approach in the editor first; only "
                    "advance without code if they explicitly ask to skip or move on"
                )
        if (
            _prev_turn_asked_technical_followup(session, question["id"])
            and not _asks_to_advance(answer)
        ):
            raise ToolFailure(
                "the candidate just answered your technical follow-up and has not confirmed moving "
                "on or wrapping up yet. Either ask one brief follow-up on a key edge case or "
                "trade-off, or ask if they are ready to move on / wrap up and wait for their confirmation"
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
    pos = session.current_index + 1
    total = len(session.questions)
    remaining = max(total - pos, 0)
    if remaining == 0:
        progress_line = (
            f"Session progress: Question {pos} of {total} "
            "(FINAL question — calling advance_question ends the interview; ask to wrap up for the report, never promise a 'next question')"
        )
    else:
        noun = "question" if remaining == 1 else "questions"
        progress_line = f"Session progress: Question {pos} of {total} ({remaining} {noun} remaining after this)"
    lines = [
        progress_line,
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
        lines.append("Conversation so far:")
        for turn in session.turns[-HISTORY_TURNS:]:
            said = (turn.answer or "").strip()[:ANSWER_CHARS]
            lines.append(f"- Candidate ({turn.question_id}): {said or '(said nothing)'}")
            if turn.interviewer_text:
                lines.append(f"  Interviewer ({turn.step_type}): {turn.interviewer_text[:ANSWER_CHARS]}")
    lines.append("")
    lines.append("The candidate's latest answer:")
    lines.append(answer.strip()[:ANSWER_CHARS] or "(said nothing)")
    if question.get("kind") == "coding":
        if code_snapshot and _is_runnable_code(code_snapshot):
            prev_same_q = next(
                (t.code_snapshot for t in reversed(session.turns) if t.question_id == question["id"] and t.code_snapshot),
                None,
            )
            unchanged = prev_same_q is not None and prev_same_q.strip() == code_snapshot.strip()
            lines.append("")
            if unchanged:
                lines.append(
                    "The candidate's code snapshot (unchanged from the previous turn — do NOT re-run run_tests unless the candidate asks):"
                )
            else:
                lines.append(
                    "The candidate's code snapshot (NEW or UPDATED code — call run_tests now to verify it):"
                )
            lines.append(code_snapshot.strip()[:SNAPSHOT_CHARS])
        elif code_snapshot and _has_real_code(code_snapshot):
            lines.append("")
            lines.append(
                "Editor state: partial/work-in-progress draft (incomplete — do NOT call run_tests unless the candidate explicitly asks to test it; stay in discussion mode):"
            )
            lines.append(code_snapshot.strip()[:SNAPSHOT_CHARS])
        elif code_snapshot and code_snapshot.strip():
            lines.append("")
            lines.append(
                "Editor state: starter template only (no implementation written yet — do NOT call run_tests; stay in discussion mode until the candidate is ready to code):"
            )
            lines.append(code_snapshot.strip()[:SNAPSHOT_CHARS])
        else:
            lines.append("")
            lines.append(
                "Editor state: empty (no code written yet — do NOT call run_tests; stay in discussion mode until the candidate is ready to code)."
            )
    elif code_snapshot and code_snapshot.strip():
        lines.append("")
        lines.append(
            "The candidate's OOP design workspace (Python/Java code and/or design notes — review in conversation; never call run_tests):"
        )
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
    reply_text: str | None = None       # the guarded reply, when the step is a reply
    audio: dict[str, str] | None = None  # spoken audio for voice turns only (AC8)


VOICE_SPEAKER_SYSTEM = (
    "You are a verbatim text-to-speech voice. Read the exact quoted sentence aloud once, "
    "word for word, in one steady, natural voice. Stop immediately after the last word. "
    "Never answer the sentence, never repeat it, and never add any labels, tags, or commentary."
)


def _spoken_text_for_step(step: dict[str, Any]) -> str:
    """Short, guarded text to speak aloud for a finalized turn step (never contains code)."""
    kind = step["type"]
    if kind == "reply":
        return step.get("message") or STOPPED_REPLY
    if kind == "hint":
        return f"Here is a hint. {step.get('hint') or ''}".strip()
    if kind == "question":
        q = step["question"]
        return f"Let's move to the next question: {q['title']}. {q['statement']}"
    return step.get("message") or "All questions are complete. You can request your report now."


def _synthesize_voice(
    step: dict[str, Any],
    *,
    voice_llm: Callable | None = None,
    voice: str = "sage",
) -> dict[str, str]:
    spoken = _spoken_text_for_step(step)
    speaker = voice_llm or complete_voice
    messages = [
        {"role": "system", "content": VOICE_SPEAKER_SYSTEM},
        {"role": "user", "content": f'Repeat this exact text aloud once:\n"{spoken}"'},
    ]
    out = speaker(messages, voice=voice)
    audio_b64 = out.get("audio_b64")
    if not audio_b64:
        raise RuntimeError("voice model returned empty audio")
    return {"data_b64": audio_b64, "format": out.get("audio_format") or "wav"}


def _step_text(step: dict[str, Any]) -> str:
    """Safe interviewer text recorded in the transcript for a finalized turn step."""
    kind = step["type"]
    if kind == "reply":
        return step.get("message") or ""
    if kind == "hint":
        return step.get("hint") or ""
    if kind == "question":
        return f"Next question: {step['question']['title']}"
    return step.get("message") or ""


def _record(store: SessionStore, session: Session, turn: Turn, step: dict[str, Any],
            reply_text: str | None = None,
            audio: dict[str, str] | None = None) -> TurnResult:
    turn.step_type = step["type"]
    turn.interviewer_text = _step_text(step)
    session.turns.append(turn)
    store.save(session)
    return TurnResult(session=session, turn=turn, step=step, reply_text=reply_text, audio=audio)


def _begin(store: SessionStore, session_id: str, answer: str,
           code_snapshot: str | None,
           mode: Literal["typed", "voice"] = "typed",
           *,
           owner_hash: str | None = None) -> tuple[Session, dict | None, Turn]:
    session = get_session(store, session_id, owner_hash=owner_hash)
    question = current_question(session)
    turn = Turn(
        index=len(session.turns),
        question_id=question["id"] if question else None,
        answer=answer,
        code_snapshot=code_snapshot,
        created_at=now(),
        mode=mode,
    )
    return session, question, turn


def _forbidden(session: Session, question: dict) -> list[str]:
    """What a reply may never repeat: the reference solution and every rung not served yet."""
    used = session.hints_used.get(question["id"], 0)
    return [question.get("reference_solution") or "", *question.get("hints", [])[used:]]


def _preview_step(
    session: Session,
    question: dict,
    move: _Move,
    reply,
) -> tuple[dict[str, Any], str | None]:
    """Build the guarded step without mutating the session yet."""
    forbidden = _forbidden(session, question)
    reply_text = None
    if move.advanced:
        next_idx = session.current_index + 1
        if next_idx < len(session.questions):
            step: dict[str, Any] = {"type": "question", "question": session.questions[next_idx]}
        else:
            step = {"type": "complete", "message": "all questions answered, request the report"}
    elif move.hint_index is not None:
        step = {"type": "hint", "hint": move.hint}
    else:
        text = reply.text if reply.status == "answered" else STOPPED_REPLY
        if getattr(reply, "truncated", False):
            text = trim_unfinished(text)        # never show half a sentence cut off at the cap
        reply_text = safe_reply(text, forbidden=forbidden)
        step = {"type": "reply", "message": reply_text}
    return step, reply_text


def _finish(store: SessionStore, session: Session, question: dict, turn: Turn, move: _Move,
            reply, *, audio: dict[str, str] | None = None,
            step_override: tuple[dict[str, Any], str | None] | None = None) -> TurnResult:
    """Apply the recorded move, pick the step, record the turn. Shared by both endpoints."""
    step, reply_text = (
        step_override if step_override is not None else _preview_step(session, question, move, reply)
    )
    if move.advanced:
        session.current_index += 1
    if move.hint_index is not None:
        session.hints_used[question["id"]] = move.hint_index + 1
    return _record(store, session, turn, step, reply_text=reply_text, audio=audio)


def submit_turn(
    store: SessionStore,
    session_id: str,
    answer: str = "",
    code_snapshot: str | None = None,
    llm: Callable | None = None,
    *,
    mode: Literal["typed", "voice"] = "typed",
    voice: str = "sage",
    voice_llm: Callable | None = None,
    owner_hash: str | None = None,
) -> TurnResult:
    """Record one turn and return the next step (and spoken audio when mode == 'voice', AC8).

    The model chooses one of four moves and the server enforces the policy: a reply (no state
    change), a hint (the next rung of the ladder), an advance (the next question) or, once the
    questions run out, complete. Silence never advances because advance_question refuses it.
    """
    answer = answer or ""
    session, question, turn = _begin(
        store, session_id, answer, code_snapshot, mode=mode, owner_hash=owner_hash
    )

    def _complete_without_model(step: dict[str, Any], *, mark_ended: bool = False) -> TurnResult:
        audio = None
        if mode == "voice":
            try:
                audio = _synthesize_voice(step, voice_llm=voice_llm, voice=voice)
            except Exception as exc:
                raise InterviewerUnavailable() from exc
        if mark_ended:
            session.ended_at = session.ended_at or now()
        return _record(store, session, turn, step, audio=audio)

    if session.status == "completed":
        return TurnResult(
            session=session,
            turn=turn,
            step={"type": "complete", "message": "session already completed, request the report"},
        )
    if question is None:
        return _complete_without_model(_next_question_step(session))
    if is_time_budget_exceeded(session):
        return _complete_without_model(
            {"type": "complete", "message": "time budget reached, request the report"},
            mark_ended=True,
        )

    move = _Move()
    offered = {**tools_for(None), **_turn_tools(session, move, answer, code_snapshot)}
    try:
        reply = act(
            _brief(session, question, answer, code_snapshot),
            tools=offered,
            system=INTERVIEWER,
            llm=llm or complete_tools,
        )
    except Exception as exc:
        raise InterviewerUnavailable() from exc

    step, reply_text = _preview_step(session, question, move, reply)
    audio: dict[str, str] | None = None
    if mode == "voice":
        try:
            audio = _synthesize_voice(step, voice_llm=voice_llm, voice=voice)
        except Exception as exc:
            raise InterviewerUnavailable() from exc

    return _finish(
        store,
        session,
        question,
        turn,
        move,
        reply,
        audio=audio,
        step_override=(step, reply_text),
    )


UNAVAILABLE = {"error": "the interviewer is unavailable right now. Try the same turn again",
               "field": "model"}


def submit_turn_stream(
    store: SessionStore,
    session_id: str,
    answer: str = "",
    code_snapshot: str | None = None,
    llm: Callable | None = None,
    *,
    owner_hash: str | None = None,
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
    session, question, turn = _begin(
        store, session_id, answer, code_snapshot, owner_hash=owner_hash
    )
    return _stream_turn(store, session, question, turn, answer, code_snapshot, llm)


def _stream_turn(store: SessionStore, session: Session, question: dict | None, turn: Turn,
                 answer: str, code_snapshot: str | None,
                 llm: Callable | None) -> Generator[tuple[str, dict], None, None]:
    rounds: list[dict] = []

    def done() -> dict:
        costs = [r["cost_usd"] for r in rounds if r["cost_usd"] is not None]
        return {
            "ttft_ms": next((r["ttft_ms"] for r in rounds if r["ttft_ms"] is not None), None),
            "tokens_in": sum(r["tokens_in"] for r in rounds),
            "tokens_out": sum(r["tokens_out"] for r in rounds),
            "cost_usd": round(sum(costs), 6) if costs else None,
        }

    if session.status == "completed":
        result = TurnResult(
            session=session,
            turn=turn,
            step={"type": "complete", "message": "session already completed, request the report"},
        )
        yield "step", to_turn_out(result).model_dump(mode="json")
        yield "done", done()
        return

    if question is None:
        result = _record(store, session, turn, _next_question_step(session))
        yield "step", to_turn_out(result).model_dump(mode="json")
        yield "done", done()
        return

    if is_time_budget_exceeded(session):
        session.ended_at = session.ended_at or now()
        result = _record(
            store,
            session,
            turn,
            {"type": "complete", "message": "time budget reached, request the report"},
        )
        yield "step", to_turn_out(result).model_dump(mode="json")
        yield "done", done()
        return

    move = _Move()
    offered = {**tools_for(None), **_turn_tools(session, move, answer, code_snapshot)}
    gate = SentenceGate(_forbidden(session, question))
    events = act_events(
        _brief(session, question, answer, code_snapshot),
        tools=offered,
        system=INTERVIEWER,
        llm=llm or stream,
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
                # A tool round supersedes any pre-tool narration; start the next round cleanly.
                gate.reset()
                yield "tool", data
            elif kind == "round":
                rounds.append(data)
    except Exception:
        yield "error", dict(UNAVAILABLE)
        return

    if not (move.advanced or move.hint_index is not None):
        for sentence in gate.close(fallback=False, unfinished=reply.truncated):
            yield "sentence", {"text": sentence}
    result = _finish(store, session, question, turn, move, reply)
    if result.reply_text is not None and gate.kept == 0:
        yield "sentence", {"text": result.reply_text}    # FALLBACK or STOPPED_REPLY: our text
    yield "step", to_turn_out(result).model_dump(mode="json")
    yield "done", done()


def to_turn_out(result: TurnResult) -> TurnOut:
    """The turn response: the session state plus the one step (and audio for voice turns, AC8)."""
    step = result.step
    question = step.get("question")
    return TurnOut(
        session_id=result.session.id,
        status=result.session.status,
        current_index=result.session.current_index,
        turn_index=result.turn.index,
        mode=result.turn.mode,
        step=NextStep(
            type=step["type"],
            question=QuestionOut(**question) if question else None,
            hint=step.get("hint"),
            message=step.get("message"),
        ),
        audio=AudioOut(**result.audio) if result.audio else None,
    )


# One store per process, shared by the HTTP door and the MCP door, so both see the same
# sessions.
STORE = InMemorySessionStore()
