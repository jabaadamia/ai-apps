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


# ---------------------------------------------------------------- a streamed model, offline

class FakeStream:
    """Stands in for src.llm.Stream: iterate it for text pieces, then read what it collected.

    `fail_after` raises after that many pieces, the way a provider can drop mid-stream.
    """

    def __init__(self, pieces=(), tool_calls=None, reasoning=None, usage=None,
                 ttft_ms=7, fail_after=None):
        self.pieces = list(pieces)
        self.text = ""
        self.tool_calls = list(tool_calls or [])
        self.reasoning_details = reasoning
        self.usage = usage
        self.ttft_ms = ttft_ms if self.pieces else None
        self.fail_after = fail_after

    def __iter__(self):
        for i, piece in enumerate(self.pieces):
            if self.fail_after is not None and i >= self.fail_after:
                raise RuntimeError("provider dropped the stream")
            self.text += piece
            yield piece


def words(text: str) -> list[str]:
    """Split a reply into small pieces, the way tokens arrive."""
    return [text[i:i + 4] for i in range(0, len(text), 4)]


def stream_llm(*rounds):
    """A scripted streamed model: each call returns the next FakeStream (or raises it)."""
    queue = list(rounds)

    def _llm(messages, schemas):
        _llm.seen.append({"messages": [dict(m) for m in messages], "schemas": schemas})
        nxt = queue.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return nxt

    _llm.seen = []
    return _llm
