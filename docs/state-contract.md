# MockMate · State Contract

One row per thing MockMate remembers across turns. If it is not in this table, MockMate does not store it. `src/memory.py` is the code version of this table and the two must agree. This contract is written before the code (Lab 6, Part 1): the memory slice adds `src/memory.py` with `tests/test_memory.py`, which proves the scope, lifetime and deletion columns, and the streaming slice adds `tests/test_stream_turn.py`, which proves no other session's or person's rows reach a prompt.

| What we remember | Why the product needs it | Scope: who can read it | Lifetime | Written when | Deleted by | Where it lives |
|---|---|---|---|---|---|---|
| **The session**: its questions, position, hints used, and every turn (the answer, the code snapshot, the question it was for, the time) | so the interviewer knows what was asked, what was answered and which hint rung is next, and so the report (AC3) can grade the whole session | this session only, keyed by the session id the server created (`POST /api/v1/sessions`, a random UUID). The model never chooses a session | 24 hours after the last turn | every turn, automatically, by the server (never by the model) | expiry; or "Forget me" (`DELETE /me/memory` with `X-Session-Id`) | `memory.db` (SQLite), kind `turn` and `session`, key `session:<id>` |
| **Practice preferences**: focus topics (only topics that exist in `data/questions.json`, at most 5), preferred difficulty (`easy`, `medium`, `hard`), preferred round (`coding`, `oop-design`) | so a new session can draw questions the candidate asked to practise, when they pick none themselves | the signed-in candidate only, keyed by the hash of their id (`X-User-Id` until real sign-in) | 180 days after it was last stated; saying it again refreshes it | only when the candidate asks ("remember that I want to practise graphs"), through the `remember_preference` tool | "Forget me" (`DELETE /me/memory`). There is no forget tool | `memory.db`, kind `preference`, key `user:<hash>` |

Rules this table follows (from `Lab-6/templates/state-contract.md`):

- **Scope** is part of the key. Every read filters by key **and** by expiry, so a row past its lifetime is invisible before `expire()` removes it.
- **Lifetime** is enforced in code, not by a cleanup someone remembers to run: `memory.expire()` runs at startup, and the clock can be pinned for tests (`MOCKMATE_NOW`).
- **Written when.** Only the session row is written automatically. Anything about the person is written only when they ask, through a tool with a contract (Week 5), with identity from the request.
- **Deleted by** never needs the model. "Deleted" means rows removed, not a flag set.

## What we never store

- **The raw user id.** Rows, keys and log lines carry a 12-character hash, never the id.
- **Audio.** A voice clip is transcribed in memory inside the request and discarded; only the accepted transcript becomes a turn's answer. Nothing is written to disk; the voice slice ships with a test that says so.
- **Anything the model inferred about the person.** No extraction runs after a turn. A preference exists only because the candidate asked for it, and only as values from a fixed list: no free text, so a pasted paragraph cannot become a "preference" that is later put in a prompt.
- **Another session's turns or another person's preferences in anyone's prompt.** A prompt is built from this session's rows and this caller's rows only.
- **The reference solution, the hint ladder or the hidden tests in a memory row.** They stay in `data/questions.json` on the server. A turn stores the candidate's words and code, never ours.
- **Message text in the logs.** `logs/usage.jsonl` carries model, tokens, cost, latency and, for a stream, `ttft_ms`. `logs/tools.jsonl` carries the tool name, ok, latency and error kind. Neither carries an answer, a snapshot, an argument or an id.

## How a person sees and controls it

- **See it:** `GET /me/memory` returns the stored preferences and how many turns the server holds for this session, each with its lifetime.
- **After a write:** the reply names what was stored and how to delete it, for example: *"Saved: focus on graphs, medium difficulty. You can delete this any time from Memory, or with DELETE /me/memory."*
- **Forget me:** `DELETE /me/memory` deletes every row for this session and this candidate, immediately, without calling a model, and returns the counts: `{"turns": 8, "sessions": 1, "preferences": 1}`. The next `GET /me/memory` is empty.
- **Visitors** (no `X-User-Id`) are never offered `remember_preference`. Their session row still expires after 24 hours, and "Forget me" with `X-Session-Id` deletes it.

## Streaming adds no state

Typed replies stream sentence by sentence (`docs/decisions/0008-stream-sentences-after-the-guard.md`). A stream writes nothing new: the turn is stored once, after the stream ends, exactly as a non-streamed turn is. The only new field is `ttft_ms` in the usage log line.

## What changes the contract

Any new row in this table needs a decision record in `docs/decisions/` and tests in `tests/test_memory.py` for its scope, its lifetime and its deletion. The two rows above are decided in `docs/decisions/0009-what-mockmate-remembers.md`.
