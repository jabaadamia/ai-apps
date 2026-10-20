# 0002 · System design (decided early, built incrementally)

**Date:** Week 2 · **Decided by:** team

## Interview flow (state machine, plain HTTP, no sockets)
- `created` → `in_progress` → `reported`. A session that never finishes stays `in_progress` until it expires.
- `POST /api/v1/sessions` → creates session, returns its ordered questions. No model involved.
- `POST /api/v1/sessions/{id}/turn {answer, code_snapshot}` → appends the turn, returns the next question, or a hint when the candidate is stuck. Never a solution. Each response carries the session state, so the client never tracks flow.
- `POST /api/v1/sessions/{id}/report` → one rubric report, session becomes `reported`.
- Turn-based request/response is enough. Websockets/streaming only if measured latency demands it (W6 at the earliest).

## Persistence: protocol now, Postgres later
- All session state goes behind a `SessionStore` protocol (save/get/append-turn). Slice 1 ships the in-memory implementation. Restart loses sessions — accepted and documented, not a bug.
- When durability matters (deploy, W12): Postgres implementation of the same protocol. One database to operate; sessions are short-lived rows, not a cache problem, so no Redis.
- Question bank stays a versioned file (`data/questions.json`), never DB rows — content changes ride with code review.

## What the DB stores (when it exists)
- `sessions`: id, status, question ids in order, current index, created/updated timestamps, expires_at.
- `turns`: session id, index, answer text, code snapshot, hint given, timestamps.
- `reports`: session id, rubric scores + notes, generated timestamp.
- Nothing else. No users table until auth is in scope (it is not).

## Frontend
- FastAPI-served static page (`web/` later): editor + chat + report view. Plain textarea first; Monaco via CDN when the basics work. No framework, no build step.
- Speech later: browser records audio, POSTs it, backend transcribes (W6 shape, not now).

## Final target
- Interviewer drives via tool calls (`give_hint`, `advance_question`, `end_interview`); server validates each against policy. Hint caps enforced in code, not in prompts.
- Anti-leak has 3 layers: spoken-style prompt (no code/algorithm reveal) + deterministic per-sentence filter + offline adversarial eval measuring leak rate. Prompts never contain hints or reference solutions.
- Turns carry client `turn_id` (idempotent retries); concurrent turn on one session → `409`.
- Speech is cascaded with sentence streaming (LLM streams → filter → TTS per sentence); realtime speech-to-speech rejected (bypasses policy/filter). Push-to-talk first, no VAD. **Week 4 update:** in the first build the voice turn is one call to an audio-capable model (`openai/gpt-audio-mini`) fed the *accepted transcript*, not raw audio, so the confidence filter still runs before the model and the separate TTS hop disappears. The cascade above is the target if reply quality or streaming needs it.
- Grader: one call per question in parallel + summary call; scores aggregated in code; evidence must cite real turn ids; report states code was read, not executed.
- Frontend migrates to React + TS + Vite with CodeMirror 6 and OpenAPI-generated types only when the static page outgrows itself.
- Provider seams from day one: `LLM`/`STT`/`TTS` protocols with fakes; offline evals with scripted candidate personas (strong, weak, silent, off-topic, answer-demanding).

## Consequences
- Slice 1–3 build against the in-memory store; swapping to Postgres touches one file.
- Anyone tempted to add sockets, Redis, or auth must argue it in a new decision record first.
