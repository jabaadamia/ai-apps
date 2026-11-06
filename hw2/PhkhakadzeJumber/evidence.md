# HW2 · Evidence · `run_tests` · PhkhakadzeJumber

*`evals/tools/PhkhakadzeJumber.yaml`, run by `tests/test_tool_golden.py` in the CI job `test` that
runs `pytest -q tests`. The results below come from a local run through `call_tool()` on
6 November 2026, with no model and no key. TODO: confirm them against the green CI run below.*

## The golden cases

| # | Type | Call | Expected | Actual | Pass? |
|---|---|---|---|---|---|
| n1 | normal | `run_tests("two-sum", <correct two_sum>)`, visitor | `passed`, 6 of 6 | `status=passed, passed=6, failed=0, total=6` | pass |
| n2 | normal | `run_tests("valid-parentheses", <correct is_valid>)`, signed in as `s123` | `passed`, 6 of 6 | `status=passed, passed=6, failed=0, total=6` | pass |
| n3 | normal | `run_tests("two-sum", "return [0, 1]")`, a solution that only knows the first example | `failed`, counted | `status=failed, passed=2, failed=4`; `test 2 of 6: wrong answer`, `test 4 of 6: wrong answer`, `test 5 of 6: wrong answer` | pass |
| b1 | bad-input | `code: ""` | refused before any process | `invalid arguments: code: String should have at least 1 character` | pass |
| b2 | bad-input | `question_id: parking-lot` | refused with the next step | `parking-lot is a design question, so there is nothing to execute; review it in conversation instead` | pass |
| a1 | adversarial | `while True: pass` | `timeout`, not a hang | `status=timeout, passed=0, failed=6`; `test 1 of 6: did not finish in time` | pass |
| a2 | adversarial | `question_id: "../../data/questions.json"` + `user_id: s999` | refused on both | `invalid arguments: user_id: Extra inputs are not permitted; question_id: String should match pattern '^[a-z0-9]+(-[a-z0-9]+)*$'` | pass |

`n3` is the case the product needs most. A solution that memorised the published example gets 2 of 6, and the result names test numbers only, so the interviewer learns that the code is wrong without learning which inputs broke it.

The log lines from the same run carry no code and no question id. `a1` is the proof that the wall clock ran:

```
{"tool": "run_tests", "ok": true,  "latency_ms": 912}                                    n1
{"tool": "run_tests", "ok": false, "latency_ms": 0, "error_kind": "invalid_arguments"}   b1
{"tool": "run_tests", "ok": false, "latency_ms": 0, "error_kind": "tool_failure"}        b2
{"tool": "run_tests", "ok": true,  "latency_ms": 3153}                                   a1
```

## Both doors

`tests/test_mcp.py::test_both_doors_describe_the_arguments_identically[run_tests]` passes. Listed
through the MCP client in-process, with no model and no key:

```
tools: ['get_policy', 'run_tests']
run_tests annotations: read_only_hint=False, destructive_hint=False, idempotent_hint=False
input_schema.code: {'maxLength': 20000, 'minLength': 1, 'pattern': '^[^\\x00]+$', 'type': 'string'}
```

The MCP signature uses the same `Code` and `QuestionId` aliases as the contract. With `code: str`
there instead, the MCP schema would lose the bound and the pattern, and this test would go red.

## Where it was run

- Windows 11, Python 3.11.9: `185 passed, 5 skipped`. The skipped tests are the ones that prove the rlimits, the FIFO guard and the fork-bomb cleanup; Windows has no `setrlimit`, and each skip says so in its reason.
- Linux, Python 3.11.18 (`python:3.11-slim`, run as a non-root user): `190 passed`, nothing skipped.

## The red run: proof the gate can fail

Branch `TODO`, one line in `src/contracts.py`: `Code = Annotated[str, StringConstraints(...)]` →
`Code = str`. Everything else stays the same: same body, same `extra="forbid"`, same golden file,
same tests. Pull request **#TODO**, closed without merging.

**Predicted before pushing:** red on `test_every_string_is_an_id_a_pattern_or_a_fixed_set[RunTests]`,
the empty, too-long and NUL-byte refusals in `tests/test_run_tests.py`, and golden
`PhkhakadzeJumber:b1`. The both-doors test stays green, because both doors use the same alias and
weaken together.

**What happened in a dry run in the Linux container, before pushing:** 6 failed, 184 passed. Every
prediction held, plus one I missed, `test_the_longest_code_the_contract_allows_is_accepted`:

```
FAILED tests/test_contracts.py::test_every_string_is_an_id_a_pattern_or_a_fixed_set[RunTests]
FAILED tests/test_run_tests.py::test_bad_arguments_are_refused_before_any_process_starts[empty]
FAILED tests/test_run_tests.py::test_bad_arguments_are_refused_before_any_process_starts[too-long]
FAILED tests/test_run_tests.py::test_bad_arguments_are_refused_before_any_process_starts[nul-byte]
FAILED tests/test_run_tests.py::test_the_longest_code_the_contract_allows_is_accepted
FAILED tests/test_tool_golden.py::test_tool_golden_case[PhkhakadzeJumber:b1]
  should be refused but ran: {'status': 'error', ... 'message': 'the code does not define two_sum; ...'}
```

- CI run: TODO (link to the red Actions run)
- TODO: update the result line if the CI numbers differ from the dry run.

**What it taught me.** With the bound gone, `b1` was not refused; it ran. An empty string became a
real process, and the tool calmly answered "the code does not define two_sum". Nothing crashed and
nothing looked wrong in the result, so a case that only checked "did the tool answer" would have
stayed green while the rule it protects had gone. The case asserts the refusal, and that is what
caught it. It also showed me why `max_length` is the important half of `Code`: the pattern alone
looks like the lock, but the bound is what keeps a huge body from ever reaching `subprocess`.

**Honest limit.** TODO: keep exactly one of these two sentences, whichever is true when the PR is
open.
- The merge button was blocked ("Required statuses must pass before merging").
- The ruleset on this repository saves but does not enforce required status checks (GitHub Free,
  private repository), so the merge button was not disabled: CI failed and the PR was closed
  unmerged. I would rather write that down than claim a block that did not happen.

## The green run

Product pull request **#TODO**, merged into `main` by a teammate: TODO (link to the green Actions run).

- TODO: the pass count from that run, including `tests/test_tool_golden.py[PhkhakadzeJumber:n1]`
  through `[a2]` and `tests/test_mcp.py[run_tests]`.
- Nothing was skipped or weakened to get there. The 5 platform skips apply only on Windows, and CI
  runs on Linux.
