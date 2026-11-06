from pydantic import BaseModel


class PolicyOut(BaseModel):
    topic: str
    source: str  # repo-relative path a citation can use, e.g. data/corpus/rubric/rubric.md
    text: str
