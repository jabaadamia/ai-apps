"""Read-only question bank endpoints (GET /api/v1/questions).

Returns candidate-safe projections (`BankQuestionOut`) only: reference solutions, hint ladders,
hidden tests, and entry names never leave the server and are never matched by search queries.
"""
from __future__ import annotations

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from src.contracts import Difficulty, QuestionKind, QuestionTopic
from src.ingest.bank import load_bank
from src.schemas.errors import error_body
from src.schemas.questions import BankQuestionOut, QuestionListOut
from src.services.planner import estimate_minutes

router = APIRouter(prefix="/questions", tags=["questions"])


def _to_bank_out(question: dict) -> BankQuestionOut:
    return BankQuestionOut(
        **question,
        estimated_minutes=estimate_minutes(question),
    )


def _matches_query(question: dict, needle: str) -> bool:
    """Match search text strictly against public candidate-visible fields (never hints/solutions/tests)."""
    haystack = " ".join(
        [
            question.get("id", ""),
            question.get("title", ""),
            question.get("statement", ""),
            " ".join(question.get("topics") or []),
        ]
    ).lower()
    return needle in haystack


@router.get("", response_model=QuestionListOut)
def list_questions(
    round: QuestionKind | None = Query(default=None, description="Filter by coding or oop-design."),
    difficulty: Difficulty | None = Query(default=None, description="Filter by easy, medium, or hard."),
    topic: QuestionTopic | None = Query(default=None, description="Filter by bank topic slug."),
    q: str | None = Query(default=None, max_length=100, description="Search title, statement, id, or topics."),
):
    bank = load_bank()
    all_topics = sorted({t for item in bank for t in (item.get("topics") or [])})
    needle = (q or "").strip().lower()

    matched = [
        _to_bank_out(item)
        for item in bank
        if (round is None or item["kind"] == round)
        and (difficulty is None or item["difficulty"] == difficulty)
        and (topic is None or topic in (item.get("topics") or []))
        and (not needle or _matches_query(item, needle))
    ]
    return QuestionListOut(total=len(matched), topics=all_topics, questions=matched)


@router.get("/{question_id}", response_model=BankQuestionOut)
def read_question(question_id: str):
    bank = load_bank()
    found = next((item for item in bank if item["id"] == question_id), None)
    if found is None:
        return JSONResponse(
            status_code=404,
            content=error_body(f"unknown question id: {question_id}", field="question_id"),
        )
    return _to_bank_out(found)
