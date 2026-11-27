# HW2 · Tool contract · `find_questions` · mr-irrational

*Code on `main`: `src/contracts.py` (`QuestionKind`, `Difficulty`, `QuestionTopic`,
`QuestionLimit`, `FindQuestions`), `src/tools.py` (`find_questions`, the registry entry),
`src/schemas/questions.py` (`FindQuestionsOut`), `src/mcp_server.py` (`find_questions`),
`evals/tools/mr-irrational.yaml`, `tests/test_find_questions.py`, decision
`docs/decisions/0010-question-bank-search.md`. Product pull request: #29.*

**In one sentence, for the model:** Search the question bank by kind, difficulty and topic, for example to pick a question that fits the time left. Returns matching questions as the candidate would see them, in bank order, and how many matched. Reads only; it does not add anything to the session.

| | |
|---|---|
| **Effect** | reads |
| **Undo** | nothing to undo: no session, bank or log content changes |
| **Idempotent?** | yes. The same filters return the same questions in the same order, until the bank file changes |
| **Offered to** | everyone, visitors included. The result is what any session already shows a candidate |
| **Identity from** | not needed. The tool takes no caller and no session, and no contract in this repository can declare one |
| **Touches** | `data/questions.json`, read only, through `load_bank()`. No path built from an argument, no other file, no network, no model |
| **Must never** | return `hints`, `tests`, `entry` or `reference_solution`; accept a filter value the bank does not use; return more than 5 questions; add a question to a session |

**Inputs**

| Argument | Type | Constraint | Description the model reads |
|---|---|---|---|
| `kind` | string or null | `coding`, `oop-design` | coding or oop-design; leave out for both. |
| `difficulty` | string or null | `easy`, `medium`, `hard` | easy, medium or hard; leave out for any. |
| `topic` | string or null | `arrays`, `hash-map`, `oop`, `stack`, `strings`, `system-design` | One topic the question must cover; leave out for any. |
| `limit` | integer | 1 to 5, default 3 | How many questions to return, 1 to 5. |

Unknown fields are refused (`extra="forbid"`, inherited from `Contract`). Each enum equals the
values the bank uses, which is tested in both directions.

**Result.** `FindQuestionsOut`: `total` (every match, counted before `limit` cuts) and `questions`
(at most `limit`, in bank order), each one `QuestionOut` unchanged, the projection a session shows
the candidate. An empty match is `ok` with `total: 0` and an empty list.

**Expected failures.** All come from the contract, before the bank is read.

| When | Message the model reads |
|---|---|
| a value outside an enum, including injected text in `topic` | `invalid arguments: topic: Input should be 'arrays', 'hash-map', 'oop', 'stack', 'strings' or 'system-design'` |
| `limit` outside 1 to 5 | `invalid arguments: limit: Input should be less than or equal to 5` |
| any extra field, such as `user_id` or `include_hints` | `invalid arguments: include_hints: Extra inputs are not permitted` |

**Tests and golden cases**

| Case | Expect | Where |
|---|---|---|
| filters alone and combined, bank order | the matching ids and `total` | `tests/test_find_questions.py`; golden `n1`, `n2` |
| `total` counted before `limit` | `limit: 1` still reports every match | golden `n3` |
| no match | `ok`, empty list | `tests/test_find_questions.py` |
| bound and enum violations | refused; the body never runs | `tests/test_find_questions.py`; golden `b1` |
| adversarial: injected `topic` + `include_hints` + `user_id` | refused on all three | golden `a1` |
| no private field or text leaks, 84 filter combinations | none | `tests/test_find_questions.py` |
| the MCP door | same schema, same body, same result | `tests/test_mcp.py`, `tests/test_find_questions.py` |

**Why a tool and not more context.** A session's questions are fixed at start, and only the
current one reaches the prompt. Only the interviewer knows, mid-session, that the candidate
finished early and needs "something harder for the last 15 minutes". Pasting the bank into every
turn costs tokens on every call and widens what the guard has to filter; the tool sends a bounded,
projected slice only when asked. It is the read half: moving to the chosen question is a separate
session tool (`0007`, `0010`).

**Log line.** `logs/tools.jsonl`: `ts` (Asia/Tbilisi), `tool`, `ok`, `latency_ms`, and `error_kind`
on a refusal. No caller, no filter values, no question ids.
