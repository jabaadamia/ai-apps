"""Rubric report schemas and strict LLM JSON schema (AC3).

Matches `data/corpus/rubric/rubric.md`:
- Coding rounds: correctness, communication, complexity_analysis, edge_cases.
- OOP design rounds: correctness, communication, design_tradeoffs, edge_cases.
- Score 1 to 5 per dimension with a one-line note and quoted candidate evidence.
- Explicit practice-only notice; never a hiring decision.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

RUBRIC_VERSION = "v1"
PRACTICE_ONLY_NOTICE = "Practice feedback only. Never a hiring decision."

RUBRIC_DIMENSIONS: tuple[str, ...] = (
    "correctness",
    "communication",
    "complexity_analysis",
    "edge_cases",
)

OOP_RUBRIC_DIMENSIONS: tuple[str, ...] = (
    "correctness",
    "communication",
    "design_tradeoffs",
    "edge_cases",
)

ALL_RUBRIC_DIMENSIONS: tuple[str, ...] = (
    "correctness",
    "communication",
    "complexity_analysis",
    "design_tradeoffs",
    "edge_cases",
)

DimensionName = Literal[
    "correctness",
    "communication",
    "complexity_analysis",
    "design_tradeoffs",
    "edge_cases",
]
QuestionOutcome = Literal["completed", "partial", "unattempted"]
EndedReason = Literal["completed", "time_budget", "ended_early"]


def dimensions_for_kind(kind: str) -> tuple[str, ...]:
    """Canonical four rubric dimensions for a question kind."""
    return OOP_RUBRIC_DIMENSIONS if kind == "oop-design" else RUBRIC_DIMENSIONS


class DimensionScore(BaseModel):
    """One rubric dimension score (1–5) with a one-line note and quoted evidence."""

    dimension: DimensionName
    score: int = Field(ge=1, le=5)
    note: str = Field(min_length=1, max_length=300)
    evidence: str = Field(min_length=1, max_length=400)


class QuestionReport(BaseModel):
    """Per-question rubric breakdown."""

    question_id: str
    title: str
    kind: str
    outcome: QuestionOutcome
    hints_used: int = Field(ge=0)
    dimensions: list[DimensionScore]
    summary: str = Field(min_length=1, max_length=600)

    @model_validator(mode="after")
    def _validate_dimensions(self) -> QuestionReport:
        seen = [d.dimension for d in self.dimensions]
        allowed_sets: tuple[tuple[str, ...], ...] = (
            # Accept legacy saved OOP reports (complexity_analysis) on read alongside design_tradeoffs.
            (OOP_RUBRIC_DIMENSIONS, RUBRIC_DIMENSIONS)
            if self.kind == "oop-design"
            else (RUBRIC_DIMENSIONS,)
        )
        matched = next(
            (expected for expected in allowed_sets if len(seen) == len(expected) and set(seen) == set(expected)),
            None,
        )
        if matched is None:
            expected = dimensions_for_kind(self.kind)
            raise ValueError(
                f"dimensions for {self.kind!r} must contain each of {', '.join(expected)} exactly once"
            )
        order = {name: i for i, name in enumerate(matched)}
        self.dimensions = sorted(self.dimensions, key=lambda d: order[d.dimension])
        return self


class ReportOut(BaseModel):
    """Final rubric report returned by POST/GET /api/v1/sessions/{id}/report (AC3)."""

    session_id: str
    rubric_version: Literal["v1"] = RUBRIC_VERSION
    practice_only: Literal[True] = True
    notice: str = PRACTICE_ONLY_NOTICE
    ended_reason: EndedReason
    overall_score: float = Field(ge=1.0, le=5.0)
    time_budget_minutes: int = Field(ge=1)
    elapsed_minutes: float = Field(ge=0.0)
    turn_count: int = Field(ge=0)
    generated_at: str
    questions: list[QuestionReport] = Field(min_length=1)
    summary: str = Field(min_length=1, max_length=1000)
    next_steps: list[str] = Field(min_length=1, max_length=3)


# Strict JSON Schema passed to `src/llm.py::complete(..., schema=...)`.
# OpenAI/Azure/OpenRouter strict mode requires `additionalProperties: false` and every key in `required`.
REPORT_LLM_SCHEMA: dict = {
    "type": "object",
    "additionalProperties": False,
    "required": ["questions", "summary", "next_steps"],
    "properties": {
        "questions": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["question_id", "dimensions", "summary"],
                "properties": {
                    "question_id": {"type": "string"},
                    "dimensions": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["dimension", "score", "note", "evidence"],
                            "properties": {
                                "dimension": {
                                    "type": "string",
                                    "enum": list(ALL_RUBRIC_DIMENSIONS),
                                },
                                "score": {"type": "integer", "minimum": 1, "maximum": 5},
                                "note": {"type": "string"},
                                "evidence": {"type": "string"},
                            },
                        },
                    },
                    "summary": {"type": "string"},
                },
            },
        },
        "summary": {"type": "string"},
        "next_steps": {
            "type": "array",
            "items": {"type": "string"},
        },
    },
}
