from pydantic import BaseModel

from src.schemas.sessions import QuestionOut


class FindQuestionsOut(BaseModel):
    """What find_questions returns. Each question is QuestionOut, the projection a session shows the
    candidate, so hints, hidden tests, the entry name and the reference solution never get in."""

    total: int  # every match, before `limit` cut the list
    questions: list[QuestionOut]


class BankQuestionOut(QuestionOut):
    """Candidate-safe bank item for browsing and picking questions (GET /api/v1/questions).

    Inherits QuestionOut and omits private bank fields: reference_solution, hints, hidden tests,
    entry, and scoring notes never leave the server.
    """

    estimated_minutes: int


class QuestionListOut(BaseModel):
    """Response shape for GET /api/v1/questions."""

    total: int
    topics: list[str]
    questions: list[BankQuestionOut]
