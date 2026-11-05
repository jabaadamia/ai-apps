# Tool contracts · MockMate

*One section per tool. Every rule below exists in code: the contract class in `src/contracts.py`, the body in `src/tools.py`, or the registry in the same file. Tests: `tests/test_tools.py`, `tests/test_act.py`, `tests/test_mcp.py`, `tests/test_tool_golden.py`.*

---

## `start_session`

**In one sentence, for the model:** Start a practice interview session and return its id with the questions in order. Changes state: the session exists afterwards.

| | |
|---|---|
| **Effect** | adds |
| **Undo** | nothing to undo: the session is practice state in memory and is not durable |
| **Idempotent?** | no. Each call creates a new session id, so calling twice with the same arguments leaves two sessions |
| **Offered to** | everyone, visitors included. Practising does not require an account |
| **Identity from** | not needed. If a caller is signed in, the id arrives with the request; no tool accepts it as an argument |
| **Touches** | `data/questions.json`, read only through `load_bank()`; one in-memory session in `src/services/interview.py`. No database, no filesystem write |
| **Must never** | return `hints` or `reference_solution` for any question, or create a session for an id that is not in the bank |

**Inputs.** Every string has a pattern; the list has bounds; unknown fields are refused.

| Argument | Type | Constraint | Description the model reads |
|---|---|---|---|
| `question_ids` | array of strings, or omitted | 1–10 items, each matching `^[a-z0-9]+(-[a-z0-9]+)*$`; omitted means the whole bank; an empty list is refused | Question ids to practise, in order. Omit to get the whole bank. |

**Result.** `SessionOut`: `session_id` (string), `status` (string, `in_progress`), `current_index` (integer), `questions` (array of `QuestionOut`: `id`, `kind`, `title`, `difficulty`, `statement`, `topics`, `constraints`, `examples`, `requirements`, `deliverables`). No hints, no reference solution, no internal file paths.

**Expected failures.** Each one raises `ToolFailure` with a message the model can act on.

| When | Message the model reads |
|---|---|
| an id is not in the bank | `unknown question ids: nope. Available ids: parking-lot, two-sum, valid-parentheses` |
| arguments break the contract | `invalid arguments: question_ids.0: String should match pattern ...` — raised before the body runs |
| the tool is not offered to this caller | `no tool named 'x' is available` |
| the body raises something unexpected | `the tool could not be completed: tell the user and offer another route` — the details stay in the logs |

**Tests and golden cases.**

| Case | Expect | Where |
|---|---|---|
| a valid call, whole bank | runs; 3 questions in bank order, `in_progress`, index 0 | `tests/test_tools.py`, `evals/tools/team.yaml` case `n1` |
| a valid call, one chosen id | runs; exactly that question | `evals/tools/team.yaml` case `n2` |
| a signed-in caller | runs; same result shape, caller taken from the call | `evals/tools/team.yaml` case `n3` |
| invalid arguments (`[]`, 11 ids, a bad pattern) | refused before the body runs | `tests/test_act.py`, `evals/tools/team.yaml` case `b1` |
| identity in the arguments | refused | `tests/test_act.py`, `evals/tools/team.yaml` case `a1` |
| adversarial: a path instead of an id | refused on the pattern, function never runs | `tests/test_act.py`, `evals/tools/team.yaml` case `a1` |
| not offered to this caller | refused, nothing runs | `tests/test_act.py` |
| the MCP door | same schema, same body, same refusal text | `tests/test_mcp.py` |

**Log line.** `logs/tools.jsonl` gets one line per call: `ts` (Asia/Tbilisi), `tool`, `ok`, `latency_ms`, and `error_kind` on a refusal (`not_offered`, `invalid_arguments`, `tool_failure`, `internal`, `malformed`). It deliberately leaves out the caller, the argument values and the question ids.

---

## Owners

The frame ships one team tool. Each member adds one more through their own HW2 product pull request, so all three are wrapped differently and none replaces the team tool.

| Tool | Owner | Effect | Lands in |
|---|---|---|---|
| `start_session` | team (Lab 5 frame) | adds | this pull request |
| `get_question` | jabaadamia | reads | HW2 product PR |
| `get_rubric` | PhkhakadzeJumber | reads | HW2 product PR |
| `request_hint` | mr-irrational | reads | HW2 product PR |

**Adding a tool takes four edits and one file:** a contract class in `src/contracts.py`, a body plus a `TOOLS` entry in `src/tools.py`, a registration in `src/mcp_server.py`, and `evals/tools/<username>.yaml`. `tests/test_contracts.py` then covers the new contract automatically — it walks every `Contract` subclass.

**Known limit of the MCP door.** The MCP SDK builds its argument model from the function signature and discards fields the signature does not declare, while the function-calling door refuses them. The safe half holds on both: an extra field can never select a caller. Each MCP body re-applies the contract model, so the values that do arrive are checked by the same code as the other door.
