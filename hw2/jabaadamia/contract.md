# HW2 · Tool contract · `get_policy` · jabaadamia

*Code on `main`: `src/contracts.py` (`PolicyTopic`, `GetPolicy`), `src/tools.py` (`POLICY_DOCS`,
`get_policy`, the registry entry), `src/schemas/policy.py` (`PolicyOut`), `src/mcp_server.py`
(`get_policy`), `evals/tools/jabaadamia.yaml`. Product pull request: #17.*

**In one sentence, for the model:** Read one of MockMate's own policy documents and return its text with the file it came from, so a policy answer can cite a real document. Reads only.

| | |
|---|---|
| **Effect** | reads |
| **Undo** | nothing to undo: no state changes on our side |
| **Idempotent?** | yes. The same topic returns the same text and the same source |
| **Offered to** | everyone, visitors included. Reading our own policy needs no identity, so offering it widely costs nothing |
| **Identity from** | not needed. The tool takes no caller, and no contract in this repository can declare one |
| **Touches** | six files under `data/corpus/`, read only: `rubric/rubric.md`, `policy/hints.md`, `policy/practice-only.md`, `policy/session-flow.md`, `bank/coding.md`, `bank/oop-design.md`. No other file, no network, no write |
| **Must never** | accept a path or a file name as `topic`, read outside `data/corpus/`, or return a `source` the model chose |

**Inputs**

| Argument | Type | Constraint | Description the model reads |
|---|---|---|---|
| `topic` | string | one of `rubric`, `hint-policy`, `practice-only`, `session-flow`, `coding-bank`, `oop-design-bank`; unknown fields refused | Which policy document to read. |

**Result.** `PolicyOut`: `topic` (string, the value that was asked for), `source` (string, the document's path inside the repo, e.g. `data/corpus/rubric/rubric.md`), `text` (string, the document's full Markdown, 486 to 1,080 characters). No internal id, no timestamp, no caller.

**Expected failures**

| When | Message the model reads |
|---|---|
| a topic that is not one of the six, including a path | `invalid arguments: topic: Input should be 'rubric', 'hint-policy', 'practice-only', 'session-flow', 'coding-bank' or 'oop-design-bank'` — raised before the body runs, and it lists the six that exist |
| any extra field, such as `user_id` | `invalid arguments: user_id: Extra inputs are not permitted` |
| a document missing from the checkout | `the rubric policy document is missing. Tell the user and offer another topic` — no path, no traceback |

**Tests and golden cases**

| Case | Expect | Where |
|---|---|---|
| a valid call, each of the six topics | runs; `source` is a real file under `data/corpus/` and `text` is its contents | `tests/test_policy.py`; golden cases `n1`, `n2`, `n3` |
| the six topics and the six files agree | every enum value is a key in `POLICY_DOCS` and every path is a file | `tests/test_policy.py` |
| invalid arguments (`pricing`, a file name, a path, empty) | refused before the body runs | `tests/test_policy.py`; golden case `b1` |
| identity in the arguments | refused | `tests/test_tools.py` (every contract), golden case `a1` |
| not offered to this caller | refused, nothing runs | `tests/test_act.py` |
| adversarial: `../../data/questions.json` as `topic`, plus `user_id: s999` | refused on the fixed set and on the extra field | `tests/test_policy.py`; golden case `a1` |
| the MCP door | same schema, same body, same refusal text as the function-calling door | `tests/test_mcp.py` |

**Why a tool and not the whole corpus in the prompt.** The corpus is small — 4,094 characters,
about 1,000 tokens across six documents — so size is not the argument. **Provenance is.** AC7
refuses a citation that does not match a corpus document, and text that arrives in a prompt has no
identity: the model writes the file name from memory and can produce
`data/corpus/hint-policy.md`, which is not a file. A tool returns `source` as a value the server
produced, so a citation is one of six real paths or it is refused. This is also the switch trigger
written into `docs/decisions/0003-long-context-over-rag.md` ("a requirement to cite one specific
document"), fired deliberately in `docs/decisions/0005-policy-tool-over-whole-corpus.md`.

**Where the five cases live.** `evals/tools/jabaadamia.yaml`, run in CI by
`tests/test_tool_golden.py` as part of the job that already runs `tests/`, with no model and no
key. Results and the CI links are in `evidence.md`.

**Log line.** `logs/tools.jsonl` gets one line per call: `ts` (Asia/Tbilisi), `tool`, `ok`,
`latency_ms`, and `error_kind` on a refusal (`not_offered`, `invalid_arguments`, `tool_failure`,
`internal`, `malformed`). It deliberately leaves out the caller and the topic: which policy a
person read is not kept.
