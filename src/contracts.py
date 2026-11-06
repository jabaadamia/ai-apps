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

from typing import Annotated, Literal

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

# One value per document in data/corpus/. The names are ours, not the model's: a topic selects
# an entry in src.tools.POLICY_DOCS and is never joined to a path.
PolicyTopic = Literal[
    "rubric",
    "hint-policy",
    "practice-only",
    "session-flow",
    "coding-bank",
    "oop-design-bank",
]


class Contract(BaseModel):
    """Base class for every tool's arguments. Unknown fields are refused, not ignored."""

    model_config = ConfigDict(extra="forbid")


class GetPolicy(Contract):
    """Read one of MockMate's own policy documents and return its text with the file it came from, so a policy answer can cite a real document. Reads only."""

    topic: PolicyTopic = Field(description="Which policy document to read.")
