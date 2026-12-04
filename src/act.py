"""Function calling: the model asks for a tool, our code decides whether it runs.

Three gates, in this order:
  1. is this tool offered to this caller?    (src/tools.tools_for)
  2. do the arguments satisfy the contract?  (src/contracts.py)
  3. does the tool refuse in a way the caller can act on?  (ToolFailure)

A refusal at gate 1 or 2 happens before any tool code runs. call_tool never raises: every
outcome becomes a dict the model can read and one line in logs/tools.jsonl. That line
carries the tool name, ok, latency and an error kind -- never the caller, never argument
values.

The loop in act() is the Week 5 pattern: send the question plus the schemas this caller may
use, run what the model asks for, feed results back, and stop after MAX_ROUNDS. A caller that
owns a narrower set of tools than the registry -- the turn endpoint, whose tools are bound to
one session -- passes that set in, together with the system prompt its role needs.
"""
from __future__ import annotations

import json
import os
import time
from collections.abc import Generator
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import ValidationError

from src import telemetry
from src.llm import complete_tools, ms_since, now, stream, usage_numbers
from src.tools import Tool, ToolFailure, tools_for

MAX_ROUNDS = 3
TOOL_LOG = Path(os.environ.get("MOCKMATE_TOOL_LOG", "logs/tools.jsonl"))

SYSTEM = """You are MockMate, a mock technical interviewer for software engineering interviews.
Ask one question at a time and wait for the candidate before moving on.
Never reveal a reference solution, the hint ladder or the scoring notes.
Call a tool when you need information you do not already have.
Answer in English, in a few short sentences."""

EMPTY_NUDGE = ("You returned no text and no tool call. Reply to the candidate in text, "
               "or call one of the tools.")


@dataclass
class Reply:
    status: str                                    # "answered" or "stopped"
    text: str
    calls: list[dict] = field(default_factory=list)
    truncated: bool = False                        # cut off at MAX_TOKENS mid-reply

    def to_dict(self) -> dict:
        return {"status": self.status, "text": self.text, "calls": self.calls}


def brief(exc: ValidationError) -> str:
    """A validation error the model can act on: which field, what was wrong. No traceback."""
    return "; ".join(
        f"{'.'.join(str(part) for part in error['loc']) or 'arguments'}: {error['msg']}"
        for error in exc.errors()
    )


def _log(name: str, ok: bool, latency_ms: int, kind: str | None) -> None:
    line = {"ts": now(), "tool": name[:64], "ok": ok, "latency_ms": latency_ms}
    if kind is not None:
        line["error_kind"] = kind
    telemetry.emit("tool", line, TOOL_LOG)


def _outcome(t0: float, name: str, *, ok: bool, result: dict | None = None,
             error: str | None = None, kind: str | None = None) -> dict:
    _log(name, ok, ms_since(t0), kind)
    return {"ok": True, "result": result} if ok else {"ok": False, "error": error}


def call_tool(call: dict, allowed: dict[str, Tool], caller: str | None = None) -> dict:
    """Run one tool call from the model. Returns {"ok", "result"|"error"}. Never raises."""
    t0 = time.perf_counter()
    name = call.get("name") if isinstance(call, dict) else None
    if not isinstance(name, str) or not name:
        return _outcome(t0, "", ok=False, kind="malformed",
                        error="malformed tool call: the name is missing")

    tool = allowed.get(name)
    if tool is None:                                                   # 1 · not offered
        return _outcome(t0, name, ok=False, kind="not_offered",
                        error=f"no tool named {name!r} is available")

    raw = call.get("arguments") or "{}"
    if not isinstance(raw, str):
        return _outcome(t0, name, ok=False, kind="invalid_arguments",
                        error="invalid arguments: arguments must be a JSON object string")
    try:
        args = tool.args.model_validate_json(raw)                      # 2 · the contract
    except ValidationError as exc:
        return _outcome(t0, name, ok=False, kind="invalid_arguments",
                        error=f"invalid arguments: {brief(exc)}")

    try:
        result = tool.run(args)                                        # 3 · the tool
    except ToolFailure as exc:
        return _outcome(t0, name, ok=False, kind="tool_failure", error=str(exc))
    except Exception:                                                  # a bug, not an answer
        return _outcome(t0, name, ok=False, kind="internal",
                        error="the tool could not be completed: tell the user and offer another route")
    return _outcome(t0, name, ok=True, result=result.model_dump(mode="json"))


def as_assistant(msg: dict) -> dict:
    """Echo the model's turn back exactly, including the reasoning Gemini 3 needs returned."""
    turn: dict = {"role": "assistant", "content": msg.get("content")}
    if msg.get("tool_calls"):
        turn["tool_calls"] = [
            {"id": c["id"], "type": "function",
             "function": {"name": c["name"], "arguments": c["arguments"]}}
            for c in msg["tool_calls"]
        ]
    if msg.get("reasoning_details"):
        turn["reasoning_details"] = msg["reasoning_details"]
    return turn


def act(question: str, caller: str | None = None, llm=complete_tools,
        tools: dict[str, Tool] | None = None, system: str = SYSTEM,
        max_rounds: int = MAX_ROUNDS) -> Reply:
    """Ask the interviewer one thing, letting it call tools, and stop after `max_rounds`.

    `tools` overrides what the registry would offer this caller; the turn endpoint passes the
    registry's read tools plus the two tools bound to the session it is running.

    A model turn that carries neither text nor a tool call is a known failure of thinking models:
    it spent its output on reasoning and returned nothing. It gets one nudge, then the loop stops
    rather than spend the rest of the budget on empty replies.
    """
    allowed = tools if tools is not None else tools_for(caller)
    schemas = [tool.schema() for tool in allowed.values()]
    messages: list[dict] = [
        {"role": "system", "content": system},
        {"role": "user", "content": question},
    ]
    calls: list[dict] = []
    nudged = False

    for _ in range(max_rounds):
        msg = llm(messages, schemas)
        if not msg.get("tool_calls"):
            if (msg.get("content") or "").strip():
                return Reply("answered", msg["content"], calls,
                             truncated=msg.get("finish_reason") == "length")
            if nudged:
                return Reply("stopped", "The interviewer returned no answer. Try rephrasing.", calls)
            nudged = True
            messages.append({"role": "user", "content": EMPTY_NUDGE})
            continue

        messages.append(as_assistant(msg))
        for call in msg["tool_calls"]:
            outcome = call_tool(call, allowed, caller)
            calls.append(outcome)
            payload = {"result": outcome["result"]} if outcome["ok"] else {"error": outcome["error"]}
            messages.append({"role": "tool", "tool_call_id": call["id"],
                             "content": json.dumps(payload)})

    return Reply(
        "stopped",
        f"I could not finish that in {max_rounds} tool steps. Nothing else was changed.",
        calls,
    )


def act_events(question: str, caller: str | None = None, llm=stream,
               tools: dict[str, Tool] | None = None,
               system: str = SYSTEM) -> Generator[tuple[str, dict], None, Reply]:
    """act(), streamed: the same bounded loop, the same three gates, the same nudge.

    Each round is one streamed model call. Yields events as they happen:
      ("text",  {"text": piece})            model text, NOT yet checked by the guard
      ("tool",  {"tool": name, "ok": bool}) after each call_tool(); never arguments or results
      ("round", {"ttft_ms", "tokens_in", "tokens_out", "cost_usd"}) after each model call
    and returns the same Reply act() would (read it with `reply = yield from act_events(...)`).

    The caller owns what reaches a person. The turn feeds "text" through
    src/services/guard.SentenceGate, so no unchecked word leaves the server
    (docs/decisions/0008-stream-sentences-after-the-guard.md).
    """
    allowed = tools if tools is not None else tools_for(caller)
    schemas = [tool.schema() for tool in allowed.values()]
    messages: list[dict] = [
        {"role": "system", "content": system},
        {"role": "user", "content": question},
    ]
    calls: list[dict] = []
    nudged = False

    for _ in range(MAX_ROUNDS):
        s = llm(messages, schemas)
        for piece in s:
            yield "text", {"text": piece}
        # Priced by the model that answered, so Azure reports its estimated cost (same as the log line).
        tokens_in, tokens_out, cost = usage_numbers(getattr(s, "usage", None),
                                                    getattr(s, "response_model", None))
        yield "round", {"ttft_ms": getattr(s, "ttft_ms", None), "tokens_in": tokens_in,
                        "tokens_out": tokens_out, "cost_usd": cost}
        msg = {"content": s.text or None, "tool_calls": s.tool_calls,
               "reasoning_details": getattr(s, "reasoning_details", None)}
        if not msg["tool_calls"]:
            if (msg["content"] or "").strip():
                return Reply("answered", msg["content"], calls,
                             truncated=getattr(s, "finish_reason", None) == "length")
            if nudged:
                return Reply("stopped", "The interviewer returned no answer. Try rephrasing.", calls)
            nudged = True
            messages.append({"role": "user", "content": EMPTY_NUDGE})
            continue

        messages.append(as_assistant(msg))
        for call in msg["tool_calls"]:
            outcome = call_tool(call, allowed, caller)
            calls.append(outcome)
            yield "tool", {"tool": str(call.get("name") or "")[:64], "ok": outcome["ok"]}
            payload = {"result": outcome["result"]} if outcome["ok"] else {"error": outcome["error"]}
            messages.append({"role": "tool", "tool_call_id": call["id"],
                             "content": json.dumps(payload)})

    return Reply(
        "stopped",
        f"I could not finish that in {MAX_ROUNDS} tool steps. Nothing else was changed.",
        calls,
    )
