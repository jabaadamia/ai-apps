"""MockMate as an MCP server: the same tools, reachable by any MCP host.

Run over stdio (what a local host launches):
    python -m src.mcp_server
Or over Streamable HTTP:
    python -m src.mcp_server --http

Every tool body is the function from src/tools.py, and every argument type comes from
src/contracts.py, so this door and the function-calling door cannot describe a tool
differently. tests/test_mcp.py checks that they do not.

One known difference: the SDK builds its argument model from this signature and drops
fields the signature does not declare, while the function-calling door refuses them. An
extra field can therefore never select a caller here -- it is discarded before the call --
but it is not reported. The contract is re-applied inside each body so both doors run the
same model either way.
"""
from __future__ import annotations

import sys
from typing import Annotated

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from src import tools
from src.contracts import MAX_QUESTIONS, QuestionId, StartSession
from src.schemas.sessions import SessionOut
from src.tools import ToolFailure

mcp = MCPServer(
    "mockmate",
    instructions="MockMate runs a mock technical interview: it starts a session and asks "
                 "one question at a time.",
)

READS = ToolAnnotations(read_only_hint=True, open_world_hint=False)
ADDS = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False)


def _run(body, args):
    """Call a tool body and translate the one expected refusal into what MCP hosts show."""
    try:
        return body(args)
    except ToolFailure as exc:
        raise ToolError(str(exc)) from None


@mcp.tool(name="start_session", annotations=ADDS)
def start_session(
    question_ids: Annotated[
        list[QuestionId], Field(min_length=1, max_length=MAX_QUESTIONS)
    ] | None = None,
) -> SessionOut:
    """Start a practice interview session and return its id with the questions in order. Changes state: the session exists afterwards."""
    return _run(tools.start_session, StartSession(question_ids=question_ids))


if __name__ == "__main__":
    mcp.run("streamable-http" if "--http" in sys.argv[1:] else "stdio")
