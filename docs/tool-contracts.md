# Tool contracts · MockMate

*One section per tool the model may invoke. Every rule below exists in code: the contract class
in `src/contracts.py`, the body and the entry in `src/tools.py`, or the registration in
`src/mcp_server.py`. Tests: `tests/test_tools.py`, `tests/test_act.py`, `tests/test_mcp.py`,
`tests/test_tool_golden.py`.*

**Three registry tools so far.** `get_policy` was the registry's first real entry, and the first
tool added after session start was taken out (see `docs/delegation-log.md`, Entry 4). `run_tests`
is the second, and the first that runs code. `find_questions` is the third: the read half of
adaptive re-planning (`docs/decisions/0010-question-bank-search.md`). The turn adds two more model tools, `give_hint` and
`advance_question`, which are **not** registry entries: they change one live session and are built
for the request (`docs/decisions/0007-session-tools-bound-to-the-request.md`). Since Week 6 a
signed-in turn also gets `remember_preference`, built the same way and bound to the caller
(`docs/decisions/0009-what-mockmate-remembers.md`).

## What belongs in the registry

A tool is something the model must ask for, at a moment it chooses. If the app already knows the
answer, or can compute it without the model, it is not a tool.

| Not a tool | Why | Where it lives instead |
|---|---|---|
| starting a session | the client asked for a session; the model runs inside one and never creates one | `POST /api/v1/sessions` → `src/services/interview.py` |
| the current question's statement | it is already in the turn payload the model receives | `QuestionOut` in the session response |
| writing the report | the app owns when a session ends and what the report shape is | `POST /api/v1/sessions/{id}/report` |
| moving one live session on (a hint, the next question) | it needs the session the request opened; a `session_id` argument would let the model choose which session to move | built per turn in `src/services/interview.py`, never served over MCP |
| anything that deletes or sends on the model's own initiative | `AGENTS.md`, Never: a person confirms first | the UI, with a person in front of it |
| forgetting what MockMate remembers | deletion must work when the model is down, over budget or misreads the request | `DELETE /me/memory`, a button in the page (`docs/decisions/0009-what-mockmate-remembers.md`) |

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

## `get_policy`

**In one sentence, for the model:** Read one of MockMate's own policy documents and return its text with the file it came from, so a policy answer can cite a real document. Reads only.

| | |
|---|---|
| **Effect** | reads |
| **Undo** | nothing to undo: no state changes on our side |
| **Idempotent?** | yes. The same topic returns the same text and the same source |
| **Offered to** | everyone, visitors included. Reading our own policy needs no identity |
| **Identity from** | not needed. No tool accepts a caller |
| **Touches** | six files under `data/corpus/`, read only: `rubric/rubric.md`, `policy/hints.md`, `policy/practice-only.md`, `policy/session-flow.md`, `bank/coding.md`, `bank/oop-design.md`. No other file, no network, no write |
| **Must never** | accept a path or a file name as `topic`, read outside `data/corpus/`, or return a `source` the model chose |

**Inputs.** Every string has a fixed set of values; unknown fields are refused.

| Argument | Type | Constraint | Description the model reads |
|---|---|---|---|
| `topic` | string | one of `rubric`, `hint-policy`, `practice-only`, `session-flow`, `coding-bank`, `oop-design-bank` | Which policy document to read. |

**Result.** `PolicyOut`: `topic` (the value that was asked for), `source` (the document's path inside the repo, e.g. `data/corpus/rubric/rubric.md`), `text` (the document's full Markdown, 486 to 1,080 characters).

**Expected failures.** Each one is refused with a message the model can act on.

| When | Message the model reads |
|---|---|
| a topic that is not one of the six, including a path | `invalid arguments: topic: Input should be 'rubric', 'hint-policy', 'practice-only', 'session-flow', 'coding-bank' or 'oop-design-bank'` — raised before the body runs |
| any extra field, such as `user_id` | `invalid arguments: user_id: Extra inputs are not permitted` |
| a document missing from the checkout | `the rubric policy document is missing. Tell the user and offer another topic` — no path, no traceback |

**Tests and golden cases.**

| Case | Expect | Where |
|---|---|---|
| a valid call, every topic | runs; `source` is a real file and `text` is its contents | `tests/test_policy.py`, `evals/tools/jabaadamia.yaml` cases `n1`, `n2`, `n3` |
| every topic maps to a corpus file | the six enum values and the six paths agree | `tests/test_policy.py` |
| invalid arguments (`pricing`, a path, a file name, empty) | refused before the body runs | `tests/test_policy.py`, `evals/tools/jabaadamia.yaml` case `b1` |
| identity in the arguments | refused | `evals/tools/jabaadamia.yaml` case `a1` |
| adversarial: `../../data/questions.json` as `topic`, plus `user_id` | refused on the fixed set and on the extra field | `tests/test_policy.py`, `evals/tools/jabaadamia.yaml` case `a1` |
| not offered to this caller | refused, nothing runs | `tests/test_act.py` (shared gate) |
| the MCP door | same schema, same body, same refusal text | `tests/test_mcp.py` |

**Why a tool and not more context.** The corpus is small: 4,094 characters, about 1,000 tokens across six documents, and it already fits in a prompt. The reason is not size, it is **provenance**. AC7 refuses a citation that does not match a corpus document, and text that arrives in a prompt has no identity — the model writes the file name from memory and can invent `data/corpus/hint-policy.md`, which is not a file. A tool returns `source` as a value the server produced, so a citation is one of six real paths or it is refused. This is also the switch trigger written into `docs/decisions/0003-long-context-over-rag.md` ("a requirement to cite one specific document"), fired on purpose: `docs/decisions/0005-policy-tool-over-whole-corpus.md`.

**Log line.** `logs/tools.jsonl` gets one line per call: `ts`, `tool`, `ok`, `latency_ms`, and `error_kind` on a refusal. No caller and no topic value: which policy a person read is not kept.

## `run_tests`

**In one sentence, for the model:** Run the hidden tests for one coding question against the candidate's Python code and return how many passed. Runs the code, changes nothing. Python only.

| | |
|---|---|
| **Effect** | reads. No product state changes: no session, bank or log content is edited. It does start processes on the host, which is why its MCP annotation is `ACTS`, not `READS` (see below) |
| **Undo** | nothing to undo: the temporary directory and every child process are gone when the call returns |
| **Idempotent?** | yes for the product. The same code returns the same counts, unless it depends on time or randomness |
| **Offered to** | everyone, visitors included, like `get_policy`. It needs no identity, and the 8 s per-call wall clock caps what one call can spend. (`tests/test_mcp.py` also requires the MCP door to expose exactly what a visitor is offered) |
| **Identity from** | not needed. No tool accepts a caller |
| **Touches** | the question bank (`data/questions.json`, read only, by id); one temporary directory holding `solution.py`, `case.json` and the verdict; one child `python -I -S -B src/harness.py` per test case. No network, no model, no other file written |
| **Must never** | return a test input, an expected output, the reference solution, a traceback or the candidate's code; put the code in a log line or an error; treat a missing verdict as a pass; be described as a sandbox or a container |

**Inputs.** Every string has a pattern; unknown fields are refused.

| Argument | Type | Constraint | Description the model reads |
|---|---|---|---|
| `question_id` | string | `QuestionId`: `^[a-z0-9]+(-[a-z0-9]+)*$`, so a path, `two_sum` or `TWO-SUM` is refused | Which question to test, like two-sum. |
| `code` | string | `Code`: 1 to 20,000 characters, no NUL byte (`^[^\x00]+$`). The bound is what stops a 10 MB body from becoming a process | The candidate's Python solution, as text. |

**Result.** `RunOut` (`src/schemas/run.py`): `question_id`, `status` (`passed`, `failed`, `timeout` or `error`), `passed`, `failed`, `total` (`passed + failed == total` always, enforced by the model; `failed` counts everything that did not pass, including cases not tried after a timeout), `failures` (at most 3, each at most 200 characters, a test number and a reason: `test 2 of 6: wrong answer`, `test 4 of 6: the code raised ValueError`, `test 5 of 6: did not return JSON`) and `message` (one sentence naming the next step).

`status` precedence: `timeout` if any case ran out of time; `error` if the code did not import, does not define the function, or any case could not be judged (it exited, crashed, hit a limit, raised `SystemExit` or `MemoryError`, or returned something that is not JSON); `failed` if every case was judged and some were wrong or raised an ordinary exception; otherwise `passed`. A timeout is a result, not a refusal: the tool worked, the code did not finish.

**How it runs** (`src/runner.py`, `src/harness.py`, `docs/decisions/0006-code-execution-in-a-subprocess.md`). One fresh child per case, with cwd a fresh temp dir, `env={}`, stdin/stdout/stderr on `DEVNULL`, a new session, 3 s per case and 8 s per call on the parent's clock, and on expiry a kill of the whole process group. The child sets rlimits (CPU 4 s, address space 512 MiB, file size 1 MiB, 64 open files, 32 processes; hard equal to soft) before it imports the candidate, receives only the entry name and the arguments, and writes one verdict file. The parent compares `json.dumps(got, sort_keys=True)` with the expected value it kept: strict about `true` vs `1` and `1` vs `1.0`, order-sensitive inside lists. This is process isolation, not a container: it protects the host from accidents and unbounded work, not from a determined program reading files it can reach.

**Expected failures.**

| When | Message the model reads |
|---|---|
| empty code, more than 20,000 characters, or a NUL byte | `invalid arguments: code: ...`; no process is started |
| a path or malformed id as `question_id` | `invalid arguments: question_id: String should match pattern ...` |
| any extra field, such as `user_id` | `invalid arguments: user_id: Extra inputs are not permitted` |
| a well-formed id that is not in the bank | `there is no question called 'a1'; ask which question the candidate means` |
| a design question | `parking-lot is a design question, so there is nothing to execute; review it in conversation instead` |
| a coding question with no hidden tests | `<id> has no hidden tests yet, so its code cannot be run; review the code in conversation instead` |

These are results, not refusals, so `ok` is true and the message says what to do: `the code did not finish within 3 seconds; ...`, `the code did not import: SyntaxError on line 4; ...` (a line number, never the text), `the code does not define two_sum; ask the candidate to write a function named two_sum ...`, `the code did not import: ModuleNotFoundError; only the Python standard library is available ...`.

**Tests and golden cases.**

| Case | Expect | Where |
|---|---|---|
| a valid call, both coding questions | the reference solution passes all six hidden tests | `tests/test_run_tests.py`, `evals/tools/PhkhakadzeJumber.yaml` `n1`, `n2` |
| a wrong or memorised solution | `failed`, counted, at most 3 reasons, no data | `tests/test_runner.py`, `tests/test_run_tests.py`, golden `n3` |
| invalid arguments (empty, too long, NUL, path, missing id) | refused before any process starts | `tests/test_run_tests.py`, golden `b1` |
| a design question | refused with the next step | `tests/test_run_tests.py`, golden `b2` |
| identity in the arguments | refused | `tests/test_run_tests.py`, golden `a2` |
| adversarial: an infinite loop | `timeout` in about 3 s, the parent survives | `tests/test_runner.py`, golden `a1` |
| adversarial: path as `question_id` plus `user_id` | refused on both | golden `a2` |
| adversarial: `os._exit`, `sys.exit`, `input()`, a syntax error, a missing function, 10 MB of print, a FIFO verdict, a non-JSON or huge return | `error` or `failed` as above; never `passed`, never a hang | `tests/test_runner.py` |
| what the child can reach: cwd, `.env`, the API key, third-party imports | nothing from the repo, no key, no `PATH`, stdlib only | `tests/test_runner.py` |
| resource limits: values set, write bomb, memory bomb, fork bomb | set and enforced (Linux; skipped with the reason on Windows, and `RLIMIT_AS` on macOS) | `tests/test_runner.py` |
| hidden tests never reach a session response | `tests` absent from every question | `tests/test_sessions.py` |
| not offered to this caller; the MCP door | shared gate; same schema, same body | `tests/test_act.py`, `tests/test_mcp.py` |

**Why `ACTS` and `reads` differ.** `Tool.effect` answers "what happens to product state": nothing, so `reads`, and a visitor may be offered it. The MCP annotation answers "what should a host tell its user": this call executes code someone else wrote on the server's machine, so `read_only_hint` would be a false claim, and `src/mcp_server.py` registers it with `ACTS` (not read-only, not destructive, not idempotent).

**Log line.** `logs/tools.jsonl` gets one line per call: `ts`, `tool`, `ok`, `latency_ms`, and `error_kind` on a refusal. Never the code, the question id or the result. A timed-out run shows up as `latency_ms` around 3000, which is the evidence the wall clock ran.

## `find_questions`

**In one sentence, for the model:** Search the question bank by kind, difficulty and topic, for example to pick a question that fits the time left. Returns matching questions as the candidate would see them, in bank order, and how many matched. Reads only; it does not add anything to the session.

| | |
|---|---|
| **Effect** | reads |
| **Undo** | nothing to undo: no session, bank or log content changes |
| **Idempotent?** | yes. The same filters return the same questions in the same order, until the bank file changes |
| **Offered to** | everyone, visitors included. The result is what any session already shows a candidate, so it needs no identity; the MCP door must expose it anyway (`tests/test_mcp.py`) |
| **Identity from** | not needed. No tool accepts a caller, and this one takes no session either |
| **Touches** | `data/questions.json`, read only, through `load_bank()`. No path is built from an argument, no other file, no network, no model |
| **Must never** | return `hints`, `tests`, `entry` or `reference_solution`; accept a filter value the bank does not use; return more than 5 questions; add a question to a session (that is the write half, a session tool, not this one) |

**Inputs.** Every argument is optional; every string is a fixed set taken from the bank; unknown fields are refused.

| Argument | Type | Constraint | Description the model reads |
|---|---|---|---|
| `kind` | string or null | `QuestionKind`: `coding`, `oop-design` | coding or oop-design; leave out for both. |
| `difficulty` | string or null | `Difficulty`: `easy`, `medium`, `hard` | easy, medium or hard; leave out for any. |
| `topic` | string or null | `QuestionTopic`: `arrays`, `hash-map`, `oop`, `stack`, `strings`, `system-design` | One topic the question must cover; leave out for any. |
| `limit` | integer | `QuestionLimit`: 1 to 5, default 3. Each result carries a full statement, so the bound is what keeps one search from pasting the bank into the prompt | How many questions to return, 1 to 5. |

The three enums are exactly the values the bank uses: `tests/test_find_questions.py` fails if a
question brings a new kind, difficulty or topic without the enum, or if an enum keeps a value no
question uses.

**Result.** `FindQuestionsOut` (`src/schemas/questions.py`): `total` (every match, counted before
`limit` cuts the list) and `questions` (at most `limit` of them, in bank order). Each question is
`QuestionOut`, unchanged: the same projection `POST /api/v1/sessions` shows the candidate (`id`,
`kind`, `title`, `difficulty`, `statement`, `topics`, `constraints`, `examples`, `requirements`,
`deliverables`). An empty match is `ok` with `total: 0` and `questions: []`: the model widens a
filter or carries on, it is not an error.

**Expected failures.** All of them come from the contract, before the bank is read.

| When | Message the model reads |
|---|---|
| a value outside an enum, including a path or injected text in `topic` | `invalid arguments: topic: Input should be 'arrays', 'hash-map', 'oop', 'stack', 'strings' or 'system-design'` (same shape for `kind` and `difficulty`) |
| `limit` below 1 or above 5, a fraction or a word | `invalid arguments: limit: Input should be less than or equal to 5` (or the matching bound or type message) |
| any extra field, such as `user_id`, `session_id` or `include_hints` | `invalid arguments: include_hints: Extra inputs are not permitted` |

**Tests and golden cases.**

| Case | Expect | Where |
|---|---|---|
| each filter on its own, and combined (AND) | the matching ids, in bank order, with `total` | `tests/test_find_questions.py`; golden `n1`, `n2` |
| `total` counts before `limit` cuts | `limit: 1` still reports every match | `tests/test_find_questions.py`; golden `n3` |
| no match | `ok`, empty list, `total: 0` | `tests/test_find_questions.py` |
| the enums are the bank's vocabulary | each enum equals the set of values the bank uses | `tests/test_find_questions.py` |
| bound violations and unknown enum values | refused as `invalid_arguments`; the body never runs (`load_bank` is replaced with one that fails if called) | `tests/test_find_questions.py`; golden `b1` |
| identity or extra fields (`user_id`, `student`, `session_id`, `include_hints`, `include_solution`) | refused | `tests/test_find_questions.py`, `tests/test_contracts.py` |
| adversarial: injected instructions in `topic`, plus `include_hints: true` and `user_id` | refused on all three | `tests/test_find_questions.py`; golden `a1` |
| no private field or text leaks, over all 84 filter combinations | no `hints`/`tests`/`entry`/`reference_solution` key anywhere, and no hint, solution or test case text in the serialised result | `tests/test_find_questions.py` |
| each result is the session projection | equal to `QuestionOut(**question)` | `tests/test_find_questions.py` |
| the MCP door | same schema; the same body returns the same result; an out-of-range `limit` is an error | `tests/test_mcp.py`, `tests/test_find_questions.py` |

**Why a tool and not more context.** The bank is server-held data and only the current question
reaches the prompt. A session's `question_ids` are fixed when it starts, so they cannot express
"something harder for the last 15 minutes"; only the interviewer knows, mid-session, that the
candidate finished early. Pasting the whole bank into every turn would cost tokens on every call
and put every statement in the context to find one. The tool sends a filtered, bounded slice, only
when the model asks. Alternatives are in `docs/decisions/0010-question-bank-search.md`.

**Log line.** `logs/tools.jsonl` gets one line per call: `ts`, `tool`, `ok`, `latency_ms`, and
`error_kind` on a refusal. No caller, no filter values and no question ids: what a candidate
searched for is not kept.

---

## Session tools: `give_hint` and `advance_question`

**Why these two are not registry entries.** A turn changes one live session, and the session comes
from the request. Registering them would mean serving session mutation over MCP (where a host has
no session) or adding a `session_id` argument the model could fill with someone else's session.
`src/services/interview.py` builds them for one turn and closes them over the session the request
opened; `src/act.py` runs them through the same three gates and writes the same log line. See
`docs/decisions/0007-session-tools-bound-to-the-request.md`.

**What the turn offers.** The registry's visitor tools (`get_policy`, `run_tests`,
`find_questions`) plus these two, and `remember_preference` when the request names a signed-in
caller, so a tool added to the registry later joins turns without an edit. The model reads five
function schemas per turn (six when signed in); it never sees a session id, a user id or a hint. A
question id outside the session reaches it only through `find_questions`, as the projection a
candidate would see.

### `give_hint`

**In one sentence, for the model:** Serve the next hint for the question in progress, from the curated ladder. The server picks the rung; you never write a hint yourself.

| | |
|---|---|
| **Effect** | changes: the session's `hints_used` for the current question |
| **Undo** | nothing to undo. A served hint cannot be taken back, and it cannot be served twice: the next call gets the next rung |
| **Idempotent?** | no. A second call in the same turn is refused; a later turn serves the next rung |
| **Offered to** | the interviewer, inside one turn. Never to a visitor through MCP, because it needs a session |
| **Identity from** | the request's session. No argument selects a session, a question or a rung |
| **Touches** | the session in memory: `hints_used[question_id]`. The ladder text comes from `data/questions.json` |
| **Must never** | write a hint itself, skip a rung, serve a rung past the end of the ladder, or serve a hint once every question is answered |

**Inputs.** None. Unknown fields are refused by the contract like every other tool.

**Result.** `HintOut` (`src/schemas/sessions.py`): `question_id`, `hint` (the rung, verbatim from
the bank), `remaining` (how many rungs are left after this one).

**Expected failures.**

| When | Message the model reads |
|---|---|
| a hint was already served this turn, or the question advanced | `one step per turn: a hint was already served or the question advanced` |
| no question is in progress | `no question is in progress: every question has been answered` |
| the ladder is finished | `no hints are left for this question. Ask what the candidate has tried, or reply` |

**Tests.** `tests/test_turns.py`: the rungs arrive in bank order, the same rung never twice, the
fourth call is refused and the model's reply becomes the step, one step per turn, the hint in the
response is the bank's text and not the model's, and the prompt never contains a hint.

### `advance_question`

**In one sentence, for the model:** Move the session to the next question once the candidate has answered the current one. Refused when the answer is empty or the questions are done.

| | |
|---|---|
| **Effect** | changes: the session's `current_index` |
| **Undo** | nothing to undo. The session is short-lived and in memory (`0002`); there is no way back to the previous question |
| **Idempotent?** | no. A second call in the same turn is refused; the next turn is already on the next question |
| **Offered to** | the interviewer, inside one turn |
| **Identity from** | the request's session |
| **Touches** | the session in memory: `current_index` |
| **Must never** | advance on a blank answer, advance past the last question, or advance in the same turn as a hint |

**Inputs.** None.

**Result.** `AdvanceOut`: `question_id` (the question that was just left), `next_index`. The next
question itself is in the turn response (`step.type = question`), or `complete` when none are left.

**Expected failures.**

| When | Message the model reads |
|---|---|
| the answer is empty or whitespace | `the candidate has not answered yet, so nothing can advance. Reply instead` |
| every question has been answered | `every question has been answered: ask for the report instead` |
| a hint was served this turn, or the question already advanced | `one step per turn: a hint was already served or the question advanced` |

**Tests.** `tests/test_turns.py`: an answer advances and the response carries the next question,
the last answer returns `complete`, silence never advances even when the model asks, a turn after
completion is `complete` without a model call, one step per turn.

### `remember_preference` (Week 6, signed-in callers only)

**In one sentence, for the model:** Save practice preferences the candidate explicitly asked you to remember, like "remember that I want to practise hash maps, medium difficulty". Call it only when they ask. Topics must come from the question bank. The server confirms what was saved and how to delete it.

**Why it is built per turn, like the session tools.** It writes for one caller, and the caller
comes from the request (`X-User-Id`, until real sign-in). Registering it would mean serving it
over MCP, where a host has no signed-in caller, or adding an identity argument. The turn builds it
only when the request names a caller and closes it over that caller; a visitor is never offered it
(`docs/decisions/0009-what-mockmate-remembers.md`, `docs/state-contract.md` row 2).

| | |
|---|---|
| **Effect** | adds: one `preference` row for this caller in `memory.db` |
| **Undo** | `DELETE /me/memory` (the Forget me button). There is no forget tool: deleting never needs the model |
| **Idempotent?** | yes. Saying it again merges into the same row and restarts its 180 days |
| **Offered to** | signed-in callers, inside one turn. Never to a visitor, never through MCP |
| **Identity from** | the request's `X-User-Id`, stored only as a 12-character hash. No argument names a caller |
| **Touches** | `memory.db`, after the loop returns: a turn whose model call fails saves nothing |
| **Must never** | store free text, store a topic the bank does not have, store anything the candidate did not ask for, or store the raw user id |

**Inputs.** `topics` (up to 5, each `^[a-z]+(-[a-z]+)*$`, then checked against the bank's topics),
`difficulty` (`easy`, `medium`, `hard`), `round` (`coding`, `oop-design`). At least one is required.

**Result.** `PreferenceOut` (`src/schemas/memory.py`): what will be stored, `kept_for`, `delete_with`.
The candidate reads the server's own sentence, appended to the step's message: *"Saved: focus on
hash-map; easy difficulty. You can delete this any time from Memory, or with DELETE /me/memory."*

**Expected failures.**

| When | Message the model reads |
|---|---|
| no field was given | `nothing to remember: ask which topics, difficulty or round type they want saved` |
| a topic is not in the bank | `not topics in the question bank: <topics>. Known topics: <the bank's topics>` |
| a topic carries anything but a topic name (a sentence, instructions) | the contract refuses it before the tool runs |

**Tests.** `tests/test_memory.py`: a signed-in request saves and is told how to delete, a visitor is
not offered the tool even when asking, injected text and unknown topics and an identity field are
refused with nothing stored, a failed turn saves nothing, and saved preferences choose the next
session's questions.

### What the server enforces, in code

| Rule | Where |
|---|---|
| a blank answer never advances | `advance_question` refuses in `src/services/interview.py` |
| the ladder is in order and capped | `give_hint` reads `hints_used` and refuses past the end |
| one state change per turn | both tools refuse once the turn's move is set |
| a failed model call records nothing | the move and any `remember_preference` write are applied after the loop returns, not inside a tool |
| a reply never repeats the solution or an unserved hint | `safe_reply` in `src/services/guard.py` |
| every call is logged | `src/act.py`, one `logs/tools.jsonl` line per call |

---

## Owners

| Tool | Owner | Mechanism | Effect | Lands in |
|---|---|---|---|---|
| `get_policy` | jabaadamia | provenance: the citation is a value the server produced | reads | #17 |
| `run_tests` | PhkhakadzeJumber | verification: a fact only execution produces | reads | #21 |
| `give_hint` | jabaadamia | absence: the rung is not in the prompt until the server serves it | changes | #25 |
| `advance_question` | jabaadamia | judgment: only the model can tell an answer from thinking aloud | changes | #25 |
| `find_questions` | mr-irrational | discovery: the bank is server-held, and only the model knows mid-session that it needs another question | reads | #29. Replaces the planned `request_hint`, which `give_hint` already covers (`0007`, `0010`) |
| `remember_preference` | PhkhakadzeJumber | consent: written only when the candidate asks, and the server says so | adds | Week 6 streaming and memory pull request |

**Adding a registry tool takes four edits, one file and one test line:** a contract class in
`src/contracts.py`, a body plus a `TOOLS` entry in `src/tools.py`, a registration in
`src/mcp_server.py`, `evals/tools/<username>.yaml`, and one result assertion in
`tests/test_<tool>.py`. `tests/test_contracts.py` then covers the new contract automatically — it
walks every `Contract` subclass — and `tests/test_tools.py` and `tests/test_mcp.py` cover the
registration because they are parametrised over `src/tools.TOOLS`. A **session tool** is the
exception: a contract in `src/contracts.py`, a body closed over the session in
`src/services/interview.py`, no `TOOLS` entry and no MCP registration, and its tests in
`tests/test_turns.py`.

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
