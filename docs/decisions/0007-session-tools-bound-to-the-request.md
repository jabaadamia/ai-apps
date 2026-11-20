# 0007 · The turn's two session tools are built for the request, not registered for every door

**Date:** Week 9 · **Decided by:** the team's turn slice; implemented in `src/services/interview.py`

**Context.** AC2 needs `POST /api/v1/sessions/{id}/turn`, and `0002-system-design.md` fixes how the interviewer decides what happens next: through tool calls (`give_hint`, `advance_question`, `end_interview`), with the server validating each call against policy. The Lab 5 frame (`src/tools.py`, `src/act.py`) already runs model tool calls through three gates and one log line, and it assumes one registry that both doors expose: the function-calling door and the MCP door. That assumption breaks for the turn. Moving a question on or serving a hint changes **one live session**, and a session is a resource the request owns. If these tools joined the registry they would also have to be served over MCP, where a host has no session; the only way to make them work there would be a `session_id` argument, which lets the model name the session it acts on. `AGENTS.md` is explicit: identity and ownership come from the request, never the model. `src/contracts.py` allows `session_id` only because it names a resource the caller owns, not because the model should choose one.

**Decision.** `give_hint` and `advance_question` are model tools, but they are **not** in `src/tools.TOOLS` and **not** registered in `src/mcp_server.py`. `src/services/interview.py` builds them for one turn, closes them over the session the request opened, and hands them to `act()` through a `tools` argument. The turn offers the registry's visitor tools (`get_policy`, `run_tests`) plus these two, so a tool added to the registry later joins turns without an edit here. The server keeps every rule in code:

- a blank answer never advances, even when the model asks (`advance_question` refuses);
- the hint ladder is served in order and never past its last rung (`give_hint` refuses);
- one state change per turn: a hint and an advance cannot both happen;
- the move is applied only after the loop returns, so a failed model call records nothing;
- a reply is filtered in code against the reference solution and the unserved rungs before it leaves (`src/services/guard.py`).

**Alternatives.**
- **Register the tools with a `session_id` argument.** Rejected: it puts the choice of session in the model's hands, exposes session mutation to every MCP host, and makes the two doors disagree about what a caller may do. The registry stays what both doors share, which is also what `tests/test_mcp.py` asserts.
- **Ask the model for a structured decision (`reply | hint | advance`) instead of tools.** Rejected: it duplicates the gates, the contract validation and the log line that the tool frame already provides, and `0002` already chose tool calls as the mechanism.
- **Let the model write the hint.** Rejected: hints are curated data with a cap; a written hint is a leak with extra steps.
- **Advance deterministically whenever an answer is non-empty.** Rejected: thinking aloud, a clarifying question and an approval-seeking answer are non-empty and must not consume a question. Judging that is the interviewer's job; enforcing it is the server's.

**Consequences.**
- `tests/test_mcp.py`'s parity check is untouched: the registry still equals what the MCP door exposes.
- `docs/tool-contracts.md` documents these two under their own heading, and the rule for the registry stays true.
- The turn's tool calls write the same `logs/tools.jsonl` line as every other call: tool name, ok, latency, error kind. No session id, no answer text.
- `end_interview` is not in this slice. Ending early belongs with the report (AC3), which needs a terminal status and a report shape; `complete` is already derived from the question index.
- `turn_id` (idempotent retries) and `409` on a concurrent turn stay in `0002`'s final target and are additive to the request shape; nothing here has to be rewritten to add them.
- `request_hint`, listed in `docs/tool-contracts.md` as a planned HW2 tool, describes the same capability as `give_hint`. The team should reconcile the two before that PR; the turn needs the server to pick the rung, so `give_hint` is the shape that survived.
