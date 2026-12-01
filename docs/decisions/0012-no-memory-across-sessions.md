# 0012 · No memory across sessions: AC10's store, preferences and "Forget me" are dropped

**Date:** Week 13 · **Decided by:** PhkhakadzeJumber, on the streaming pull request; the team approves on review · **Supersedes:** `0009-what-mockmate-remembers.md`

**Context.** `0009` planned two kinds of state for Lab 6: the session in a SQLite file for 24 hours, and practice preferences a signed-in candidate asks MockMate to remember, with `GET` and `DELETE /me/memory` to see and forget them. The code was written in PR #32 together with streaming (AC9), and the two did not belong in one pull request. A mock interview is one sitting of about 30 minutes, and the report is produced in the same sitting, so nothing the product does today needs to outlive the session. Persisting sessions is a deployment question (Neon Postgres is planned behind the same `SessionStore` interface, `.env.example`), not a Week 6 one.

**Decision.** MockMate keeps no memory across sessions. PR #32 was closed; streaming was re-done on its own (AC9). There is no SQLite store, no `remember_preference` tool, no `X-User-Id` header and no `/me/memory` endpoint. The session stays where it was: `InMemorySessionStore`, in the server process, keyed by a random session id the server created, until the process restarts. AC10 keeps only the rule that still holds and is tested: one session's turns never reach another session's prompt.

**Alternatives.**
- **Build `0009` as planned.** Rejected for now: a store, a preference tool, a header stand-in for sign-in and two endpoints, for a feature no acceptance test of the interview needs. Each is more code to keep safe (a free-text path into later prompts, a raw id to hash, rows to expire).
- **Keep preferences, drop the store.** Rejected: a preference that disappears on restart is not a preference, and it still needs sign-in to know whose it is.
- **Leave the docs as they were.** Rejected: the spec described `memory.db` and `/me/memory` in the present tense, and neither exists.

**Consequences.**
- `docs/state-contract.md` has one row, the session, and says honestly that it lives until restart and has no per-person delete path, because nothing about a person outlives it.
- The `AGENTS.md` lines from Week 6 stay: never store a raw user id, a recording or anything the person did not state; never add a memory write the user did not ask for. They now guard against memory coming back unannounced.
- Watch: if the product later needs to remember a person (sign-in, history, preferences), it starts from `0009`, which is kept as the design, with a new decision record and the scope, lifetime and deletion tests it lists.
