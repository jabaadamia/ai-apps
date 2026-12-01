# 0009 · What MockMate remembers: the session for 24 hours, preferences only when asked, and forgetting deletes rows

**Date:** Week 9 · **Decided by:** proposed in the Week 6 docs pull request; the team approves on review

**Status:** superseded by `0012-no-memory-across-sessions.md`. Not built: MockMate keeps no memory across sessions. Kept as the design to start from if the product ever needs to remember a person.

**Context.** The session lives in a Python dict (`InMemorySessionStore`): it disappears on every restart, it never expires, and nobody can delete it. Lab 6 asks for one thing the product remembers across turns, with its scope, lifetime and deletion written down (`docs/state-contract.md`), enforced in code and proven by tests. MockMate needs two kinds of state. The session is the conversation itself: the interviewer cannot run a turn or write a report without it. A practice preference is about the person: what they want to practise next time. The second kind is where products go wrong, by learning silently from every turn.

**Decision.**
- **The session** (questions, position, hints used, every turn's answer and code snapshot) moves to SQLite (`memory.db`, standard library, no new dependency), keyed by the server-created session id. It is written by the server on every turn and expires **24 hours after the last turn**. `SessionStore` stays the interface, so the turn code does not change shape.
- **Practice preferences** (focus topics from the bank's own topic list, at most 5; difficulty; round type) are stored **only when the candidate asks**. The model is offered `remember_preference`, a Week 5 tool: signed-in callers only, a contract with `extra="forbid"` and enum values only, identity from the request (`X-User-Id`, hashed), never an argument. The reply to a write names what was stored and how to delete it. Preferences expire **180 days after they were last stated**, and stating them again refreshes the clock.
- **Forgetting is deterministic code.** `DELETE /me/memory` deletes every row for this session and this candidate and returns the counts. There is no forget tool. `GET /me/memory` shows what is held. Rows are deleted, never flagged.
- **Every read filters by key and expiry**; `memory.expire()` runs at startup. The clock can be pinned (`MOCKMATE_NOW`) so the lifetime tests do not sleep.

**Alternatives.**
- **Keep the in-memory dict.** Rejected: no lifetime, no deletion path, lost on restart, and nothing for the contract to point at.
- **Learn preferences automatically** (an extraction after every turn: "they struggled with graphs, store graphs"). Rejected: the candidate never agreed to it and cannot audit it, every turn becomes a write and a cost, and a pasted prompt could make the model "remember" instructions. This is the failure `Lab-6/resources/memory-governance.md` warns about.
- **Free-text preferences** ("remember: focus on testing"). Rejected for now: free text is a prompt-injection path into every later session's prompt. Enum values from the bank cannot carry instructions. A free-text note can be a new row later, with its own decision record.
- **A `forget` tool.** Rejected: deletion must work when the model is down, over budget or misreads the request. A button and an endpoint always work.
- **Longer session lifetime** (for example 30 days of history). Rejected for now: a session is about 30 minutes, and the report is produced in the same sitting. 24 hours covers a break and a late report without keeping a month of someone's answers.

**Consequences.**
- The product remembers less than it could. A candidate who never says "remember" gets no personalisation; the page tells them the phrase.
- Until real sign-in, identity is a stand-in header (`X-User-Id`), and the page must say so. A visitor without it gets a session but no preferences.
- The session id is the only key to a session's rows, so it must stay unguessable (UUID4) and must never appear in a log line.
- The report (AC3) reads turns from the store, so a report requested after 24 hours finds nothing and says so with a 404.
- Backups would need the same deletion applied; MockMate keeps none, and that is written here rather than forgotten.
- Tests in `tests/test_memory.py`: scope (stored as A, read as B: empty, and not in B's prompt), lifetime (pin the clock, move it past 24 hours or 180 days, read: gone; `expire()` removes it), deletion (counts returned, reads empty, no rows left in the file), and a visitor cannot write a preference even by asking.
