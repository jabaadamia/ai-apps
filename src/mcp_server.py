"""MockMate as an MCP server: the same tools, reachable by any MCP host.

Run over stdio (what a local host launches):
    python -m src.mcp_server
Or over Streamable HTTP:
    python -m src.mcp_server --http

Every tool body is the function from src/tools.py, and every argument type comes from
src/contracts.py, so this door and the function-calling door cannot describe a tool
differently. tests/test_mcp.py checks that they do not.

Registration is one decorated function per tool. The list of tools is src/tools.TOOLS; a tool
that is in the registry but not registered here is missing from this door, and the same tests
catch that. Session lifecycle is not here either: sessions are created by POST /api/v1/sessions.

One known difference: the SDK builds its argument model from this signature and drops fields
the signature does not declare, while the function-calling door refuses them. An extra field can
therefore never select a caller here -- it is discarded before the call -- but it is not
reported. The contract is re-applied inside each body so both doors run the same model either
way.
"""
from __future__ import annotations

import sys

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from src import tools
from src.contracts import (
    Code,
    Difficulty,
    FindQuestions,
    GetPolicy,
    PolicyTopic,
    QuestionId,
    QuestionKind,
    QuestionLimit,
    QuestionTopic,
    RunTests,
)
from src.schemas.policy import PolicyOut
from src.schemas.questions import FindQuestionsOut
from src.schemas.run import RunOut
from src.tools import ToolFailure

mcp = MCPServer(
    "mockmate",
    instructions="MockMate runs a mock technical interview: it asks one question at a time and "
                 "reviews the candidate's answers.",
)

# MCP annotations, one constant per kind of side effect. Annotations answer "what happens on the
# host" and are not the same question as src/tools.Tool.effect, which answers "what happens to
# product state": a tool can leave the product untouched and still run work that MCP hosts should
# not treat as a read. Both kinds are non-destructive; nothing here deletes anything.
READS = ToolAnnotations(read_only_hint=True, open_world_hint=False)
ACTS = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False)


def _run(body, args):
    """Call a tool body and translate the one expected refusal into what MCP hosts show."""
    try:
        return body(args)
    except ToolFailure as exc:
        raise ToolError(str(exc)) from None


@mcp.tool(name="get_policy", annotations=READS)
def get_policy(topic: PolicyTopic) -> PolicyOut:
    """Read one of MockMate's own policy documents and return its text with the file it came from, so a policy answer can cite a real document. Reads only."""
    return _run(tools.get_policy, GetPolicy(topic=topic))


@mcp.tool(name="find_questions", annotations=READS)
def find_questions(
    kind: QuestionKind | None = None,
    difficulty: Difficulty | None = None,
    topic: QuestionTopic | None = None,
    limit: QuestionLimit = 3,
) -> FindQuestionsOut:
    """Search the question bank by kind, difficulty and topic, for example to pick a question that fits the time left. Returns matching questions as the candidate would see them, in bank order, and how many matched. Reads only; it does not add anything to the session."""
    return _run(
        tools.find_questions,
        FindQuestions(kind=kind, difficulty=difficulty, topic=topic, limit=limit),
    )


# ACTS, not READS: run_tests changes no product state (Tool.effect is "reads"), but it starts
# processes and runs code someone else wrote on this host. A host should not present that to its
# user as a read.
@mcp.tool(name="run_tests", annotations=ACTS)
def run_tests(question_id: QuestionId, code: Code) -> RunOut:
    """Run the hidden tests for one coding question against the candidate's Python code and return how many passed. Runs the code, changes nothing. Python only."""
    return _run(tools.run_tests, RunTests(question_id=question_id, code=code))


if __name__ == "__main__":
    mcp.run("streamable-http" if "--http" in sys.argv[1:] else "stdio")
