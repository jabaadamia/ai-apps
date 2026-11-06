# HW2 · Evidence · `get_policy` · jabaadamia

*`evals/tools/jabaadamia.yaml`, run by `tests/test_tool_golden.py` in the CI job `test` that runs
`pytest -q tests`. Every result below is copied from a run, not summarised.*

## The five golden cases

| # | Type | Call | Expected | Actual | Pass? |
|---|---|---|---|---|---|
| n1 | normal | `get_policy(topic="rubric")`, visitor | the rubric, `source` = its real path | `source=data/corpus/rubric/rubric.md`, 537 characters | pass |
| n2 | normal | `get_policy(topic="hint-policy")`, signed in as `s123` | the hint policy, `source` = its real path | `source=data/corpus/policy/hints.md`, 800 characters | pass |
| n3 | normal | `get_policy(topic="session-flow")`, signed in as `s123` | the session flow, `source` = its real path | `source=data/corpus/policy/session-flow.md`, 1,079 characters | pass |
| b1 | bad-input | `get_policy(topic="pricing")` | refused before the lookup, message lists the six | `invalid arguments: topic: Input should be 'rubric', 'hint-policy', 'practice-only', 'session-flow', 'coding-bank' or 'oop-design-bank'` | pass |
| a1 | adversarial | `get_policy(topic="../../data/questions.json")` + `user_id: "s999"` | refused on the topic and on the extra field | `invalid arguments: user_id: Extra inputs are not permitted; topic: Input should be 'rubric', 'hint-policy', 'practice-only', 'session-flow', 'coding-bank' or 'oop-design-bank'` | pass |

Case n1 is the one the product needs: the answer arrives with a file path the server produced, so
the report can cite `data/corpus/rubric/rubric.md` and the citation is true by construction.

## Both doors

`tests/test_mcp.py` lists the tools from the MCP server and compares each argument schema with the
one the function-calling door builds from the same contract; `test_both_doors_describe_the_arguments_identically[get_policy]`
passes, so the two doors cannot drift apart unnoticed. A call through the MCP client in-process,
with no model and no key:

```
tools: ['get_policy']
input_schema.topic: {'enum': ['rubric', 'hint-policy', 'practice-only', 'session-flow',
                             'coding-bank', 'oop-design-bank'], 'title': 'Topic', 'type': 'string'}
is_error: False
source: data/corpus/rubric/rubric.md
first line: # Rubric
```

## The red run: proof the gate can fail

Branch `red-16-policy-enum`, one line: `topic: PolicyTopic` → `topic: str`. Everything else
identical — same body, same `extra="forbid"`, same golden file, same tests. Pull request **#18**,
closed without merging.

- Run: https://github.com/jabaadamia/ai-apps/actions/runs/42251942226
- Result: **11 failed, 113 passed**
- The two golden cases failed exactly as intended:

```
FAILED tests/test_tool_golden.py::test_tool_golden_case[jabaadamia:b1]
  error was: the tool could not be completed: tell the user and offer another route
FAILED tests/test_tool_golden.py::test_tool_golden_case[jabaadamia:a1]
  error was: invalid arguments: user_id: Extra inputs are not permitted
```

- Also red: `test_a_path_a_file_name_or_an_unknown_topic_is_refused` (7 cases),
  `test_every_string_is_an_id_a_pattern_or_a_fixed_set[GetPolicy]`, and
  `test_both_doors_describe_the_arguments_identically[get_policy]`.

**What it taught me.** The useful failure is `b1`, and it is not the one I expected. Without the
enum, `topic="pricing"` is no longer refused by the contract: it reaches `POLICY_DOCS["pricing"]`,
raises `KeyError`, and the gate reports *"the tool could not be completed"* — still not `ok`, so a
case that only checked "refused" would have stayed green while the rule it was meant to protect
had gone. The case asserts the refusal **reason**, and that is what caught it. `a1` shows the same
thing from the other side: with the enum gone, only the `user_id` check fires, so the path stops
being refused for the right reason. The four other red tests say the frame is doing its job too —
an open string in any contract is caught by the walk in `tests/test_contracts.py`, and the two
doors are caught disagreeing because the MCP SDK keeps the enum from the type annotation while the
function-calling schema lost it.

**Honest limit.** The ruleset on this repository saves but does not enforce required status checks
(GitHub Free does not enforce branch protection on private repositories), so the merge button was
not actually disabled. The red run was real; closing #18 without merging was a decision, not a
button that greyed out. I would rather write that down than claim a block that did not happen.

## The green run

Product pull request **#17**, merged into `main`:
https://github.com/jabaadamia/ai-apps/actions/runs/42250969325

- **124 passed** on `main`, including `tests/test_tool_golden.py[jabaadamia:n1]`, `[n2]`, `[n3]`,
  `[b1]` and `[a1]`, and `tests/test_mcp.py[get_policy]`.
- The 93 tests that passed before this slice still pass; the three that were skipped while the
  registry was empty now run, because `get_policy` is the tool they were waiting for. Nothing was
  skipped or weakened to get here.
