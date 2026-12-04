# AGENTS.md · MockMate
AI mock SWE interviewer for interview prepping. Spec: docs/spec.md

## Commands
install:  make install
run:      make run
test:     make test

## Conventions
- Models from env, never in code: `MODEL_ID` (default `google/gemini-3.8-flash`) for typed turns, `VOICE_MODEL` (default `openai/gpt-audio-mini`) for spoken replies, `STT_MODEL` for transcription; key from `OPENROUTER_API_KEY`
- Every model call goes through `src/llm.py` and logs model, tokens in/out, cost_usd, latency_ms
- Times ISO 8601 with Asia/Tbilisi offset; English; metric units
- Error shape `{"error": ..., "field": ...}` with 4xx status
- Every new feature ships with a test + a log entry (Evidence Rule)

## Grounding rules
- Every grounded answer cites a source document from `data/corpus/` or refuses
- Never weaken or delete a golden question to make it pass

## Always
- Run the test command before saying you are done, and paste the result
- A change to a prompt, a model name or the pipeline goes through a pull request, and the golden set gate must be green

## Ask first
- Adding a dependency
- Changing a public response shape
- Editing CI configuration

## Never
- Read or write .env, or print a key
- Delete, skip, or weaken a test to make it pass
- Push to main directly or merge your own PR
- Put a caller, user or account id in a tool's arguments: identity comes from the request, never the model
- Add a tool that deletes or sends anything without a person confirming it first
- Log a user id, email or password; store a password or sign-in token in the clear, a recording, or anything the person did not state (`docs/state-contract.md`)
- Add a memory write the user did not ask for, or stream text the anti-leak guard has not checked

<!-- Keep it under about 40 lines. It is loaded into every agent session: every line costs budget every time. -->
