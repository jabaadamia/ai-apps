"""A contract and a tool that exist only in the test suite.

src/tools.TOOLS is empty between the Lab 5 frame and the first HW2 tool. These two keep the
gate, log-line and loop tests running against a real contract instead of being deleted and
restored around a tool that no longer exists.

Nothing here is registered, served over MCP, or reachable by the model: every test passes PROBE
in the allowed set by hand.
"""
from __future__ import annotations

from typing import Callable

from pydantic import BaseModel, Field

from src.contracts import Contract
from src.tools import Tool


class ProbeArgs(Contract):
    """Echo a label back. The test stand-in for a tool's arguments."""

    label: str = Field(
        default="probe",
        pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$",
        max_length=32,
        description="A short lowercase label, like two-sum.",
    )


class ProbeOut(BaseModel):
    label: str


def echo(args: ProbeArgs) -> ProbeOut:
    return ProbeOut(label=args.label)


def probe(body: Callable[..., BaseModel] | None = None) -> Tool:
    """The probe tool, with the default body or one the test supplies."""
    return Tool("probe", ProbeArgs, body or echo)
