"""What run_tests returns: counts and reasons, never data.

No field here can carry a test input, an expected output, the reference solution, a traceback or
the candidate's code. `failures` names a test by its number and says why it did not pass.
"""
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class RunCodeIn(BaseModel):
    """Candidate code submission for POST /api/v1/sessions/{id}/run."""

    code: str = Field(min_length=1, max_length=20000, pattern=r"^[^\x00]+$")
    question_id: str | None = Field(default=None, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")


class RunOut(BaseModel):
    question_id: str
    status: Literal["passed", "failed", "timeout", "error"]
    passed: int = Field(ge=0)
    failed: int = Field(ge=0)      # everything that did not pass, including tests never tried
    total: int = Field(ge=0)
    failures: list[str] = Field(max_length=3)  # e.g. "test 2 of 6: wrong answer"
    message: str                   # one sentence the model can act on

    @model_validator(mode="after")
    def _counts_add_up(self) -> "RunOut":
        if self.passed + self.failed != self.total:
            raise ValueError("passed + failed must equal total")
        if any(len(reason) > 200 for reason in self.failures):
            raise ValueError("a failure reason is longer than 200 characters")
        return self


class ExampleRunOut(BaseModel):
    """Result of running candidate code against the public example input only (safe stdout + return)."""

    question_id: str
    status: Literal["passed", "failed", "timeout", "error"]
    passed: bool
    input_preview: str = ""
    returned: str | None = None
    expected: str = ""
    stdout: str = ""
    message: str
