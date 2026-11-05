"""The tool contracts: what each capability accepts, as types the code can check.

This file is the single source of truth for tool inputs. Two doors read it:
  * src/tools.py      builds the function-calling schema the model sees
  * src/mcp_server.py builds the MCP tool from the same type aliases

Rules that hold for every contract in this file:
  * extra="forbid": an argument we did not ask for is an error, never ignored
  * every string that reaches a lookup or a file has a pattern or a fixed set
  * every number has bounds
  * nothing here names WHO is calling. Identity comes from the server, never the model.

There is no logic here and no I/O: a contract says what is acceptable and nothing else.
Tests: tests/test_contracts.py.
"""
from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

# Names that would let the model choose who it is acting as. No contract may declare one.
# `session_id` is not here: it names a resource the caller owns, not the caller.
IDENTITY_FIELDS = frozenset({
    "caller", "user", "user_id", "username", "student", "student_id",
    "account", "account_id", "owner", "role", "admin", "is_admin",
    "token", "api_key", "api_token",
})

# A question id as it appears in data/questions.json: lowercase words joined by single hyphens.
QuestionId = Annotated[
    str,
    Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", description="Question id, like two-sum"),
]

MAX_QUESTIONS = 10


class Contract(BaseModel):
    """Base class for every tool's arguments. Unknown fields are refused, not ignored."""

    model_config = ConfigDict(extra="forbid")


class StartSession(Contract):
    """Start a practice interview session and return its id with the questions in order. Changes state: the session exists afterwards."""

    question_ids: list[QuestionId] | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_QUESTIONS,
        description="Question ids to practise, in order. Omit to get the whole bank.",
    )
