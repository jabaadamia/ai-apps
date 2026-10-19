# Delegation log · Model-call usage log — Giorgi Phurtseladze

I directed the agent to build the usage-log slice (team spec AC5: one
log line per model call) as a standalone package in this folder — own
gateway, own pure `decide()`, own FastAPI app and tests, isolated from
the team's `src/` like my teammates' slices. Constraints in force: no
key, no network, deterministic fake transport; error shape
`{"error": ..., "field": ...}` with 4xx; the log line must carry
exactly model, tokens in/out, cost_usd, latency_ms.

Two plan checks changed the build mid-course, both mine. First, the
agent tried to import the folder as `hw1.mr-irrational.*` like the
teammates' packages — impossible, `mr-irrational` has a dash — so I had
it add a `conftest.py` that puts `src/` on `sys.path` instead. Second,
I rejected the agent's first `complete()` signature that validated the
model *after* the transport ran; a call to an unknown model must never
be able to spend anything, so validation moved before the timed region.

What came back wrong on this build, caught by running the tests rather
than trusting the write-up: (1) a stray placeholder import I spotted
myself in `app.py`, (2) a missing `Query` import — 2 collection errors,
(3) `test_feature.py` reaching for `decide()` without importing it —
3 fails. All fixed; no endpoint shapes changed. Final:
`pytest hw1/mr-irrational` → **16 passed**, and `make test` (team
tests) stayed green at 7 passed. Earned, not assumed: I re-ran both
after each fix and pasted the real outputs into `golden.md` instead of
summarizing from memory.

Goes up as branch `hw1-mr-irrational` for a teammate to review and
merge; the submission form gets the folder link after merge.
