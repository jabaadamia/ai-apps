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

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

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

# The candidate's code, as text. 20,000 characters is about 500 lines. The pattern refuses a NUL
# byte before any process is started; the bounds are what stop a huge string from reaching the
# runner. A bounded repetition such as ^[\s\S]{1,20000}$ is not usable here: pydantic compiles it
# past its regex size limit. A negated class is cheap and says the same thing.
Code = Annotated[str, StringConstraints(min_length=1, max_length=20_000, pattern=r"^[^\x00]+$")]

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


# The two session tools take no arguments: the session they act on is the one the request
# opened, so the model never names a session, a question or a rung. Nothing here can select
# another candidate's session, and the server picks which hint rung comes next.


class GiveHint(Contract):
    """Serve the next hint for the question in progress, from the curated ladder. The server picks the rung; you never write a hint yourself."""


class AdvanceQuestion(Contract):
    """Move the session to the next question once the candidate has answered the current one. Refused when the answer is empty or the questions are done."""


class RunTests(Contract):
    """Run the hidden tests for one coding question against the candidate's Python code and return how many passed. Runs the code, changes nothing. Python only."""

    question_id: QuestionId = Field(description="Which question to test, like two-sum.")
    code: Code = Field(description="The candidate's Python solution, as text.")
