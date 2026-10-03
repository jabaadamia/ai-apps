# AGENTS.md · MockMate
AI mock SWE interviewer for interview prepping. Spec: docs/spec.md

## Commands
install:  make install
run:      make run
test:     make test

## Conventions
- Model from `MODEL_ID` env (default `google/gemini-3.8-flash`); key from `OPENROUTER_API_KEY`, never in code
- Every model call goes through `src/llm.py` and logs model, tokens in/out, cost_usd, latency_ms
- Times ISO 8601 with Asia/Tbilisi offset; English; metric units
- Error shape `{"error": ..., "field": ...}` with 4xx status
- Every new feature ships with a test + a log entry (Evidence Rule)

## Always
- Run the test command before saying you are done, and paste the result

## Ask first
- Adding a dependency
- Changing a public response shape
- Editing CI configuration

## Never
- Read or write .env, or print a key
- Delete, skip, or weaken a test to make it pass
- Push to main directly or merge your own PR

<!-- Keep it under about 40 lines. It is loaded into every agent session: every line costs budget every time. -->
