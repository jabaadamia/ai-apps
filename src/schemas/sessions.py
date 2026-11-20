from typing import Literal

from pydantic import BaseModel, Field


class SessionCreate(BaseModel):
    question_ids: list[str] | None = None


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
