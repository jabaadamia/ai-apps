from typing import Literal

from pydantic import BaseModel, Field

from src.contracts import Difficulty
from src.services.planner import MAX_TIME_BUDGET_MINUTES, MIN_TIME_BUDGET_MINUTES, RoundKind


class SessionCreate(BaseModel):
    question_ids: list[str] | None = Field(default=None, min_length=1)
    round: RoundKind | None = None
    difficulty: Difficulty | None = None
    topics: list[str] | None = None
    time_budget_minutes: int | None = Field(
        default=None,
        ge=MIN_TIME_BUDGET_MINUTES,
        le=MAX_TIME_BUDGET_MINUTES,
    )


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
    """One candidate turn. Silence is a turn: an empty answer never advances the question."""

    answer: str = Field(default="", max_length=8000)
    code_snapshot: str | None = Field(default=None, max_length=20000)


class NextStep(BaseModel):
    """What the interviewer does next. Exactly one of the four kinds per turn."""

    type: Literal["reply", "question", "hint", "complete"]
    question: QuestionOut | None = None
    hint: str | None = None
    message: str | None = None


class TurnOut(BaseModel):
    session_id: str
    status: str
    current_index: int
    turn_index: int
    step: NextStep


class HintOut(BaseModel):
    """A hint rung the server served. The model never writes this text."""

    question_id: str
    hint: str
    remaining: int


class AdvanceOut(BaseModel):
    """The question the turn moved past. The next question is in the turn response."""

    question_id: str
    next_index: int


class ServedHintOut(BaseModel):
    """One hint rung that was already served to the candidate. Unserved rungs never appear here."""

    question_id: str
    rung: int
    hint: str


class SessionDetailOut(BaseModel):
    """Read view of an interview session (GET /api/v1/sessions/{id})."""

    session_id: str
    status: str
    current_index: int
    questions: list[QuestionOut]
    created_at: str
    ended_at: str | None = None
    time_budget_minutes: int
    estimated_minutes: int
    turn_count: int
    hints_used: dict[str, int]
    served_hints: list[ServedHintOut]


class TranscriptTurnOut(BaseModel):
    """One recorded turn in the session transcript: candidate input plus safe interviewer output."""

    turn_index: int
    question_id: str | None = None
    mode: Literal["typed", "voice"]
    answer: str
    code_snapshot: str | None = None
    step_type: Literal["reply", "question", "hint", "complete"]
    interviewer_text: str
    created_at: str


class TranscriptOut(BaseModel):
    """Full ordered interview transcript (GET /api/v1/sessions/{id}/transcript)."""

    session_id: str
    status: str
    created_at: str
    ended_at: str | None = None
    time_budget_minutes: int
    turns: list[TranscriptTurnOut]
