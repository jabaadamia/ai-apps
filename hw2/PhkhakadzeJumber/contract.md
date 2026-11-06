# HW2 · Tool contract · `run_tests` · PhkhakadzeJumber

*Code on `main`: `src/contracts.py` (`Code`, `RunTests`), `src/tools.py` (`run_tests`, the
registry entry), `src/runner.py` (the parent: processes, wall clock, comparison),
`src/harness.py` (the child: limits, one call, one verdict), `src/schemas/run.py` (`RunOut`),
`src/mcp_server.py` (`run_tests`), `evals/tools/PhkhakadzeJumber.yaml`, decision record
`docs/decisions/0006-code-execution-in-a-subprocess.md`. Product pull request: #21 (issue #20).*

**In one sentence, for the model:** Run the hidden tests for one coding question against the candidate's Python code and return how many passed. Runs the code, changes nothing. Python only.

| | |
|---|---|
| **Effect** | reads: no product state changes. The MCP annotation is `ACTS`, not `READS`, because the call runs code on the host and a host should not present that to its user as a read |
| **Undo** | nothing to undo: the temporary directory and every child process are gone when the call returns |
| **Idempotent?** | yes. The same code returns the same counts, unless the code itself depends on time or randomness |
| **Offered to** | everyone, visitors included, like `get_policy`. It needs no identity, and the 8 s per-call wall clock caps what one call can spend |
| **Identity from** | not needed. No argument names a caller; `extra="forbid"` refuses `user_id` |
| **Touches** | `data/questions.json`, read only, looked up by id; one temp dir holding `solution.py`, `case.json` and one verdict file; one `python -I -S -B src/harness.py` child per test case. No network, no model, no other write |
| **Must never** | return a test input, an expected output, the reference solution, a traceback or the candidate's code; put the code in a log line or an error; treat a missing verdict as a pass |

**Inputs**

| Argument | Type | Constraint | Description the model reads |
|---|---|---|---|
| `question_id` | string | `^[a-z0-9]+(-[a-z0-9]+)*$`, so a path, `two_sum` or `TWO-SUM` is refused | Which question to test, like two-sum. |
| `code` | string | 1 to 20,000 characters, no NUL byte (`^[^\x00]+$`) | The candidate's Python solution, as text. |

Unknown fields are refused. The 20,000-character bound is the lock that matters most: it is what stops a 10 MB body from ever becoming a process.

**Result.** `RunOut`: `question_id`, `status` (`passed`, `failed`, `timeout` or `error`), `passed`, `failed`, `total` (`passed + failed == total`, enforced by the model), `failures` (at most 3 strings of at most 200 characters, a test number and a reason, like `test 2 of 6: wrong answer`) and `message` (one sentence naming the next step). It carries no inputs, no expected values and no code. A timeout is a result, not a refusal.

**Expected failures**

| When | Message the model reads |
|---|---|
| empty code, more than 20,000 characters, or a NUL byte | `invalid arguments: code: String should have at least 1 character` (or the length or pattern rule); no process is started |
| a path as `question_id` | `invalid arguments: question_id: String should match pattern '^[a-z0-9]+(-[a-z0-9]+)*$'` |
| any extra field, such as `user_id` | `invalid arguments: user_id: Extra inputs are not permitted` |
| a well-formed id that is not in the bank | `there is no question called 'a1'; ask which question the candidate means` |
| a design question | `parking-lot is a design question, so there is nothing to execute; review it in conversation instead` |

When the code itself misbehaves the call still succeeds, and `message` says what to do: `the code did not finish within 3 seconds; ...`, `the code did not import: SyntaxError on line 4; ...` (a line number, never the text), `the code does not define two_sum; ask the candidate to write a function named two_sum ...`.

**Tests and golden cases**

| Case | Expect | Where |
|---|---|---|
| a valid call, both coding questions | `passed`, 6 of 6; every reference solution passes its own hidden tests | golden `n1`, `n2`; `tests/test_run_tests.py` |
| a wrong or memorised solution | `failed`, counted, no data in the result | golden `n3`; `tests/test_runner.py`, `tests/test_run_tests.py` |
| invalid arguments (empty, too long, NUL, path) | refused before any process starts | golden `b1`; `tests/test_run_tests.py` |
| a question that cannot be run | refused with the next step | golden `b2`; `tests/test_run_tests.py` |
| identity in the arguments | refused | golden `a2`; `tests/test_contracts.py` (every contract) |
| not offered to this caller | refused, nothing runs | `tests/test_act.py` (shared gate) |
| adversarial: `while True: pass` | `timeout` in about 3 s; the API process survives | golden `a1`; `tests/test_runner.py` |
| adversarial: `../../data/questions.json` as `question_id`, plus `user_id: s999` | refused on the pattern and on the extra field | golden `a2` |
| adversarial code: `os._exit`, `sys.exit`, `input()`, a fork bomb, a memory bomb, a write bomb, 10 MB of print, reading `.env`, the API key, `import yaml` | never `passed`, never a hang, nothing reaches the model | `tests/test_runner.py` |
| the MCP door | same schema, same body, same refusal text | `tests/test_mcp.py` |

**The boundary.** One fresh child process per test case: cwd a fresh temp dir, `env={}`, stdin, stdout and stderr on `DEVNULL`, its own process group killed as a whole, 3 s per case and 8 s per call, and rlimits on CPU, memory, file size, open files and processes (POSIX only). The child is given the arguments but never the expected value; the parent keeps that and compares, so the worst a hostile solution can do is return the right answer. **This is not a container:** it protects the host from accidents and from unbounded work, not from a determined program reading files it can reach. That is acceptable because MockMate is practice only and the candidate is running their own code (ADR 0006).

**Why a tool and not more context.** The model can read code but cannot know whether it passes on inputs it has not seen; that is a fact only execution produces. A tool gives the interviewer that fact, a count of hidden tests passed, without putting the tests or the answers anywhere near the prompt.

**Log line.** `logs/tools.jsonl` gets one line per call: `ts` (Asia/Tbilisi), `tool`, `ok`, `latency_ms`, and `error_kind` on a refusal. It leaves out the code, the question id and the result. A timeout shows up as `latency_ms` of about 3000, which is the evidence that the wall clock ran.
