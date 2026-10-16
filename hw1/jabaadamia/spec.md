# HW1 · Conversational interview session

Run: `pip install -r requirements.txt` from the repo root, then
`pytest hw1/jabaadamia`. Serve locally with
`uvicorn hw1.jabaadamia.src.app:app --reload`.

## Problem
Mock interview practice needs a session that holds a conversation: it
starts from a fixed question bank, then reacts to each candidate turn —
advancing on answers, nudging when they are stuck, staying with them when
they think aloud. Without one owned place for this, every later feature
(report, model interviewer) disagrees on what a session looks like.

## Users
Anyone preparing for SWE interviews (leetcode-style + OOP design rounds).
For this scope the caller is a human with curl or the test suite.

## Success criteria
1. One call starts a session from the fixed bank and returns its questions.
2. A turn advances on answers, serves hints when the candidate reads as
   stuck, and otherwise stays conversationally on the current question.
3. Malformed input is rejected with a predictable error shape, and no
   response ever leaks hints or reference solutions.

## Acceptance criteria
- AC1: `POST /sessions` returns 201 with `session_id`, `status`,
  `current_index`, and the bank questions in order (or the requested subset).
- AC2: `POST /sessions/{id}/turn` accepts `{answer, code_snapshot}` and
  returns a step of type `question`, `hint`, `reply`, or `complete`;
  silence and think-aloud never advance; the last answer completes.
- AC3: unknown ids, wrong types, missing bodies, and unknown sessions
  return 422/404 with `{"error": ..., "field": ...}`.
- AC4: no test needs a key or network; one turn round-trips locally in
  under 500 ms.

## Context list
- Question bank: fixed file `src/questions.json` in this folder.
- The session: its questions, turns, and hint counters — request bodies
  and in-memory store; no database.
- No model: turn policy is deterministic stub logic standing in for the
  future interviewer.

## Out of scope
Report, real model calls, auth, database, frontend.

## Verification
`pytest hw1/jabaadamia` — green means all tests pass, offline, no key.
