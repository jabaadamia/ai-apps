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
from pathlib import Path
from typing import Callable

from pydantic import BaseModel

from src import runner
from src.contracts import Contract, FindQuestions, GetPolicy, RunTests
from src.ingest.bank import load_bank
from src.schemas.policy import PolicyOut
from src.schemas.questions import FindQuestionsOut
from src.schemas.run import RunOut
from src.schemas.sessions import QuestionOut

# Who a request comes from. The harness has no accounts yet, so anything that carries a
# caller id is treated as a signed-in user.
VISITOR, USER = "visitor", "user"
EVERYONE = frozenset({VISITOR, USER})
SIGNED_IN = frozenset({USER})

# The effect values used by docs/tool-contracts.md.
READS, ADDS, CHANGES, DELETES = "reads", "adds", "changes", "deletes"

# The repository root, so a document is found whatever directory the process started in.
ROOT = Path(__file__).resolve().parents[1]

# The model names a topic; that name selects a file here. It is never joined to a path, so a
# string that looks like a path is not a topic and never reaches the filesystem. Each value is
# also the citation a report can use, which is why these paths are the return value and not a
# string the model writes.
POLICY_DOCS: dict[str, Path] = {
    "rubric": Path("data/corpus/rubric/rubric.md"),
    "hint-policy": Path("data/corpus/policy/hints.md"),
    "practice-only": Path("data/corpus/policy/practice-only.md"),
    "session-flow": Path("data/corpus/policy/session-flow.md"),
    "coding-bank": Path("data/corpus/bank/coding.md"),
    "oop-design-bank": Path("data/corpus/bank/oop-design.md"),
}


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


def get_policy(args: GetPolicy) -> PolicyOut:
    """Return one policy document's text, with the path a citation can use."""
    document = POLICY_DOCS[args.topic]
    try:
        text = (ROOT / document).read_text(encoding="utf-8").strip()
    except OSError:
        raise ToolFailure(
            f"the {args.topic} policy document is missing. Tell the user and offer another topic"
        ) from None
    return PolicyOut(topic=args.topic, source=document.as_posix(), text=text)


def run_tests(args: RunTests) -> RunOut:
    """Run a question's hidden tests against the candidate's code; return counts and reasons only.

    The question is looked up here, by id, in the bank: the id selects an entry and is never joined
    to a path. Inputs, expected values and the reference solution stay on this side; the result
    carries test numbers and reasons, never data (src/runner.py, src/schemas/run.py).
    """
    question = next((q for q in load_bank() if q["id"] == args.question_id), None)
    if question is None:
        raise ToolFailure(
            f"there is no question called {args.question_id!r}; ask which question the candidate means"
        )
    if question["kind"] != "coding":
        raise ToolFailure(
            f"{args.question_id} is a design question, so there is nothing to execute; "
            "review it in conversation instead"
        )
    if not question.get("entry") or not question.get("tests"):
        raise ToolFailure(
            f"{args.question_id} has no hidden tests yet, so its code cannot be run; "
            "review the code in conversation instead"
        )
    return runner.run(args.question_id, question["entry"], question["tests"], args.code)


def find_questions(args: FindQuestions) -> FindQuestionsOut:
    """Filter the bank in bank order; count every match, then cut to `limit`.

    The filters are fixed sets compared with the bank's values, never used as paths or keys. Each
    match is projected through QuestionOut, so the fields a candidate may not see are dropped here.
    An empty match is a result: the model widens a filter or keeps going.
    """
    matches = [
        question
        for question in load_bank()
        if (args.kind is None or question["kind"] == args.kind)
        and (args.difficulty is None or question["difficulty"] == args.difficulty)
        and (args.topic is None or args.topic in question.get("topics", []))
    ]
    return FindQuestionsOut(
        total=len(matches),
        questions=[QuestionOut(**question) for question in matches[: args.limit]],
    )


TOOLS: dict[str, Tool] = {
    tool.name: tool
    for tool in [
        Tool("get_policy", GetPolicy, get_policy, effect=READS),
        # reads: the bank, through the candidate's projection. It changes no session: picking a
        # question and moving to it is the write half, a session tool (docs/decisions/0010).
        Tool("find_questions", FindQuestions, find_questions, effect=READS, offered_to=EVERYONE),
        # reads: no product state changes. It does run work on the host, which is why the MCP door
        # annotates it ACTS, not READS (docs/tool-contracts.md, run_tests). Offered to everyone,
        # like get_policy: it needs no identity, and the wall clock caps what one call can spend.
        Tool("run_tests", RunTests, run_tests, effect=READS, offered_to=EVERYONE),
    ]
}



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
