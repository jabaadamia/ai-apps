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


class SessionQuestionSummaryOut(BaseModel):
    """Safe question preview inside a session list entry (never hints, solutions, or hidden tests)."""

    id: str
    title: str
    kind: str
    difficulty: str


class SessionSummaryOut(BaseModel):
    """One persistent session entry returned by GET /api/v1/sessions."""

    session_id: str
    status: str
    created_at: str
    updated_at: str
    ended_at: str | None = None
    time_budget_minutes: int
    current_index: int
    question_count: int
    questions: list[SessionQuestionSummaryOut]
    turn_count: int
    has_report: bool
    overall_score: float | None = None


class SessionListOut(BaseModel):
    """Owner-scoped session & report list returned by GET /api/v1/sessions."""

    sessions: list[SessionSummaryOut]
    total: int


TurnMode = Literal["typed", "voice"]
VoiceName = Literal["alloy", "echo", "shimmer", "ash", "ballad", "coral", "sage", "verse"]


class AudioOut(BaseModel):
    """Spoken interviewer reply returned ONLY for voice turns (AC8)."""

    data_b64: str
    format: str = "wav"


class TranscribeIn(BaseModel):
    """Push-to-talk audio payload encoded as base64; decoded strictly in memory."""

    audio_b64: str = Field(min_length=1)
    filename: str = Field(default="answer.webm", min_length=1, max_length=128)


class TranscribeOut(BaseModel):
    """Confidence-routed transcript result (AC6). Never mutates or scores the session."""

    session_id: str
    route: Literal["accepted", "confirm", "review", "rejected"]
    transcript: str | None = None
    confidence: float | None = None
    language: str | None = None
    duration_s: float | None = None
    hard_flags: list[str] = []
    soft_flags: list[str] = []
    reason: str | None = None


class TurnCreate(BaseModel):
    """One candidate turn. Silence is a turn: an empty answer never advances the question."""

    answer: str = Field(default="", max_length=8000)
    code_snapshot: str | None = Field(default=None, max_length=20000)
    mode: TurnMode = "typed"
    voice: VoiceName = "sage"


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
    mode: TurnMode = "typed"
    step: NextStep
    audio: AudioOut | None = None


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
