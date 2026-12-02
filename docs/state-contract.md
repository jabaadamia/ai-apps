# MockMate · State Contract

One row per thing MockMate remembers across turns. If it is not in this table, MockMate does not store it. MockMate keeps **no memory across sessions**: the plan for a store, practice preferences and "Forget me" (`docs/decisions/0009-what-mockmate-remembers.md`) was dropped in `docs/decisions/0012-no-memory-across-sessions.md`.

| What we remember | Why the product needs it | Scope: who can read it | Lifetime | Written when | Deleted by | Where it lives |
|---|---|---|---|---|---|---|
| **The session**: its ordered `question_ids`, position, `time_budget_minutes`, `ended_at`, hints used, and every turn (mode, candidate answer, code snapshot, question id, step type, guarded interviewer reply or served hint, timestamp) | so the interviewer knows what was asked, what was answered and which hint rung is next, so the candidate can review the transcript (`GET /api/v1/sessions/{id}/transcript`), and so the report (AC3) can grade the whole session | this session only, keyed by the session id the server created (`POST /api/v1/sessions`, a random UUID). The model never chooses a session | 24 hours after the last turn (`MOCKMATE_SESSION_TTL_HOURS`) when `DATABASE_URL` is set; until process restart when in-memory | every turn, automatically, by the server (never by the model), once the turn has finished | TTL expiry (`expire()` at startup + `expires_at > now` filter on every read) or `store.delete(session_id)` hard-delete (`ON DELETE CASCADE`) | `PostgresSessionStore` (Neon PostgreSQL, `src/db/postgres.py`) when `DATABASE_URL` is set; `InMemorySessionStore` in keyless dev/CI (`docs/decisions/0013-neon-postgres-store-and-telemetry.md`) |

## What we never store

- **Anything about a person beyond their session.** No preferences, no history, no profile, and no tool that writes one.
- **The raw user id.** There is no sign-in, and no row or log line carries an id.
- **Audio.** A voice clip is transcribed in memory inside the request and discarded; only the accepted transcript becomes a turn's answer.
- **Anything the model inferred about the person.** No extraction runs after a turn.
- **Another session's turns in anyone's prompt.** A prompt is built from this session only (`tests/test_stream_turn.py::test_another_sessions_turns_never_reach_the_prompt`).
- **The reference solution, the hint ladder or the hidden tests in the session.** They stay in `data/questions.json` on the server. A turn stores the candidate's words and code, never ours.
- **Message text in the logs.** `logs/usage.jsonl` / `usage_logs` carries model, tokens, cost, latency and, for a stream, `ttft_ms`. `logs/tools.jsonl` / `tool_logs` carries the tool name, ok, latency and error kind. Neither carries an answer, a snapshot, an argument or an id.

## Streaming adds no state

Typed replies stream sentence by sentence (`docs/decisions/0008-stream-sentences-after-the-guard.md`). A stream writes nothing new: the turn is stored once, after the stream ends, exactly as a non-streamed turn is, and a stream that fails records nothing. The only new field is `ttft_ms` in the usage log line.

## What changes the contract

Any new row in this table needs a decision record in `docs/decisions/` and tests for its scope, its lifetime and its deletion. Persisting sessions (Neon Postgres is planned behind the same `SessionStore` interface) is such a change: it adds a lifetime and a delete path to the row above.
