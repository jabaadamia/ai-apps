# 0008 · The interviewer searches the bank with a read-only registry tool

**Date:** 2026-11-20 · **Decided by:** mr-irrational, in the `find_questions` slice; for team review in its pull request

**Context.** A session's questions are fixed when it starts: `POST /api/v1/sessions` takes an
optional `question_ids` list, and the turn only ever shows the model the current question. When a
candidate finishes early, nothing lets the interviewer pick another question that fits the time
left. The need is a judgment only the model can make mid-session ("something harder for the last
15 minutes"), and a fixed list chosen at the start cannot express it. The bank is server-held data,
absent from the prompt, and an MCP host asking what MockMate can practise has the same gap: there
is no route or tool that lists the bank. The OOP-design bank also held a single question, so a
search over it had nothing to choose between. Separately, `docs/tool-contracts.md` still listed
`request_hint` as a planned HW2 tool, and `0007` left its reconciliation with `give_hint` open.

**Decision.** Add `find_questions`, a registry tool that filters the bank by kind, difficulty and
topic (fixed enums equal to the bank's own values) with a limit of 1 to 5, and returns `total` plus
each match as `QuestionOut`, the projection a session already shows the candidate. It reads only,
is offered to everyone, and is served by both doors. Two design questions (`rate-limiter`, medium;
`booking-system`, hard) join the bank so a search has something to choose between. `request_hint`
is dropped: `give_hint` covers it, and this tool takes its place as the HW2 tool for mr-irrational.

This is the **read half** of adaptive re-planning. The write half (a session tool that appends the
chosen question and moves to it) is a separate slice and follows `0007`: it will be built per turn
and closed over the request's session, never a registry entry with a `session_id`.

**Alternatives.**
- **A `get_questions` tool that returns the next questions for the session.** Rejected: "what comes
  next in this session" is exactly what `advance_question` already decides, and a session-aware
  read would need the session, which a registry tool must not take (`0007`).
- **`get_question(id)`.** Rejected: there is no moment the model needs it. It already has the
  current question in the turn, and it cannot know an id it has never seen; a lookup by id without a
  search is a tool with no caller.
- **Paste the whole bank into every prompt.** Rejected: it spends tokens on every turn for a need
  that comes up near the end of a few sessions, and it widens the leak surface: the more question
  data sits in the prompt, the more `src/services/guard.py` has to filter, and a future field added
  to the bank would reach the model by default instead of by projection.
- **Let `POST /api/v1/sessions` draw more questions up front.** Rejected for this need: the app does
  not know at the start that the candidate will finish early.

**Consequences.**
- The turn offers five tool schemas instead of four, with no edit to `src/services/interview.py`:
  every registry visitor tool joins the turn automatically.
- The model can now see question ids outside the session, but only as `QuestionOut`; hints, hidden
  tests, `entry` and the reference solution never leave through this tool, which
  `tests/test_find_questions.py` checks over every filter combination.
- The enums are the bank's vocabulary, tested both ways: a new topic in the bank turns CI red until
  the enum and this tool's description are updated.
- A session started with no `question_ids` gets the whole bank (`start_session`), which is now five
  questions including three design questions, more than the ~30-minute budget. That behaviour
  belongs to the session slice and is unchanged here; `tests/test_sessions.py` pins the new list.
  Picking a set that fits the time is still open.
- Watch: if the bank grows past a few dozen questions, `limit` and the enums stay the same, but the
  docstring should tell the model to narrow by difficulty first.
