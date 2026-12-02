"""Deterministic session planner: pack matching bank questions into a time budget (AC1).

Pure logic, no I/O and no model calls: given the question bank and optional filters
(`round`, `difficulty`, `topics`, `time_budget_minutes`), pick an ordered subset whose
estimated duration fits within the session budget. If explicit filters match zero
questions, fail loudly rather than silently falling back to the unfiltered bank.
"""
from __future__ import annotations

from itertools import zip_longest
from typing import Literal

RoundKind = Literal["coding", "oop-design", "mixed"]

DEFAULT_TIME_BUDGET_MINUTES = 30
MIN_TIME_BUDGET_MINUTES = 10
MAX_TIME_BUDGET_MINUTES = 90

# Estimated minutes to work through one question in a mock interview (spec: easy coding
# fits 2-3 per 30 min; a hard coding or OOP design question may be the whole session).
_ESTIMATED_MINUTES: dict[tuple[str, str], int] = {
    ("coding", "easy"): 10,
    ("coding", "medium"): 15,
    ("coding", "hard"): 25,
    ("oop-design", "easy"): 15,
    ("oop-design", "medium"): 25,
    ("oop-design", "hard"): 30,
}


class SessionInputError(ValueError):
    """Base error for invalid session-creation inputs; carries the API error `field`."""

    field: str = "session"


class NoMatchingQuestionsError(SessionInputError):
    field = "filters"


class InvalidTimeBudgetError(SessionInputError):
    field = "time_budget_minutes"


def validate_time_budget(minutes: int) -> int:
    """Ensure `time_budget_minutes` stays within allowed session bounds."""
    if not (MIN_TIME_BUDGET_MINUTES <= minutes <= MAX_TIME_BUDGET_MINUTES):
        raise InvalidTimeBudgetError(
            f"time_budget_minutes must be between {MIN_TIME_BUDGET_MINUTES} and "
            f"{MAX_TIME_BUDGET_MINUTES}, got {minutes}"
        )
    return minutes


def estimate_minutes(question: dict) -> int:
    """Estimated minutes for a single question; fails loudly on unknown kind/difficulty."""
    key = (question.get("kind", ""), question.get("difficulty", ""))
    minutes = _ESTIMATED_MINUTES.get(key)
    if minutes is None:
        raise ValueError(
            f"no time estimate for question {question.get('id', '?')!r} "
            f"(kind={key[0]!r}, difficulty={key[1]!r})"
        )
    return minutes


def total_estimated_minutes(questions: list[dict]) -> int:
    """Total estimated minutes for an ordered list of questions."""
    return sum(estimate_minutes(q) for q in questions)


def _interleave_by_kind(candidates: list[dict]) -> list[dict]:
    """Alternate coding and oop-design questions in bank order for mixed rounds."""
    coding = [q for q in candidates if q["kind"] == "coding"]
    design = [q for q in candidates if q["kind"] == "oop-design"]
    ordered: list[dict] = []
    for pair in zip_longest(coding, design):
        for item in pair:
            if item is not None:
                ordered.append(item)
    return ordered


def _describe_filters(
    round_kind: str | None,
    difficulty: str | None,
    topics: list[str] | None,
) -> str:
    parts: list[str] = []
    if round_kind is not None:
        parts.append(f"round={round_kind}")
    if difficulty is not None:
        parts.append(f"difficulty={difficulty}")
    if topics:
        parts.append(f"topics={','.join(topics)}")
    return ", ".join(parts) if parts else "none"


def plan_questions(
    bank: list[dict],
    *,
    time_budget_minutes: int = DEFAULT_TIME_BUDGET_MINUTES,
    round_kind: RoundKind | None = None,
    difficulty: str | None = None,
    topics: list[str] | None = None,
) -> list[dict]:
    """Filter the bank and greedily pack questions within `time_budget_minutes`.

    - Explicit filters that match zero questions raise `NoMatchingQuestionsError` (no silent
      fallback to the unfiltered bank).
    - When `round_kind == "mixed"`, coding and oop-design questions are interleaved so a mixed
      session combines both kinds whenever the budget allows.
    - If every matching question exceeds `time_budget_minutes`, the shortest matching question
      is returned as a single-question session (a hard or design question may be the whole
      session).
    """
    validate_time_budget(time_budget_minutes)

    wanted_topics: set[str] | None = None
    if topics is not None and len(topics) > 0:
        wanted_topics = {t.strip().lower() for t in topics if t.strip()}
        if not wanted_topics:
            raise NoMatchingQuestionsError("topics filter cannot contain only blank strings")

    candidates = [
        q
        for q in bank
        if (round_kind in (None, "mixed") or q["kind"] == round_kind)
        and (difficulty is None or q["difficulty"] == difficulty)
        and (
            wanted_topics is None
            or bool(wanted_topics & {t.lower() for t in q.get("topics", [])})
        )
    ]

    if not candidates:
        raise NoMatchingQuestionsError(
            f"no questions match filters ({_describe_filters(round_kind, difficulty, topics)})"
        )

    ordered = _interleave_by_kind(candidates) if round_kind == "mixed" else list(candidates)

    picked: list[dict] = []
    used = 0
    for question in ordered:
        mins = estimate_minutes(question)
        if used + mins <= time_budget_minutes:
            picked.append(question)
            used += mins

    if not picked:
        # Shortest matching question becomes the whole session (stable min preserves bank order).
        return [min(ordered, key=estimate_minutes)]
    return picked
