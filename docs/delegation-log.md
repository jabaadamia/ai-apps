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

### Entry 2 · Design Review documents
- **Task:** write the Design Review package (`docs/DESIGN-REVIEW.md` + supporting docs) to the Lab-4 brief
- **Delegated to:** opencode, with the Lab-4 brief, templates and the repo's spec/decisions as context
- **Plan check:** the team chose long context over RAG and speech as the multimodal feature before any file was written; the agent drafted to those decisions
- **Came back wrong:** the agent first proposed building a working RAG and reading usage logs; the team corrected it — no key exists, so the review is a design document, and the grounding choice is long context (see `docs/decisions/0003-long-context-over-rag.md`)
- **Caught by:** the human read the Lab-4 source-of-truth page against the drafts and rejected the implementation scope
- **Decision:** merged as docs at the Gate-3 PR
- **AGENTS.md change:** grounding rules added, as Lab 4 (Part 4) requires: cite or refuse, never weaken a golden question
- **Cost:** two sessions (one wasted on the RAG detour)
