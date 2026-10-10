from pydantic import BaseModel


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
