# Spec v1 · MockMate

## Problem
People preparing for SWE interviews get almost no realistic practice. Peers are busy, and existing tools either give away solutions or grade nothing.

## Users
Anyone preparing for SWE interviews: leetcode-style coding and OOP design rounds, done through a code editor plus chat (or voice). No whiteboard rounds. An account (email and password) is optional: practice works as a guest.

## Success criteria
1. A session starts from the bank and bad input fails loudly: `POST /api/v1/sessions` returns the ordered questions the interviewer selected (optionally restricted to ids the candidate picked); a malformed payload returns 422 `{"error": ..., "field": ...}` (AC1, AC4).
2. Every turn is safe and answers in the same mode: a turn returns one of `reply | question | hint | complete`, no response ever contains the solution to the current question, and a spoken answer gets a spoken reply (typed input gets text) (AC2, AC6, AC8).
3. A finished session returns a report that validates against the rubric schema, including when the ~30-minute budget ends the session early (AC3).
4. Cost and latency stay inside budget: median ≤ $0.02 per turn and p95 ≤ 6 s, read from `logs/usage.jsonl` at the Week 10 budget pass (AC7).

## Core feature (Weeks 2 to 6 scope)
One full interview session, capped at about 30 minutes: the interviewer draws a set of questions from the bank (leetcode-style + OOP design, any difficulty) to fit that time — a hard problem or a design question may be the whole session — optionally restricted to ids the candidate picks but never required. The candidate answers in chat or by voice and writes code in the editor, and the interviewer replies in the same mode: speech for a spoken answer, text for a typed one. At the end the app returns one structured rubric report. The interviewer can run the candidate's Python against a coding question's hidden tests with the `run_tests` tool and gets back counts and reasons only — never the tests, the expected answers or the reference solution; the code runs in a separate, time- and resource-limited process, which is not a container and not a security boundary (`docs/decisions/0006-code-execution-in-a-subprocess.md`). Hints during the session never reveal solutions. The app creates and owns the session (`POST /api/v1/sessions`); the model runs inside a session and never starts one.

Three smaller features sit beside the core flow:
- **Voice answers (Week 3, `lab3-multimodal`):** push-to-talk audio is transcribed, and a low-confidence transcript is confirmed with the candidate before it is used (`docs/confidence-policy.md`). A voice turn is answered with audio as well as text.
- **Grounded help (Week 4, `lab4-rag`):** questions about the rubric, hint policy or session rules are answered only from MockMate's own policy documents, or refused. The `get_policy` tool serves one document per question and returns the file it read, so the citation is a path the server produced; there is still no retrieval index (`docs/decisions/0005-policy-tool-over-whole-corpus.md`).
- **Streaming (Week 6, `lab6-streaming-state`):** a typed reply streams to the page one sentence at a time, and every sentence passes the anti-leak check before it is sent (`docs/decisions/0008-stream-sentences-after-the-guard.md`); voice replies stay whole. MockMate keeps no memory across sessions: the session lives in the server until it restarts, and nothing about a person is kept (`docs/state-contract.md`, `docs/decisions/0012-no-memory-across-sessions.md`).

## Context list
- Question bank: fixed file in `data/` (`data/questions.json`), leetcode-style + OOP design. Each coding question also carries its entry function and hidden tests (`entry`, `tests`), which never leave the server.
- Policy documents: `data/corpus/` (rubric, hint policy, practice-only notice, session flow). The only source grounded help may cite.
- The session: its questions, the candidate's answers, transcripts, code snapshots — kept in the server's memory until it restarts, by the rules in `docs/state-contract.md`. Nothing about a person is kept across sessions.
- The rubric: versioned in code next to the gateway (`src/llm.py` for now).
- The model: reached only through `src/llm.py`; typed turns use `MODEL_ID`, voice turns use `VOICE_MODEL`; tests use a fake, never a key.

## Acceptance criteria
- AC1: `POST /api/v1/sessions` starts a session from the bank and returns its questions.
- AC2: `POST /api/v1/sessions/{id}/turn` accepts an answer + code snapshot and returns the next step (`reply`, `question`, `hint` or `complete`), never a solution.
- AC3: `POST /api/v1/sessions/{id}/report` returns the final rubric report as schema-valid JSON, also when the session ends at the time budget with a question unfinished.
- AC4: malformed payloads return 422 with shape `{"error": ..., "field": ...}`.
- AC5: every model call writes one log line (model, tokens in/out, cost_usd, latency_ms).
- AC6: a low-confidence transcript is routed to confirm and is never scored until accepted (speech).
- AC7: a grounded-help question is answered with a citation to a `data/corpus/` document or refused when no corpus sentence supports it; a citation that does not match a corpus document is refused, checked in code (the document is served by the `get_policy` tool, so `source` is a path the server returned — `docs/decisions/0005-policy-tool-over-whole-corpus.md`).
- AC8: a turn whose answer arrived by voice returns audio with its reply; a typed turn returns text only, and never audio.
- AC9: `POST /api/v1/sessions/{id}/turn/stream` streams a typed turn as Server-Sent Events (`sentence`, `tool`, `step`, `done`, `error`); every `sentence` has passed the anti-leak check, the final `step` equals what `/turn` returns, and the stream writes one usage line with `ttft_ms`.
- AC10: what MockMate stores follows `docs/state-contract.md`: one session's turns never reach another session's prompt, and nothing about a person is kept across sessions (no preferences, no `/me/memory`: dropped in `docs/decisions/0012-no-memory-across-sessions.md`).
- AC11: a person can create an account with a name, email and password and sign in and out (`/api/v1/auth`: `register`, `login`, `logout`, `me`). The password is stored only as a salted scrypt hash, the sign-in session lives in an httpOnly cookie whose token the server keeps only as a hash, signing out ends the session on the server, a wrong email and a wrong password get the same 401, and errors use the `{"error", "field"}` shape (`docs/decisions/0015-email-password-auth.md`).

## Napkin math
A session is planned at ~12 turns (range 10 to 15: fewer for a hard or design question, more for easy ones). Each model call carries the current question + hint ladder + turns (~3k tokens in, ~250 out); the whole corpus (~850 tokens) is added only on grounded-help turns. Typed turns use `MODEL_ID` at ≈ $0.0032; voice turns use `VOICE_MODEL` at ≈ $0.0030 for text in, text out and ~10 s of audio out, so the reply costs about the same either way. At 200 sessions/day × 12 turns × 30 days that is ≈ **$226/month** for interviewer turns, ≈ **$335/month** including grading, voice and grounded help (worked in `docs/DESIGN-REVIEW.md` §5), revisitable at the Week 10 budget pass. Exact $ follows the model price at the time; re-check before wiring the real model.

## Risks and safety
- Report quality is subjective; tests pin down facts (schema, hints-not-solutions, error shape), not prose.
- A user pastes someone else's take-home assignment expecting a solution → the hint path refuses (AC2/AC6).
- Speech mis-transcription could score the wrong answer → low-confidence transcripts route to confirm, never to the grader (`docs/confidence-policy.md`).
- A spoken reply could read code aloud or say something the text reply does not → the step is validated before it is spoken, and replies stay short and never contain code (AC8).
- Practice only: output must never be presented or used as a hiring decision.

## Out of scope (for now)
Code execution in any language but Python, or inside a container or VM; sign-in beyond email and password (GitHub, Google), email sending, password reset, email verification and account deletion; memory across sessions (practice preferences, history), persisting sessions to a database (Neon Postgres is planned behind the same `SessionStore` interface), retrieval index over the corpus, anything beyond a plain static page. Company-run automated interviews: later, if ever.

## First slice
Criteria: AC1, AC4-on-stub (session start + 422 on bad input).
Done when: `POST /api/v1/sessions` returns a session with bank questions, bad input returns 422 + error shape; `make test` green; CI green.
Not in this slice: turns (AC2), report (AC3), log line (AC5), speech (AC6), grounded help (AC7), real model calls, frontend.

## Verification
`make test` (runs `python -m pytest -q tests`). Green = all tests pass. `tests/` never calls a real model.
