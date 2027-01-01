"""Rubric grading service for finished or time-boxed interview sessions (AC3).

Reads the canonical rubric from `data/corpus/rubric/rubric.md`, grades every question in the
session through `src/llm.py::complete(..., schema=REPORT_LLM_SCHEMA)` (so every call is logged
per AC5), computes `overall_score` deterministically on the server, filters report prose through
the anti-leak guard, and persists the report in `SessionStore` for idempotent reads.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from pydantic import ValidationError

from src.llm import complete, now
from src.schemas.report import (
    PRACTICE_ONLY_NOTICE,
    REPORT_LLM_SCHEMA,
    RUBRIC_VERSION,
    DimensionScore,
    EndedReason,
    QuestionOutcome,
    QuestionReport,
    ReportOut,
    dimensions_for_kind,
)
from src.services.guard import FALLBACK as GUARD_FALLBACK
from src.services.guard import safe_reply
from src.services.interview import (
    ANSWER_CHARS,
    SNAPSHOT_CHARS,
    Session,
    SessionStore,
    UnknownSessionError,
    elapsed_minutes,
    get_session,
    is_time_budget_exceeded,
)

RUBRIC_DOC = Path(__file__).resolve().parents[2] / "data" / "corpus" / "rubric" / "rubric.md"
REPORT_GUARD_FALLBACK = "Feedback withheld to avoid revealing problem hints or solutions."

GRADER_SYSTEM = """You are MockMate's rubric grader for software engineering mock interviews.
Grade the candidate's session strictly and honestly according to the rubric below and return valid JSON matching the schema.

Rules you never break:
- Score every question on its exact four dimensions (integer 1 to 5):
  - Coding questions (`coding`): `correctness`, `communication`, `complexity_analysis`, `edge_cases`.
  - OOP design questions (`oop-design`): `correctness` (requirements & domain modeling), `communication`, `design_tradeoffs` (class responsibilities, interfaces/abstractions, extensibility, and named trade-offs), `edge_cases` (invalid states, failure handling, and concurrency).
- Strict calibration anchors:
  - 1 = missing, unattempted, or no meaningful technical substance.
  - 2 = partial verbal idea only, or incomplete/broken code, or major design gaps.
  - 3 = working brute-force/suboptimal implementation or solid basic end-to-end design with minor gaps.
  - 4 = clean optimal working implementation or well-structured extensible design with minor gaps.
  - 5 = complete, optimal, verified solution or cohesive extensible design with clear communication, exact analysis/trade-offs, and edge cases covered.
- Coding questions only: if the candidate wrote NO working code (only starter comments or empty editor), cap `correctness` at 2 (or 1 if only greetings/trivial remarks) and cap `edge_cases` at 2; do not award 3+ without actual code.
- Coding questions: grade `correctness` primarily on the candidate's FINAL implementation: normal iterative debugging (fixing an initial indexing bug or typo yourself and passing all hidden tests) should NOT drop a final passing solution down to 3. Never penalize work-in-progress or incomplete editor drafts from earlier brainstorming turns (such as a partial variable name or starter template before coding) once the candidate submits a complete working implementation.
- Coding questions: respect the problem's stated Constraints — NEVER penalize the candidate for not handling inputs that the Constraints explicitly rule out (for example, do not penalize empty or single-element lists when `2 <= len(nums)` is stated).
- Coding questions: accept plain-English complexity terms as equivalent to Big-O notation, especially in spoken answers ("linear" = O(n), "constant" = O(1), "quadratic" = O(n^2), "logarithmic" = O(log n)). Only cap `complexity_analysis` at 2 if time or space complexity is actually missing or wrong.
- OOP design questions: evaluate BOTH the conversation AND any Python/Java classes or `## Design Notes` in `code_snapshot`. Never require hidden test execution or algorithmic Big-O complexity unless directly relevant to a data-structure trade-off.
- For each dimension, write one concise line in `note` explaining the score, and quote or cite the candidate's actual answer/code in `evidence`.
- For ANY score below 5, `note` MUST explicitly state the specific gap or reason point(s) were deducted (for example: an initial typo/bug, extra pass, missing abstraction, or unverified edge case). Never write a purely positive note for a 4/5 or lower; if there is no real gap on that dimension, award 5.
- Fair grading on unasked details: NEVER deduct points solely because the candidate did not volunteer an unasked micro-detail (such as narrating why lookup-before-insert works) when their final code already handles it cleanly, all hidden tests passed, and the interviewer moved on or ended the question without probing it. You may include it as an optional practice tip in `next_steps` without lowering any score.
- No double-penalizing: never deduct points across two different dimensions (for example, both `communication` and `edge_cases`) for the exact same minor omission. Attribute any genuine gap to the single most relevant dimension.
- Never score grammar, accent, typing speed, or answer length.
- If a question has outcome "partial" (session ended early or at time budget), grade only what the candidate actually demonstrated — never extrapolate unshown skill.
- If a question has outcome "unattempted", score each dimension 1, explain that the question was not reached before the session ended, and use "(not attempted)" as evidence.
- Never reveal reference solutions, hidden tests, or unserved hints. Never include code blocks.
- Keep feedback constructive and practice-only: never present scores as a hiring decision.
- Provide 1 to 3 concrete, actionable practice items in `next_steps`."""


class ReportUnavailable(RuntimeError):
    """The grading model failed or returned invalid output. Session state was not modified."""


class ReportNotFoundError(LookupError):
    """No report has been generated for this session yet."""

    field = "session_id"

    def __init__(self, session_id: str) -> None:
        super().__init__(f"report not found for session id: {session_id}")
        self.session_id = session_id


def _load_rubric_text() -> str:
    return RUBRIC_DOC.read_text(encoding="utf-8").strip()


def _question_outcomes(session: Session) -> dict[str, QuestionOutcome]:
    turns_by_q: dict[str, list] = {}
    for turn in session.turns:
        if turn.question_id:
            turns_by_q.setdefault(turn.question_id, []).append(turn)

    outcomes: dict[str, QuestionOutcome] = {}
    for idx, question in enumerate(session.questions):
        qid = question["id"]
        if idx < session.current_index:
            outcomes[qid] = "completed"
        elif turns_by_q.get(qid):
            outcomes[qid] = "partial"
        else:
            outcomes[qid] = "unattempted"
    return outcomes


def _ended_reason(session: Session) -> EndedReason:
    if session.current_index >= len(session.questions):
        return "completed"
    if is_time_budget_exceeded(session):
        return "time_budget"
    return "ended_early"


def _forbidden_for_session(session: Session) -> list[str]:
    passages: list[str] = []
    for question in session.questions:
        if question.get("reference_solution"):
            passages.append(question["reference_solution"])
        used = session.hints_used.get(question["id"], 0)
        passages.extend((question.get("hints") or [])[used:])
    return passages


def _guard_text(text: str, forbidden: list[str], *, max_len: int) -> str:
    cleaned = safe_reply(text, forbidden=forbidden)
    if cleaned == GUARD_FALLBACK:
        cleaned = REPORT_GUARD_FALLBACK
    return cleaned[:max_len]


def _grading_messages(
    session: Session,
    outcomes: dict[str, QuestionOutcome],
    reason: EndedReason,
    elapsed: float,
) -> list[dict[str, str]]:
    rubric_text = _load_rubric_text()
    turns_by_q: dict[str, list] = {}
    for turn in session.turns:
        if turn.question_id:
            turns_by_q.setdefault(turn.question_id, []).append(turn)

    lines = [
        f"Session time budget: {session.time_budget_minutes} minutes",
        f"Elapsed time: {elapsed} minutes",
        f"Ended reason: {reason}",
        f"Total turns: {len(session.turns)}",
        "",
    ]
    for question in session.questions:
        qid = question["id"]
        lines.append(
            f"=== Question {qid}: {question['title']} "
            f"({question['kind']}, {question['difficulty']}) ==="
        )
        lines.append("Required dimensions: " + ", ".join(dimensions_for_kind(question["kind"])))
        lines.append(f"Outcome: {outcomes[qid]}")
        lines.append(f"Hints served: {session.hints_used.get(qid, 0)}")
        lines.append(f"Statement: {question['statement']}")
        for label, key in (
            ("Constraints", "constraints"),
            ("Requirements", "requirements"),
            ("Deliverables", "deliverables"),
        ):
            values = question.get(key) or []
            if values:
                lines.append(f"{label}: " + "; ".join(values))
        q_turns = turns_by_q.get(qid, [])
        if not q_turns:
            lines.append("Candidate turns: (none)")
        else:
            lines.append("Candidate turns:")
            for turn in q_turns:
                said = (turn.answer or "").strip()[:ANSWER_CHARS] or "(no text)"
                lines.append(f"- Turn {turn.index} [{turn.mode}]: {said}")
                if turn.code_snapshot and turn.code_snapshot.strip():
                    lines.append(f"  Code snapshot: {turn.code_snapshot.strip()[:SNAPSHOT_CHARS]}")
                if turn.interviewer_text:
                    lines.append(f"  Interviewer ({turn.step_type}): {turn.interviewer_text}")
        lines.append("")

    return [
        {"role": "system", "content": f"{GRADER_SYSTEM}\n\n## Rubric\n{rubric_text}"},
        {"role": "user", "content": "\n".join(lines)},
    ]


def _extract_payload(resp: Any) -> dict[str, Any]:
    if not isinstance(resp, dict):
        raise ValueError("grader response must be a dict")
    data = resp.get("data")
    if isinstance(data, dict):
        return data
    content = resp.get("content")
    if isinstance(content, str) and content.strip():
        parsed = json.loads(content)
        if isinstance(parsed, dict):
            return parsed
    raise ValueError("grader response did not contain a JSON object")


def _default_unattempted_dimensions(kind: str) -> list[DimensionScore]:
    return [
        DimensionScore(
            dimension=dim,
            score=1,
            note="Question was not reached before the session ended.",
            evidence="(not attempted)",
        )
        for dim in dimensions_for_kind(kind)
    ]


def _build_report(
    session: Session,
    raw: dict[str, Any],
    *,
    outcomes: dict[str, QuestionOutcome],
    reason: EndedReason,
    elapsed: float,
    generated_at: str,
) -> ReportOut:
    forbidden = _forbidden_for_session(session)
    raw_questions = raw.get("questions")
    if not isinstance(raw_questions, list):
        raise ValueError("grader payload missing questions list")
    by_qid = {
        item["question_id"]: item
        for item in raw_questions
        if isinstance(item, dict) and isinstance(item.get("question_id"), str)
    }

    question_reports: list[QuestionReport] = []
    all_scores: list[int] = []

    for question in session.questions:
        qid = question["id"]
        outcome = outcomes[qid]
        item = by_qid.get(qid)
        if item is None:
            if outcome == "unattempted":
                dims = _default_unattempted_dimensions(question["kind"])
                q_summary = "Not reached before the session ended."
            else:
                raise ValueError(f"grader omitted question {qid!r}")
        else:
            raw_dims = item.get("dimensions")
            if not isinstance(raw_dims, list):
                raise ValueError(f"grader missing dimensions for {qid!r}")
            expected_dims = dimensions_for_kind(question["kind"])
            dims = [
                DimensionScore(
                    dimension=d["dimension"],
                    score=int(d["score"]),
                    note=_guard_text(str(d.get("note") or ""), forbidden, max_len=300),
                    evidence=_guard_text(str(d.get("evidence") or ""), forbidden, max_len=400),
                )
                for d in raw_dims
            ]
            seen_dims = [d.dimension for d in dims]
            if len(seen_dims) != len(expected_dims) or set(seen_dims) != set(expected_dims):
                raise ValueError(
                    f"grader returned wrong dimensions for {qid!r} ({question['kind']}): "
                    f"expected {', '.join(expected_dims)}"
                )
            q_summary = _guard_text(str(item.get("summary") or ""), forbidden, max_len=600)

        q_report = QuestionReport(
            question_id=qid,
            title=question["title"],
            kind=question["kind"],
            outcome=outcome,
            hints_used=session.hints_used.get(qid, 0),
            dimensions=dims,
            summary=q_summary,
        )
        question_reports.append(q_report)
        all_scores.extend(d.score for d in q_report.dimensions)

    overall_score = round(sum(all_scores) / len(all_scores), 2) if all_scores else 1.0
    overall_summary = _guard_text(str(raw.get("summary") or ""), forbidden, max_len=1000)

    raw_next = raw.get("next_steps")
    if not isinstance(raw_next, list) or not raw_next:
        raise ValueError("grader payload missing next_steps")
    next_steps = [
        _guard_text(str(step), forbidden, max_len=240)
        for step in raw_next[:3]
        if str(step).strip()
    ]
    if not next_steps:
        raise ValueError("grader payload had empty next_steps")

    return ReportOut(
        session_id=session.id,
        rubric_version=RUBRIC_VERSION,
        practice_only=True,
        notice=PRACTICE_ONLY_NOTICE,
        ended_reason=reason,
        overall_score=overall_score,
        time_budget_minutes=session.time_budget_minutes,
        elapsed_minutes=elapsed,
        turn_count=len(session.turns),
        generated_at=generated_at,
        questions=question_reports,
        summary=overall_summary,
        next_steps=next_steps,
    )


def get_report(
    store: SessionStore,
    session_id: str,
    *,
    owner_hash: str | None = None,
) -> ReportOut:
    """Return a previously generated report, or raise UnknownSessionError / ReportNotFoundError."""
    get_session(store, session_id, owner_hash=owner_hash)
    stored = store.get_report(session_id)
    if stored is None:
        raise ReportNotFoundError(session_id)
    return ReportOut.model_validate(stored)


def generate_report(
    store: SessionStore,
    session_id: str,
    *,
    llm: Callable | None = None,
    owner_hash: str | None = None,
) -> ReportOut:
    """Grade a session and persist the schema-valid rubric report (AC3).

    Idempotent: if a report already exists for `session_id`, returns it without calling the model.
    On model failure, raises `ReportUnavailable` and leaves the session unchanged.
    """
    session = get_session(store, session_id, owner_hash=owner_hash)
    existing = store.get_report(session_id)
    if existing is not None:
        return ReportOut.model_validate(existing)

    outcomes = _question_outcomes(session)
    reason = _ended_reason(session)
    elapsed = elapsed_minutes(session)
    messages = _grading_messages(session, outcomes, reason, elapsed)

    grader = llm or complete
    try:
        resp = grader(messages, schema=REPORT_LLM_SCHEMA)
        raw = _extract_payload(resp)
        generated_at = now()
        report = _build_report(
            session,
            raw,
            outcomes=outcomes,
            reason=reason,
            elapsed=elapsed,
            generated_at=generated_at,
        )
    except (UnknownSessionError, ReportNotFoundError):
        raise
    except (ValidationError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        raise ReportUnavailable("the grader returned an unreadable report. Try again") from exc
    except Exception as exc:
        raise ReportUnavailable("the grader is unavailable right now. Try again") from exc

    session.status = "completed"
    session.ended_at = session.ended_at or generated_at
    store.save(session)
    store.save_report(
        session.id,
        report.model_dump(mode="json"),
        report.overall_score,
        report.generated_at,
    )
    return report
