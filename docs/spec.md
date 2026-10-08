# Spec v1 · MockMate

## Problem
People preparing for SWE interviews get almost no realistic practice. Peers are busy, and existing tools either give away solutions or grade nothing.

## Users
Anyone preparing for SWE interviews: leetcode-style coding and OOP design rounds, done through a code editor plus chat. No whiteboard rounds.

## Success criteria
1. At least 3 people complete one full mock session (questions + code + final report) by Week 4.
2. 100% of report responses validate against the rubric schema (checked by test, not by eye).
3. Session latency stays reasonable once measured (baseline first, target after we have numbers).

## Core feature (Weeks 2 to 4 scope)
One full interview session: the app asks questions from a fixed bank (leetcode-style + OOP design), the candidate answers in chat and writes code in the editor, and at the end the app returns one structured rubric report. Text chat first; speech comes later. Code is read-only for now (no execution). Hints during the session never reveal solutions.

## Context list
- Question bank: fixed file in `data/`, written by us (leetcode-style + OOP design).
- The session: its questions, the candidate's answers, code snapshots — request bodies, kept in memory for now.
- The rubric: versioned in code next to the gateway (`src/llm.py` for now).
- The model: reached only through `src/llm.py`; tests use a fake, never a key.

## Acceptance criteria
- AC1: `POST /api/v1/sessions` starts a session from the bank and returns its questions.
- AC2: `POST /api/v1/sessions/{id}/turn` accepts an answer + code snapshot and returns the next step (next question or hint, never a solution).
- AC3: `POST /api/v1/sessions/{id}/report` returns the final rubric report as schema-valid JSON.
- AC4: malformed payloads return 422 with shape `{"error": ..., "field": ...}`.
- AC5: every model call writes one log line (model, tokens in/out, cost_usd, latency_ms).

## Napkin math
~20 sessions/day × ~10 turns × (~2k tokens in + ~500 out) × 30 days ≈ 13M tokens/month. Exact $ follows the model price at the time; re-check before wiring the real model.

## Risks and safety
- Report quality is subjective; tests pin down facts (schema, hints-not-solutions, error shape), not prose.
- A user pastes someone else's take-home assignment expecting a solution → hint path refuses.
- Practice only: output must never be presented or used as a hiring decision.

## Out of scope (for now)
Speech in/out, code execution, auth, database, anything beyond a plain static page. Company-run automated interviews: later, if ever.

## First slice
Criteria: AC1, AC4-on-stub (session start + 422 on bad input).
Done when: `POST /api/v1/sessions` returns a session with bank questions, bad input returns 422 + error shape; `make test` green; CI green.
Not in this slice: turns (AC2), report (AC3), log line (AC5), real model calls, frontend.

## Verification
`make test` (runs `python -m pytest -q tests`). Green = all tests pass. `tests/` never calls a real model.
