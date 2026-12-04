"""Request and response schemas for grounded policy help (POST /api/v1/help, AC7)."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class HelpRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=1000)


class HelpResponse(BaseModel):
    status: Literal["answered", "refused"]
    answer: str
    citations: list[str]
    grounded: bool
