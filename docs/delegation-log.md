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

### Entry 3 · Lab 5 tool frame
- **Task:** the Lab 5 frame HW2 plugs into — contracts, registry, `call_tool`, model calls, MCP server, golden runner (no HW2 tool of my own here)
- **Delegated to:** opencode, with the Lab 5 README and templates, the repo's spec, and `data/questions.json` as context
- **Plan check:** the frame was specified task by task before any code (11 tasks, each ending in a green test run); the agent wrote each one, the human approved each commit
- **Came back wrong:** three times. (1) The first `log_usage` design computed cost from a hardcoded price table; the human asked why the provider's own `usage.cost` was not used, and it was replaced. (2) Comments and test names carried the argument that produced them ("not what we computed", "rather than an estimate"); the human rejected that voice and they were rewritten to describe the code. (3) A missing `max_tokens` made the Model API refuse with 402; the agent first read that as a zero balance and had to retract it after a call with `max_tokens=32` succeeded
- **Caught by:** the human reading the log line and the diff, then running the real call; and CI, which runs every test with no key
- **Decision:** merged as the Lab 5 frame, tagged `lab5-tools-mcp`
- **AGENTS.md change:** two `Never` lines — no caller or account id in tool arguments, and no tool that deletes or sends without a person confirming first
- **Cost:** one session across six commits; three corrections, no wasted branches

### Entry 4 · Session start removed from the tool registry
- **Task:** correct the Lab 5 frame before HW2 adds three tools on top of it (spec AC1, and the HW2 tool surface)
- **Delegated to:** opencode, with the Lab 5 brief, the merged frame, and the HW2 brief as context
- **Plan check:** the plan named the six files to touch, kept `POST /api/v1/sessions` and `src/services/interview.py` untouched, and replaced the tool's test coverage with a test-only contract instead of deleting it — approved before any edit
- **Came back wrong:** the frame itself, one week earlier. `start_session` was the only capability that existed when the two-door frame was built, so it became the registry's first entry and the demo of both doors; that made "the model may create sessions" true in code, when sessions are created by the client and the model only runs inside one
- **Caught by:** the human reading the registry while planning HW2, before the three student tools were written on top of it
- **Decision:** merged as the frame correction. The tool, its `TOOLS` entry, its MCP registration and `evals/tools/team.yaml` are gone; the registry is empty; the gates, log line and loop keep their tests through `tests/support.py`, a contract and tool that exist only in the test suite. `tests/test_mcp.py` now fails if `start_session` comes back
- **AGENTS.md change:** none needed — the "identity comes from the request, never the model" line already covers who creates a session
- **Cost:** one session; the tag `lab5-tools-mcp` stays as it is, because it records the merge that happened

### Entry 5 · get_policy tool for HW2
- **Task:** AC7 through a tool whose citation is a value the server produced (HW2 product slice)
- **Delegated to:** opencode, with AC7, the corpus, decision 0003 and the HW2 brief as context
- **Plan check:** the contract was written before the code — one fixed set of six topics, a constant dict of six paths, then five cases — and the three registry questions were answered first: does the model have to ask for it, can it compute it, and what does it cost to keep out of the prompt
- **Came back wrong:** twice, both caught by the suite rather than the plan. Three frame tests from the previous PR asserted the registry stayed empty, so they failed the moment the first real tool landed; they were rewritten to parametrise over the registry instead of naming a set. The first draft of `docs/tool-contracts.md` also listed `get_policy` in the owners table without a section behind it
- **Caught by:** `pytest` on the branch, then the human reading the diff against the template
- **Decision:** merged as the HW2 product pull request
- **AGENTS.md change:** none needed
- **Cost:** one session; no wasted branches

### Entry 6 · run_tests tool for HW2
- **Task:** `run_tests`, the first tool that executes candidate code: hidden tests in the bank, a child process per case, counts and reasons back, never data (HW2 product slice)
- **Delegated to:** Claude Code (Opus 5.5), with AGENTS.md, the HW2 brief and templates, `docs/tool-contracts.md`, the frame and its tests, and a prompt listing the expected traps
- **Plan check:** the agent read the repo and brief first and proposed a plan before any edit: files, contract, process shape, tests, the lock for the red run. The human approved it with three decisions: the team had agreed to execution, Windows is a supported dev platform (so rlimit tests skip there with a reason), and nothing is committed or pushed by the agent
- **Came back wrong:** the plan caught three things the prompt had assumed. `offered_to=SIGNED_IN` was not actually available: `tests/test_mcp.py` requires the MCP door to expose exactly what a visitor is offered. "Writes 100 MB → SIGXFSZ → error" is not what happens: Python ignores SIGXFSZ, so the write raises `OSError` at 1 MiB, and the test asserts the file stops there instead. And the bank lookup could not live in `src/runner.py`, because `ToolFailure` lives in `src/tools.py`, which imports the runner. The agent itself got three things wrong. Its first `tests/test_runner.py` was a broken stub importing a module that does not exist, replaced before any run. One shell edit of the docs failed on quoting and changed nothing. Its red-run prediction listed five failures, and the dry run showed six: it missed `test_the_longest_code_the_contract_allows_is_accepted`
- **Caught by:** `pytest` on Windows (185 passed, 5 skipped) and on Linux, Python 3.11, as a non-root user in a `python:3.11-slim` container (190 passed, none skipped), plus a dry run of the red run (`Code = str`) in the same container before anything was pushed
- **Decision:** to go up as the HW2 product pull request for a teammate to review and merge; the agent did not commit, push or merge
- **AGENTS.md change:** none needed
- **Cost:** one session; no wasted branches
