# Delegation log · MockMate

One entry per delegation that mattered. Two minutes each. Lives at `docs/delegation-log.md`. HW1 asks for half a page of these.

### Entry N · [task in five words]
- **Task:** [which acceptance criteria]
- **Delegated to:** [tool, model, what context it had]
- **Plan check:** [what you changed before approving, or "approved as proposed"]
- **Came back wrong:** [be specific; "nothing" is allowed only if you say what you checked]
- **Caught by:** [which gate: plan, tests-first reading, running tests, CI, a teammate]
- **Decision:** [merged, fixed, rejected and re-delegated]
- **AGENTS.md change:** [the line you added, or why none was needed]
- **Cost:** [minutes, extra runs]

### Entry 1 · Slice 1 session start
- **Task:** spec AC1 + AC4-on-stub (`POST /api/v1/sessions`, 422 shape)
- **Delegated to:** opencode (muse-spark), with spec v1 + decision 0002 as context
- **Plan check:** approved as proposed (bank file, store protocol + in-memory, route, 5 tests)
- **Came back wrong:** nothing so far — verified: 6 tests green locally, response carries questions without hints, unknown id / wrong type / missing body all return 422 `{"error", "field"}`
- **Caught by:** agent-run tests; pending human tests-first reading, `make test` re-run, and CI
- **Decision:** pending user review
- **AGENTS.md change:** none needed
- **Cost:** one session, first-try green
