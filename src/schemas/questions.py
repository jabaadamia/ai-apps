from pydantic import BaseModel

from src.schemas.sessions import QuestionOut


class FindQuestionsOut(BaseModel):
    """What find_questions returns. Each question is QuestionOut, the projection a session shows the
    candidate, so hints, hidden tests, the entry name and the reference solution never get in."""

    total: int  # every match, before `limit` cut the list
    questions: list[QuestionOut]
