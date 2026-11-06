# Tool contracts · MockMate

*One section per tool the model may invoke. Every rule below exists in code: the contract class
in `src/contracts.py`, the body and the entry in `src/tools.py`, or the registration in
`src/mcp_server.py`. Tests: `tests/test_tools.py`, `tests/test_act.py`, `tests/test_mcp.py`,
`tests/test_tool_golden.py`.*

**The registry is empty at this commit.** The Lab 5 frame shipped with `start_session` in it, and
that was the wrong place for it (see `docs/delegation-log.md`, Entry 4). The three HW2 tools
listed under [Owners](#owners) arrive one per product pull request; each adds its own section
here, its own `evals/tools/<username>.yaml`, and the tests below pick it up without edits.

## What belongs in the registry

A tool is something the model must ask for, at a moment it chooses. If the app already knows the
answer, or can compute it without the model, it is not a tool.

| Not a tool | Why | Where it lives instead |
|---|---|---|
| starting a session | the client asked for a session; the model runs inside one and never creates one | `POST /api/v1/sessions` → `src/services/interview.py` |
| the current question's statement | it is already in the turn payload the model receives | `QuestionOut` in the session response |
| writing the report | the app owns when a session ends and what the report shape is | `POST /api/v1/sessions/{id}/report` |
| anything that deletes or sends on the model's own initiative | `AGENTS.md`, Never: a person confirms first | the UI, with a person in front of it |

The registry is also not a safety net: every entry is a capability the model gains, and it is
offered to a caller only if `Tool.offered_to` allows it (`src/tools.tools_for`). A visitor is
never offered a delete.

## What every tool section states

Copy this shape. A row with no code behind it does not belong in the document.

| | |
|---|---|
| **In one sentence, for the model** | the docstring of the contract class, word for word — it is the description the model reads |
| **Effect** | one of `reads`, `adds`, `changes`, `deletes` |
| **Undo** | what a person does if the call was a mistake |
| **Idempotent?** | yes or no, and what happens if it is called twice |
| **Offered to** | visitor, signed-in, or both |
| **Identity from** | where the caller comes from — never an argument |
| **Touches** | files, stores, subprocesses |
| **Must never** | the lines a reviewer checks first |

Then: inputs with their constraints, the result shape, expected failures with the exact message
the model reads, the test and golden-case table, and the log line for the tool.

## The three gates

`call_tool` (`src/act.py`) runs every call through, in order: is this tool offered to this
caller; do the arguments satisfy the contract; does the body refuse with `ToolFailure`. A refusal
at gate 1 or 2 happens before any tool code runs. `call_tool` never raises: every outcome becomes
a dict the model can read and one log line.

## Log line

`logs/tools.jsonl` gets one line per call: `ts` (Asia/Tbilisi), `tool`, `ok`, `latency_ms`, and
`error_kind` on a refusal (`not_offered`, `invalid_arguments`, `tool_failure`, `internal`,
`malformed`). It deliberately leaves out the caller, the argument values and the question ids.
Tests write to a temporary path (`tests/conftest.py`), so a test run never edits the repository's
log files.

## Owners

| Tool | Owner | Mechanism | Effect | Lands in |
|---|---|---|---|---|
| `get_policy` | jabaadamia | provenance: the citation is a value the server produced | reads | HW2 product PR |
| `run_tests` | PhkhakadzeJumber | verification: a fact only execution produces | reads | HW2 product PR |
| `request_hint` | mr-irrational | absence: the answer is not in the prompt at all | reads | HW2 product PR |

**Adding a tool takes four edits, one file and one test line:** a contract class in
`src/contracts.py`, a body plus a `TOOLS` entry in `src/tools.py`, a registration in
`src/mcp_server.py`, `evals/tools/<username>.yaml`, and one result assertion in
`tests/test_<tool>.py`. `tests/test_contracts.py` then covers the new contract automatically — it
walks every `Contract` subclass — and `tests/test_tools.py` and `tests/test_mcp.py` cover the
registration because they are parametrised over `src/tools.TOOLS`.

## Known limit of the MCP door

The MCP SDK builds its argument model from the function signature and discards fields the
signature does not declare, while the function-calling door refuses them. The safe half holds on
both: an extra field can never select a caller. Each MCP body re-applies the contract model
(`_run(tools.<name>, <Contract>(...))`), so the values that do arrive are checked by the same code
as the other door.

MCP annotations are not the same question as `Tool.effect`. `effect` says what happens to product
state; the annotation says what a host should tell its user. A tool that leaves the product
untouched can still run work a host should not treat as a read, so it declares `ACTS` in
`src/mcp_server.py` rather than `READS`, and its section says why.
