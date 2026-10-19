# HW1 · Model-call usage log

Run: from the repo root, `pytest hw1/mr-irrational`. No key, no network.
Serve locally with `uvicorn hw1.mr-irrational.src.app:app --reload`.

## Problem

MockMate reaches the model only through one gateway, and the team spec
(AC5) requires every model call to write one log line: model, tokens
in/out, cost_usd, latency_ms. Without this, the napkin-math budget
(~13M tokens/month) is a guess nobody can check, and no one can tell
what a session actually costs. This slice builds that log and the
aggregation on top of it.

## Users

- Primary: the team — anyone checking what model calls cost and whether
  we are inside budget before wiring the real OpenRouter model.
- For this scope the caller is a human with curl or the test suite.

## Success criteria

1. One call through the gateway produces exactly one log line with the
   five required fields, and the cost is computed from a price table in
   code, not from memory.
2. Aggregated usage (calls, tokens, cost, latency) can be read back per
   model through one endpoint.
3. The budget decision is a pure function: same inputs always give the
   same allow / warn / block, with the numbers it rested on.

## Acceptance criteria

- AC1: `POST /api/v1/calls` with `{"prompt": ...}` returns 200 with
  `{model, tokens_in, tokens_out, cost_usd, latency_ms}` and appends
  exactly one JSON line with those five fields to the log.
- AC2: `GET /api/v1/usage` returns 200 with per-model totals
  `{calls, tokens_in, tokens_out, cost_usd, avg_latency_ms}` and a
  grand total; empty store returns zeros, never an error.
- AC3: `GET /api/v1/usage/health?budget_usd=...` returns the pure
  `decide()` result: `{value, evidence, confidence, budget_usd}` where
  value is `allow` (<80% of budget), `warn` (80-100%), `block` (>100%).
- AC4: unknown model, blank prompt, non-positive budget, or wrong types
  return 422 with `{"error": ..., "field": ...}`.
- AC5: no test reads a key or opens a network socket; the model is a
  deterministic fake transport injected into the gateway.

## Context list

- The gateway: `src/gateway.py` in this folder — the single door to a
  model; price table, token estimate, latency measure, one log line.
- The budget guard: `src/decide.py` — pure function, no I/O.
- The log so far: an in-memory list of JSONL strings; the app's store.
- A fake model: deterministic canned reply, injected as a transport.

## Out of scope

Real model calls, real OpenRouter key, database, persistence across
restarts, auth, frontend, per-user attribution, cost alerting.

## Verification

`pytest hw1/mr-irrational` — green means the log line, the math, the
aggregation and the budget decisions all hold, offline, no key.
