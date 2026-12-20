# MockMate · State Contract

One row per thing MockMate remembers. If it is not in this table, MockMate does not store it. An optional account (AC11) holds only what sign-in needs; MockMate keeps **no memory across sessions** of what a person practised: the plan for a store, practice preferences and "Forget me" (`docs/decisions/0009-what-mockmate-remembers.md`) was dropped in `docs/decisions/0012-no-memory-across-sessions.md`.

| What we remember | Why the product needs it | Scope: who can read it | Lifetime | Written when | Deleted by | Where it lives |
|---|---|---|---|---|---|---|
| **The session**: its ordered `question_ids`, position, `time_budget_minutes`, `ended_at`, hints used, and every turn (mode, candidate answer, code snapshot, question id, step type, guarded interviewer reply or served hint, timestamp) | so the interviewer knows what was asked, what was answered and which hint rung is next, so the candidate can review the transcript (`GET /api/v1/sessions/{id}/transcript`), and so the report (AC3) can grade the whole session | this session only, keyed by the session id the server created (`POST /api/v1/sessions`, a random UUID). The model never chooses a session | 24 hours after the last turn (`MOCKMATE_SESSION_TTL_HOURS`) when `DATABASE_URL` is set; until process restart when in-memory | every turn, automatically, by the server (never by the model), once the turn has finished | TTL expiry (`expire()` at startup + `expires_at > now` filter on every read) or `DELETE /api/v1/sessions/{id}` (`store.delete(session_id)`, `ON DELETE CASCADE`) | `PostgresSessionStore` (Neon PostgreSQL, `src/db/postgres.py`) when `DATABASE_URL` is set; `InMemorySessionStore` in keyless dev/CI (`docs/decisions/0013-neon-postgres-store-and-telemetry.md`) |
| **An account** (AC11): name, email (lowercased) and the password's salted scrypt hash, never the password | so a person can sign in again; nothing about their practice is attached to it | the signed-in person only, through `GET /api/v1/auth/me`; no endpoint lists or reads other accounts | until the person deletes it | when the person registers (`POST /api/v1/auth/register`) | the person, from the Account menu → **Delete account**: `DELETE /api/v1/auth/me` with the sign-in cookie **and** the password typed again (a wrong one is a 401 and deletes nothing). It removes the `users` row, and every sign-in session of it goes too (`ON DELETE CASCADE`), so the cookie stops working everywhere; no model is involved (`src/services/auth.py::delete_account`) | `users` table (Postgres) when `DATABASE_URL` is set; `InMemoryUserStore` in keyless dev/CI |
| **A sign-in session** (AC11): the SHA-256 of the cookie token, the account it belongs to, and its expiry | so the person stays signed in between requests | only the browser holding the httpOnly cookie | 7 days (`MOCKMATE_AUTH_SESSION_DAYS`); expired rows are refused on every read and deleted at startup | at each sign-in (registering does not sign in) | signing out (`POST /api/v1/auth/logout`) deletes the row; expiry; deleting the account cascades | `auth_sessions` table (Postgres) when `DATABASE_URL` is set; in memory otherwise |
| **The guest session cap** (#80): one row per guest session started, holding an HMAC of the visitor's IP (never the IP) and the time | so a guest gets 1 session per 24 hours even after the API restarts (Cloud Run stops an idle API) | nobody: no endpoint reads it; only the limiter counts rows | 24 hours (`MOCKMATE_GUEST_SESSION_WINDOW_S`); older rows are deleted on the next guest visit from the same address and at every startup | when a guest starts a session (`POST /api/v1/sessions` without a sign-in) | expiry only: it is not linked to any account or session | `rate_limit_hits` table (Postgres) when `DATABASE_URL` is set; in memory otherwise |

## What we never store

- **Anything about a person beyond their session.** No preferences, no history, no profile, and no tool that writes one.
- **A password or a sign-in token in the clear.** Only the scrypt hash of the password and the SHA-256 of the token are stored.
- **User ids, emails or passwords in the logs.** No log line or telemetry row carries them, and no session is tied to an account yet.
- **Audio.** A voice clip is transcribed in memory inside the request and discarded; only the accepted transcript becomes a turn's answer.
- **Anything the model inferred about the person.** No extraction runs after a turn.
- **Another session's turns in anyone's prompt.** A prompt is built from this session only (`tests/test_stream_turn.py::test_another_sessions_turns_never_reach_the_prompt`).
- **The reference solution, the hint ladder or the hidden tests in the session.** They stay in `data/questions.json` on the server. A turn stores the candidate's words and code, never ours.
- **Message text in the logs.** `logs/usage.jsonl` / `usage_logs` carries model, tokens, cost, latency and, for a stream, `ttft_ms`. `logs/tools.jsonl` / `tool_logs` carries the tool name, ok, latency and error kind. Neither carries an answer, a snapshot, an argument or an id.

## Streaming adds no state

Typed replies stream sentence by sentence (`docs/decisions/0008-stream-sentences-after-the-guard.md`). A stream writes nothing new: the turn is stored once, after the stream ends, exactly as a non-streamed turn is, and a stream that fails records nothing. The only new field is `ttft_ms` in the usage log line.

## What changes the contract

Any new row in this table needs a decision record in `docs/decisions/` and tests for its scope, its lifetime and its deletion. Persisting sessions (Neon Postgres is planned behind the same `SessionStore` interface) is such a change: it adds a lifetime and a delete path to the row above.
