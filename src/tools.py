"""The tool registry: what the model may ask for, and the code that runs when it agrees.

One entry per capability, pairing a name, a contract from src/contracts.py and a function.
The same entry feeds both doors: src/act.py builds the function-calling schema from it and
src/mcp_server.py calls the same function, so the two cannot describe a tool differently.

The registry holds capabilities the model chooses to invoke. Session lifecycle is not one of
them: starting a session is app code (`POST /api/v1/sessions`), because the model runs inside
a session and does not create one.

A refusal the caller can act on is raised as ToolFailure with a message that names the next
step. Anything else is a bug and belongs in the logs, not in the model's context.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from pydantic import BaseModel

from src.contracts import Contract

# Who a request comes from. The harness has no accounts yet, so anything that carries a
# caller id is treated as a signed-in user.
VISITOR, USER = "visitor", "user"
EVERYONE = frozenset({VISITOR, USER})
SIGNED_IN = frozenset({USER})

# The effect values used by docs/tool-contracts.md.
READS, ADDS, CHANGES, DELETES = "reads", "adds", "changes", "deletes"


class ToolFailure(Exception):
    """An expected refusal. The message tells the caller what to do next."""


@dataclass(frozen=True)
class Tool:
    name: str
    args: type[Contract]
    run: Callable[..., BaseModel]
    effect: str = READS
    offered_to: frozenset[str] = EVERYONE

    def schema(self) -> dict:
        """What the model sees: name, description and JSON Schema, all built from the contract."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": (self.args.__doc__ or "").strip(),
                "parameters": self.args.model_json_schema(),
            },
        }


TOOLS: dict[str, Tool] = {}


def caller_kind(caller: str | None) -> str:
    return VISITOR if caller is None else USER


def tools_for(caller: str | None) -> dict[str, Tool]:
    """The tools this caller may use. A visitor is never offered a delete."""
    kind = caller_kind(caller)
    return {
        name: tool
        for name, tool in TOOLS.items()
        if kind in tool.offered_to and not (tool.effect == DELETES and kind == VISITOR)
    }
