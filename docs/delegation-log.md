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

### Entry 5 · get_policy tool for HW2- **Task:** AC7 through a tool whose citation is a value the server produced (HW2 product slice)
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

### Entry 7 · Turns, model-driven, on main
- **Task:** AC2, `POST /api/v1/sessions/{id}/turn`, with AC5 on every turn (voice, AC8, stays out)
- **Delegated to:** opencode (deepseek-v4.1-flash), with spec v1, decisions 0002 and 0006, the Lab 5 frame, and the abandoned `slice-2-turns` branch from Week 3 as context
- **Plan check:** the old branch was 14 commits behind and its policy was the part to throw away: `"stuck" in answer` served a hint and `"?" in answer` replied, which is a stub, not an interviewer. The plan kept the branch's shapes (`TurnOut`/`NextStep`, one of `reply | question | hint | complete`, session state echoed back) and replaced the policy with the tool frame: `get_policy` and `run_tests` from the registry plus `give_hint` and `advance_question` built per turn. Three decisions were taken before any edit: the two session tools are not registry entries and are not served over MCP (`0007`), a blank answer never advances, and one state change per turn. Tests were written first and read before the first run
- **Came back wrong:** twice, and the suite caught neither — the live model did. (1) The first prompt let the interviewer ask for more work instead of advancing: five live turns produced five replies and the session never moved off question one. The prompt now says every turn is exactly one of advance, hint or reply, and an answer that addresses the question advances. (2) Gemini 3 returned one empty turn (979 output tokens, no text, no tool call), which reached the candidate as "The interviewer returned no answer. Try rephrasing." `act()` now nudges once, then stops with a safe line, and a turn test scripts the same failure
- **Caught by:** three live runs against `google/gemini-3.8-flash` on the same five-turn script. The first never advanced (four turns, four replies); the second exposed the empty turn; the third is the behaviour that shipped: 5 turns (advance, hint, an answer to the wrong question, a policy question, completion), 9 model calls, $0.014, slowest call 9.7 s. Then `make test` and CI
- **Decision:** pending review; a teammate merges
- **AGENTS.md change:** none needed — "identity comes from the request, never the model" already covers why the session tools take no session id
- **Cost:** one session; three live runs, 24 model calls, 24k tokens in and 6k out, $0.041 in total. The first two runs were prompt debugging, not the feature: the final run is $0.0028 per turn, and the tests spend nothing

### Entry 8 · find_questions tool for HW2
- **Task:** `find_questions`, a read-only registry tool that searches the bank by kind, difficulty and topic, the read half of adaptive re-planning; plus two OOP-design questions so a search has something to choose between (HW2 product slice, mr-irrational)
- **Delegated to:** Claude Code (Opus 5.5), with AGENTS.md, `docs/tool-contracts.md`, decisions `0002` and `0007`, the two merged HW2 tools as the worked examples, and a brief fixing the shape (enums from the bank, bounded limit, `QuestionOut` as the result, READS on both doors, no session field)
- **Plan check:** the first proposal was `request_hint`, already superseded by `give_hint` (#25, `0007`); a second, `list_questions` with a five-field summary, was replaced by this brief, which reuses `QuestionOut` instead of a new projection and adds the bank data that makes the tool worth having. The write half (append the chosen question and advance) was kept out of this slice on purpose
- **Came back wrong:** three things, all caught before review. (1) Adding two questions changed what a session with no `question_ids` returns, because `start_session` takes the whole bank; `tests/test_sessions.py` pinned three ids and went red. The list was extended to five, still an exact match, and the time-budget consequence is written in `0010` instead of changed in another member's code. (2) The doc line "the model never sees a question id it did not already have" became false with this tool, and was corrected. (3) A first script to append the questions refused to write because the file is not in `json.dumps` format; the entries were added by hand so no existing line changed
- **Caught by:** tests written before the body (126 in `tests/test_find_questions.py`, including a leak check over all 84 filter combinations), then two deliberate mutations of the body (return the raw bank entry: 38 red; count after the limit: 2 red), then `make test`
- **Decision:** to go up as the HW2 product pull request for a teammate to review and merge; the agent opens it and does not merge. The red run is left to the human, with the one-line weakening and a written prediction
- **AGENTS.md change:** none needed
- **Cost:** one session; no model calls, no wasted branches

### Entry 9 · Week 6 contract before code
- **Task:** the Week 6 documents before any Week 6 code: `docs/state-contract.md`, decisions `0008` (streaming) and `0009` (memory), AC9 and AC10 in `docs/spec.md`, two `AGENTS.md` lines (Lab 6 Parts 1 and 4)
- **Delegated to:** Claude Code (Opus 5.5), with the Lab 6 README, templates and CampusPulse example, `docs/spec.md`, the merged turn slice (`src/services/interview.py`, `src/services/guard.py`, `src/act.py`) and decision `0007`
- **Plan check:** the human asked whether MockMate needs streaming at all before anything was written. Reading the turn code answered it: the guard checks whole sentences after the loop, so streaming raw tokens would show a solution before the check runs. The plan changed from "add an SSE endpoint" to "stream only sentences that passed the guard" (`0008`), and the human chose docs first, code second
- **Came back wrong:** the first plan numbered the memory record `0007`; Jaba's turn slice had already taken it, so streaming became `0008` and memory `0009`. Preferences were first sketched as free text ("remember: focus on testing", as in the Figma report screen); the contract narrowed them to values from the bank, because free text would be a prompt-injection path into every later session
- **Caught by:** reading `main` after #25 merged, and checking each contract row against `Lab-6/resources/memory-governance.md`
- **Decision:** to go up as a docs-only pull request for a teammate to review before the streaming and memory slices start; the agent did not commit, push or merge
- **AGENTS.md change:** two lines under Never: no raw user id, recording or unstated fact stored; no memory write the user did not ask for, and no text streamed past the guard. `docs/tool-contracts.md` also lists forgetting as "not a tool"
- **Cost:** one session; no code, no model calls

### Entry 10 · Configurable OpenRouter and Azure AI Foundry provider gateway
- **Task:** AC5, make `src/llm.py` configurable across OpenRouter and Azure AI Foundry via `LLM_PROVIDER` (`gpt-6-luna`, `gpt-audio-mini`, `gpt-4o-mini-transcribe` on Azure; OpenRouter defaults preserved), add `complete_voice()` and in-memory `transcribe()`, estimate cost on Azure when `usage.cost` is omitted, and route log lines through `src/telemetry.py` so telemetry survives container scale-to-zero (ADR `0011`)
- **Delegated to:** Antigravity (Gemini-4 neon), with `AGENTS.md`, `docs/spec.md`, `src/llm.py`, `src/act.py`, `tests/test_llm.py`, `tests/conftest.py`, and the PR `#32` diff as context
- **Plan check:** I reviewed the implementation plan before any code was written, pointed out that local JSONL logs would be lost on Azure Container Apps scale-to-zero (adding `src/telemetry.py`), switched the Azure chat default from `gpt-5-mini` to `gpt-6-luna`, and stopped the agent from moving straight into the next slice so we work one feature at a time on a dedicated branch (`slice-llm-provider`)
- **Came back wrong:** seven things came back wrong before I let it commit: (1) Azure `gpt-6-luna` rejected `max_tokens` (`400`), requiring `max_completion_tokens`; (2) Azure `gpt-6-luna` rejected function tools on `/v1/chat/completions` without `reasoning_effort="none"`; (3) Azure returned a dated snapshot name (`gpt-6-luna-2026-09-22`), missing exact rate lookup and logging `cost_source: "unknown"` until snapshot suffixes were stripped; (4) filling my local `.env` with `LLM_PROVIDER=azure` leaked into pytest and broke `test_a_missing_key_says_what_to_do`, so `tests/conftest.py` now isolates provider env vars; (5) the first draft scattered `if get_provider() == "azure"` checks instead of using a `_Provider` strategy pattern; (6) three hidden fallbacks (`_custom_rates` swallowing invalid JSON, `transcribe` guessing duration from byte length, `complete_voice` returning empty audio) plus dead `MODEL_ID`/`VOICE_MODEL`/`STT_MODEL` globals had to be removed so bugs fail loudly; (7) `log_usage` dropped `None` values from `**extra`, which would have broken PR `#32`'s `ttft_ms: null` contract on tool-only streams
- **Caught by:** asking for a live smoke test against my Azure `gpt-6-luna` deployment before committing (#1–#3), running `make test` after filling `.env` (#4), asking for a code-quality and hidden-fallback audit (#5–#6), and asking how the changes interact with Jumber's streaming PR `#32` (#7)
- **Decision:** committed in atomic commits on `slice-llm-provider`; opening a slice issue and PR for a teammate to review and squash-merge
- **AGENTS.md change:** none needed (models remain env-driven; provider config is documented in ADR `0011` and `.env.example`)
- **Cost:** one session; 8 live Azure `gpt-6-luna` calls (<$0.001 total, 1.0–2.0 s latency, full interview turn `$0.00029`); `make test` green (`380 passed, 3 skipped`, keyless)

### Entry 11 · Week 6 streaming only (AC9)
- **Task:** AC9, stream a typed turn as Server-Sent Events, sending only sentences that passed the anti-leak guard (`docs/decisions/0008`), on top of the provider gateway from #36
- **Delegated to:** Claude Code (Opus 5.5), with closed PR #32, `main` after #36, and ADR 0008 and 0011 as context
- **Plan check:** PR #32 mixed streaming (AC9) with memory (AC10: SQLite store, `remember_preference`, `GET`/`DELETE /me/memory`). The human closed it and asked for streaming only. The agent split #32 file by file, took only the streaming parts onto a fresh branch from `main`, and left the memory half out entirely: no SQLite, no `X-User-Id`, no new endpoint besides `/turn/stream`. The memory docs already on `main` from #27 described things that would never be built, so the same pull request corrects them: AC10 keeps only the rule that holds, `docs/state-contract.md` has one honest row, and ADR `0012` supersedes `0009`
- **What changed from #32:** `Stream` now resolves its model with `resolve_model()` and sends `_active_provider().completion_params(...)`, so a stream on Azure `gpt-6-luna` uses `max_completion_tokens` and `reasoning_effort="none"` with tools, like `complete_tools`. The stream's `done` cost and its log line share one cost helper, so Azure reports its estimate in both. `complete_tools` returns `finish_reason` again, which the cut-off fix needs
- **Came back wrong:** two #32 tests relied on `llm.REASONING_EFFORT` and its old default `"low"`, which #36 replaced with the `MOCKMATE_REASONING_EFFORT` provider setting (default `"none"`); they now set the variable and check the same behaviour. A scripted edit of `sessions.py` turned the SSE line's `\n` into real line breaks; caught by the first test run and fixed by hand
- **Caught by:** `pytest` (the streamed-turn, guard, loop and gateway suites, then `make test`), and a grep that no memory code remained
- **Decision:** its own pull request for a teammate to review. At the human's request the agent pushed this branch and opened the issue and pull request with `gh` (an exception to `docs/TEAM-REPO.md` §4, asked for explicitly); it did not merge
- **AGENTS.md change:** none needed
- **Live run:** before the pull request, on OpenRouter `google/gemini-3.8-flash` with `MOCKMATE_REASONING_EFFORT=low`, 6 streamed turns on two sessions: a leak attempt (refused, streamed as two checked sentences), a rules question (`get_policy` called, the real file cited), and answers that advanced the question. Every round wrote one `kind: "stream"` usage line with `ttft_ms` (null on tool-only rounds) and the provider's cost; first text arrived in 1.3 to 3.9 s; no key and no message text in either log
- **Cost:** one session; 7 live model calls, $0.011 in total; the tests use scripted streams and spend nothing

### Entry 12 · Neon PostgreSQL session store and durable telemetry
- **Task:** implement `PostgresSessionStore` (`src/db/schema.sql`, `src/db/postgres.py`) behind the `SessionStore` protocol for Neon pooled PostgreSQL (`DATABASE_URL_POOLED`), wire durable non-PII telemetry tables (`usage_logs`, `tool_logs`, `help_logs`) through `src/telemetry.py`, add FastAPI `lifespan` + `GET /health/ready`, and keep keyless CI on `InMemorySessionStore` (ADR `0013`)
- **Delegated to:** Antigravity (Gemini-4 neon), with `AGENTS.md`, `docs/state-contract.md`, `docs/decisions/0002` and `0012`, `src/telemetry.py`, `src/app.py`, `src/services/interview.py`, and `tests/conftest.py` as context
- **Plan check:** I chose to build Neon Postgres persistence ahead of the remaining API slices so every new feature runs against real persistence early, confirmed Neon pooled URL (`prepare_threshold=None`) with no Redis or local Postgres daemon, and merged PR #38 first so this branch sits cleanly on top of streaming
- **Came back wrong:** three design issues before committing: (1) the first draft added mutable global `set_store`/`get_active_store` helpers to `src/services/interview.py` instead of keeping store ownership on FastAPI's `app.state.store`, leaving `interview.py` untouched; (2) `PostgresSessionStore.save()` used speculative `getattr(...)` calls for future columns not yet on `Session`/`Turn` instead of binding only typed fields and letting PostgreSQL column defaults handle future fields; (3) turns were upserted in a sequential loop rather than pipelined via `executemany()`
- **Caught by:** questioning whether the `src/services/interview.py` diff belonged there and asking for a code-quality and auth-extensibility check before committing
- **Decision:** committed in three atomic commits on `slice-postgres-store` after verifying both keyless `make test` and live durability + telemetry against my Neon Frankfurt database and Azure `gpt-6-luna`
- **AGENTS.md change:** none needed (adds `psycopg[binary]` and `psycopg_pool` under ask-first approval; `reference_solution`, hint ladders, and hidden tests never enter Postgres)
- **Cost:** one session; live Neon + Azure `gpt-6-luna` streamed turn (`$0.000293`, `usage_logs: 2`, `tool_logs: 1`, survived pool restart and hard-deleted cleanly); `make test` green (`422 passed, 3 skipped`, keyless)

### Entry 13 · Non-root Docker image, CORS middleware, and Docker Make targets
- **Task:** add production `Dockerfile` (`python:3.11-slim`, non-root `mockmate` user, `/health` healthcheck, `MOCKMATE_LOG_STDOUT=true`), `.dockerignore`, Docker recipes in `Makefile`, and configurable `CORS_ORIGINS` middleware (`create_app()`) in `src/app.py` to unblock frontend development
- **Delegated to:** Antigravity (Gemini-4 neon), with `AGENTS.md`, `src/app.py`, `src/runner.py`, `Makefile`, `tests/conftest.py`, and `.env.example` as context
- **Plan check:** I chose a single `mockmate-api` container (no local Postgres or Redis containers since we use Neon), asked to add `docker-build`/`docker-run`/`docker-test` to `Makefile`, and checked how `run_tests` subprocess isolation behaves inside Docker and on Azure Container Apps
- **Came back wrong:** running the container live with `--env-file .env` failed startup on `_validate_url()` because Docker's `--env-file` passes quotes around `.env` values literally (unlike `python-dotenv`, which strips them). Keeping `_validate_url()` fail-loud caught it immediately rather than hiding broken quoted env vars
- **Caught by:** live container smoke test (`docker run --env-file .env`), keyless container smoke test (`/health`, `/health/ready`, CORS `OPTIONS`), running `pytest` inside the Linux non-root container (`427 passed, 0 skipped`, proving all three POSIX `RLIMIT` checks pass on Linux), and `make test` on macOS (`424 passed, 3 skipped`)
- **Decision:** committed in three atomic commits on `slice-docker-setup`; opening a slice issue and PR for review and squash-merge
- **AGENTS.md change:** none needed (no new dependencies; `.dockerignore` blocks `.env` from ever entering an image)
- **Cost:** one session; zero model calls; Docker build + Linux container verification (`427 passed, 0 skipped`) and macOS `make test` (`424 passed, 3 skipped`)

### Entry 14 · Web UI foundation: Next.js + Tailwind
- **Task:** the first of two web pull requests: scaffold `web/` (Next.js, Tailwind v4), turn the Figma "MockMate v2 · Quiet" variables into the Tailwind theme, load Geist, Geist Mono and Instrument Serif, and build the Figma components `Logo`, `Button`, `Tag` and `TopBar`, plus a `/design` style guide. UI only, no API calls (ADR 0014)
- **Delegated to:** Claude Code (Opus 5.5), with the Figma redesign, `AGENTS.md`, ADR 0002 and the documentation bundled with Next.js 16 as context
- **Plan check:** the plan was approved before any code. The human chose: no API calls for now, CodeMirror 6 for the editor (next pull request), and two pull requests (foundation, then screens)
- **Came back wrong:** `create-next-app` installed Next.js 16.4, not the 15 the plan named, so the agent read the bundled Next 16 docs (`cacheComponents`, dynamic `params`, testing) instead of relying on memory. The first test setup used Vitest; the human asked for no Vite, so it was removed completely and replaced with Jest through `next/jest`, Next.js's own configuration. Installing the test tools first failed on an `@types/node` 20 versus Node 22 peer conflict; fixed by matching the types to the installed Node 22, not by forcing. Lint flagged unused variables in `Button` and `require()` in the Jest files; both were rewritten rather than silenced. A headless-browser screenshot showed the logo sitting 4 px high in the top bar; fixed
- **Caught by:** `npm test` (8 passed), `npm run lint`, `npm run typecheck`, `npm run build`, and headless Edge screenshots of `/` and `/design` compared with the Figma frames
- **Decision:** its own pull request for a teammate to review; the screens follow in a second pull request
- **AGENTS.md change:** none needed
- **Cost:** one session; no model calls

### Entry 15 · Web UI screens with CodeMirror 6
- **Task:** the second web pull request: the five screens of the Figma redesign ("MockMate — Redesign (Quiet)": Session start, Interview room, Session report, Sign in, Create account) in `web/`, with sample data and a CodeMirror 6 Python editor. UI only, no API calls (ADR 0014)
- **Delegated to:** Claude Code (Opus 5.5), with the Figma screens, PR #44's foundation and the documentation bundled with Next.js 16 as context
- **Plan check:** the human asked for UI only, CodeMirror 6, and not to over-build: anything that needs a backend (sign-in, GitHub and Google, Run tests, sending an answer, voice) is shown but does nothing. The only behaviour is local: the setup selections, typing in the editor, and the practice-only checkbox that enables Create account
- **Came back wrong:** a headless-browser screenshot showed the interviewer's transcript lines invisible. Tailwind's `text-base` (a font size) also matched the `base` colour token and painted the text near-black; it was replaced everywhere and a test now fails if it returns. The streaming label rendered grey instead of ember because two colour classes competed; `Label` now takes a `tone`. Two first-run test failures were the tests' own precision ("Transcribed in memory" is about audio, not the dropped memory feature; the slider needed its own `aria-label`)
- **Caught by:** `npm test` (29 passed), `npm run lint`, `npm run typecheck`, `npm run build`, and headless Edge screenshots of all five pages compared with the Figma frames
- **Decision:** its own pull request, stacked on PR #44, for a teammate to review
- **AGENTS.md change:** none needed
- **Cost:** one session; no model calls

### Entry 16 · Deterministic session planner and full transcript read APIs
- **Task:** add a deterministic 30-minute session planner (`src/services/planner.py`) supporting `round`, `difficulty`, `topics`, and `time_budget_minutes` on `POST /api/v1/sessions` (keeping `{}` backward-compatible and `SessionOut`/`TurnOut` unchanged), persist `time_budget_minutes`, `ended_at`, `mode`, `step_type`, and guarded `interviewer_text` in Neon PostgreSQL, fix `Session.created_at` to `Asia/Tbilisi` (`+04:00`), and add `GET /api/v1/sessions/{id}` and `GET /api/v1/sessions/{id}/transcript` (`AC1`, `AC2`)
- **Delegated to:** Antigravity (Gemini-4 neon), with `AGENTS.md`, `docs/spec.md`, `docs/state-contract.md`, `web/src/lib/sample.ts`, `web/src/components/setup-form.tsx`, `src/services/interview.py`, `src/db/postgres.py`, and `src/db/schema.sql` as context
- **Plan check:** I approved implementing the session planner and full transcript APIs right after the Web UI screens merged on `main`, so the Session Start and Interview Room screens have matching backend inputs (`round`, `difficulty`, `topics`, `time_budget_minutes`) and durable transcript reads without changing existing `SessionOut` or `TurnOut` response shapes
- **Came back wrong:** two minor catches before committing: (1) a first-run transcript test asserted `"11, 15"` was absent from session detail, forgetting that `[2, 7, 11, 15]` is in `two-sum`'s public example rather than a hidden-only test — switched it to check the genuinely hidden case `"-3, 4, 3, 90"` and absence of the `tests` key; (2) time-budget bounds validation was duplicated between `planner.py` and `interview.py` and was consolidated into `validate_time_budget()`
- **Caught by:** `make test` (`433 passed, 3 skipped`, keyless), a live Neon PostgreSQL round-trip script across a fresh `PostgresSessionStore` instance (verified planned session, persisted turn, detail/transcript reads, and clean hard-delete), and a pre-commit diff audit
- **Decision:** committed in three atomic commits on `slice-session-planner-transcript` for teammate review; no merge
- **AGENTS.md change:** none needed (no new dependencies, no public response shape changes to existing endpoints)
- **Cost:** one session; zero live model calls (scripted LLM in tests and Neon round-trip check); `make test` green (`433 passed, 3 skipped`)

### Entry 17 · Accounts: email and password sign-in (AC11)
- **Task:** make Create account and Sign in work for real: `/api/v1/auth` (`register`, `login`, `logout`, `me`), scrypt password hashes, a server-side session in an httpOnly cookie, a Postgres `UserStore` beside the session store, and the web forms and top bar wired to it. Nothing else: no email, no password reset, no GitHub or Google (ADR 0015)
- **Delegated to:** Claude Code (Opus 5.5), with `AGENTS.md`, the session store and its fake-pool tests, the CORS middleware from #42, and the web screens from #44/#47 as context
- **Plan check:** the plan was approved before any code. The human chose: remove the GitHub and Google buttons and "Forgot password?" rather than leave fakes, keep sign-ins for 7 days, and nothing committed or pushed by the agent this time
- **Came back wrong:** one web test failed on its first run because the shared mock router kept a call from the previous test; the setup now clears every mock before each test. The live run started the API with `DATABASE_URL` empty on purpose, so it could not write test accounts into the team's Neon database
- **Caught by:** `make test` (454 passed, 5 skipped), `npm test` in `web/` (37 passed), lint, typecheck and `next build`, and a real-browser run (headless Edge over the DevTools protocol) that registered, reloaded, signed out, tried a duplicate email and a wrong password, and signed in again, checking the cookie is httpOnly and SameSite=Lax
- **Changed after the first review:** the human asked that registering not sign in. Register now only creates the account; the page sends the person to Sign in with the email filled in (handed over in sessionStorage, not the URL) and a "Account created" note. The human's first local test also showed "Can't reach MockMate" for every request: another project's Docker containers held ports 3000 and 8000, so the page reached a different API. The messages now say which case it is (no answer, another app answering, or MockMate's own failure), and an unexpected server error in an auth endpoint returns a JSON 503 the browser can read instead of a bare 500 without CORS headers
- **Missed by the agent, found by the human:** after a successful sign-in, sign-out and a new registration, the Sign in page came back showing "Signing in…" with the button disabled and the old password typed in. Next.js 16 with Cache Components keeps recently visited pages alive in a hidden `<Activity>` and restores their state; the forms never reset after a successful submit because they navigate away. Both forms now reset themselves on success (the pattern in Next's bundled guide "Preserving UI state"). The agent's browser test had missed it because it reloaded pages between steps; it now repeats the human's sequence with in-app links only, and that step fails without the fix and passes with it
- **Decision:** left uncommitted on a local branch for the human to review, as asked
- **AGENTS.md change:** the "never store a raw user id" line now reads "log a user id, email or password; store a password or sign-in token in the clear", because accounts need ids and the rule was about logs and memory
- **Cost:** one session; no model calls

### Entry 18 · Grounded policy help endpoint (AC7) and Lab 9 golden set CI gate
- **Task:** implement `POST /api/v1/help` (`src/schemas/help.py`, `src/services/help.py`, `src/api/v1/help.py`) backed by `get_policy` provenance and code-enforced citation/anti-leak refusal rules (AC7, ADR `0005`), expand `evals/golden.yaml` to 10 items in the exact `3 · 2 · 2 · 2 · 1` mix (`g1`–`g5` untouched), add a cross-family LLM judge (`evals/judge.py` using `JUDGE_MODEL` via `src/llm.py`, defaulting to `Kimi-K2.6` on Azure against `gpt-6-luna`), add `evals/run_golden.py` + offline `tests/test_judge.py` & `tests/test_help.py`, and wire the live `golden set gate` step on pull requests in `.github/workflows/ci.yml`
- **Delegated to:** Antigravity (Gemini-4 neon), with `AGENTS.md`, `docs/retrieval-spec.md`, `docs/decisions/0005-policy-tool-over-whole-corpus.md`, `data/corpus/*`, `evals/golden.yaml`, `src/llm.py`, `src/act.py`, `src/services/guard.py`, and the Lab 9 templates/rubric as context
- **Plan check:** I approved a step-by-step Milestone 2 plan before any code was written, deployed `Kimi-K2.6` (Direct from Azure, Moonshot AI family — avoiding a third-party Marketplace Mistral offer that would bypass Azure free credits) as a cross-family judge alongside `gpt-6-luna` (OpenAI), added `AZURE_OPENAI_ENDPOINT` and `AZURE_OPENAI_API_KEY` to GitHub Actions Secrets, and approved the CI workflow edit (`if: github.event_name == 'pull_request'`) explicitly
- **Came back wrong:** nothing broke during offline or live verification — all 10 golden questions passed on the first live run (`10/10 · pass rate 1.00 · threshold 0.70`) with clean `get_policy` provenance on all 8 answered items, clean code-checked refusals on `g5` and `g9` (zero judge spend on refusals), and non-PII `logs/help.jsonl` + `logs/usage.jsonl` entries
- **Caught by:** `make test` (`475 passed, 3 skipped`, keyless offline including 6 new `test_help.py` and 7 new `test_judge.py` tests) and live `python -m evals.run_golden` against Azure `gpt-6-luna` + `Kimi-K2.6` (results saved in `evals/results/2026-12-04-1339.json`)
- **Decision:** committed in atomic commits on `slice-grounded-help-eval-gate` to serve as the Lab 9 green-run PR; a separate closed throwaway PR will prove the red-run merge block next
- **AGENTS.md change:** added one line under Always: *"A change to a prompt, a model name or the pipeline goes through a pull request, and the golden set gate must be green"* (38 lines total, under the 40-line cap)
- **Cost:** one session; 1 live 10-question golden run on Azure `gpt-6-luna` (~$0.001) + 8 judge calls on `Kimi-K2.6`; `make test` green (`475 passed, 3 skipped`)

### Entry 19 · Stabilize help & judge eval failures (A4) and add DELETE /api/v1/sessions/{id} (B3)
- **Task:** fix the three real failures observed in our PR #53 CI runs (`g4` over-cautious refusal on `"how do i get unstuc on two-sum??"`, `g7` multi-doc reasoning round cap, and `g3` `Kimi-K2.6` `bad_format` unreadable JSON from hitting the 1024-token thinking cap), and expose `DELETE /api/v1/sessions/{session_id}` so interview sessions have a user-callable hard-delete path matching `docs/state-contract.md` (Milestone 2 Rows A4 & B3)
- **Delegated to:** Antigravity (Gemini-4 neon), with `src/services/help.py`, `src/act.py`, `src/llm.py`, `evals/judge.py`, `src/services/interview.py`, `src/api/v1/sessions.py`, and `docs/state-contract.md` as context
- **Plan check:** I chose to split Milestone 2 B3 cleanly with Jumber (he owns auth deletion in `users`/`auth_sessions` while I take session deletion + the A4 eval stability fixes on zero overlapping files)
- **Came back wrong:** nothing broke during implementation; a 2-call live probe against `Kimi-K2.6` confirmed that forwarding `reasoning_effort="none"` plus strict `JUDGE_SCHEMA` cut `Kimi-K2.6` judge output from 718+ tokens (occasionally truncating at `MAX_TOKENS=1024`) down to 54–89 tokens (~1.0–1.4 s)
- **Caught by:** `make test` (`478 passed, 3 skipped`, keyless), live `evals.run_golden` (`10/10 passed · pass rate 1.00 · threshold 0.7`), and a live Neon PostgreSQL `POST` → `GET 200` → `DELETE 204` → fresh-pool `GET 404` round-trip check
- **Decision:** committed in three atomic commits on `slice-eval-stability-session-delete` for teammate review; serves as the concrete Fix PR linked in `docs/audit.md` Row A4
- **AGENTS.md change:** none needed (no new dependencies, no existing response shape changed)
- **Cost:** one session; 2 tiny `Kimi-K2.6` probes + 1 live 10-question golden run on Azure `gpt-6-luna` (~$0.001) + `Kimi-K2.6` (54–89 output tokens/call); `make test` green (`478 passed, 3 skipped`)

### Entry 20 · Account deletion (Milestone 2 B3) and PR #51 polish
- **Task:** give the last stored table without a delete path one, for Milestone 2 Row B3 (personal data): `delete_user` on `UserStore`, `InMemoryUserStore` and `PostgresUserStore`, `DELETE /api/v1/auth/me` confirmed with the password, a confirmed "Delete account" step in the web Account menu, and the "An account" row of `docs/state-contract.md` matching the code. Plus five small follow-ups from the #51 review: conftest clears the three cookie and session env vars, `InMemoryUserStore` reads take the lock, startup expiry runs inside the lifespan's `try`, SameSite is configurable (`MOCKMATE_COOKIE_SAMESITE`), `me()` uses `error_response()`, and the sign-up page comment no longer says it signs in
- **Delegated to:** Claude Code (Opus 5.5), with a teammate's written brief, `AGENTS.md`, the auth service, routes and Postgres store, `src/db/schema.sql`, the fake-pool tests and the web Account menu and its tests as context
- **Plan check:** the brief was itemised and followed item by item; two choices were made in the code. `MOCKMATE_COOKIE_SAMESITE=none` without `MOCKMATE_COOKIE_SECURE=true` falls back to `lax` with a warning, because browsers drop a `SameSite=None` cookie that is not Secure; an unknown value also falls back to `lax`. And the session alone does not delete: the password must be typed again, and a password belonging to a different account deletes nothing, since the cookie decides whose account it is
- **Came back wrong:** nothing failed on the first run. Checked by tests that would fail if it broke: both sign-in sessions of an account disappear with it, a wrong password and a missing session are 401s that delete nothing, the cookie is cleared, the schema line the cascade depends on is pinned, and a failed startup expiry still closes the pool
- **Caught by:** `make test` (492 passed, 5 skipped) and `make web-test` (50 Jest tests, lint, typecheck)
- **Decision:** committed and pushed on `slice-account-deletion` and opened as a pull request at the human's request, for a teammate to review and merge; the agent did not merge
- **AGENTS.md change:** none needed: "Add a tool that deletes or sends anything without a person confirming it first" already covers why deletion asks for the password and a second click
- **Cost:** one session; no model calls

### Entry 21 · Production sliding-window auth rate limiting (Milestone 2 B2)
- **Task:** fix Lab 10 red-team Finding #4 ("the flood" against `POST /api/v1/auth/login`, where 20 rapid requests ran `hashlib.scrypt` unthrottled and returned `401` with zero `429` throttling) using a production-grade `RateLimiter` Protocol and thread-safe, bounded-memory `SlidingWindowRateLimiter` (`src/services/rate_limit.py`) protecting `/login`, `/register`, and `DELETE /me` before `scrypt` runs, returning `429 {"error": ..., "field": "rate_limit"}` + `Retry-After`
- **Delegated to:** Antigravity (Gemini-4 neon), with `AGENTS.md`, `src/api/v1/auth.py`, `src/services/auth.py`, `src/app.py`, `docs/decisions/0015-email-password-auth.md`, `tests/test_auth.py`, and our Lab 10 red-team run output as context
- **Plan check:** I chose to fix the login flood finding first for Milestone 2 Row B2 and insisted on a production-grade implementation (true sliding window, dual IP + SHA-256-hashed-email buckets, bounded `max_keys` anti-OOM eviction, rightmost `X-Forwarded-For` hop only when `MOCKMATE_TRUST_PROXY_HEADERS=true`, and pre-`scrypt` short-circuiting), committing the failing regression test first (`b09f526`) so PR #60 recorded a real red CI run (`47360624195`) before pushing the fix
- **Came back wrong:** nothing broke; all 501 tests passed on the first run after wiring the limiter into `app.state.auth_rate_limiter` and isolating it in `tests/test_auth.py`'s `store` fixture and `tests/conftest.py`
- **Caught by:** red CI run `47360624195` on PR #60 proving `tests/test_security.py::test_login_flood_is_rate_limited_with_429` failed without the fix, followed by `make test` (`501 passed, 3 skipped`, keyless) including 6 additional production tests (pre-scrypt short-circuit, reset on success, sliding-window expiry, spoofed `X-Forwarded-For` immunity, no-PII logs, and bounded key eviction)
- **Decision:** pushed the fix in two atomic commits onto PR #60 (`slice-auth-rate-limit`) for teammate review and green CI proof; no merge
- **AGENTS.md change:** none needed (zero new dependencies; rate-limit logs record only path and bucket kind, never IP or email)
- **Cost:** one session; zero live model calls during implementation (6 live `gpt-6-luna` calls during the local Lab 10 red-team harness <$0.001); `make test` green (`501 passed, 3 skipped`)

### Entry 22 · Milestone 2 Safety and Evaluation Audit (`docs/audit.md`)
- **Task:** assemble the complete Milestone 2 Safety and Evaluation Audit in `docs/audit.md` from `Lab-9/templates/audit.md`, consolidating all seven rubric rows (`A1`–`A4` from PR `#53`, closed PR `#54`, `evals/results/2026-12-04-1339.json`, and PR `#56`; `B1` from our local 5-attack red-team run; `B2` from PR `#60`'s red→green rate-limit fix; `B3` verified against exact file and line numbers in `src/db/schema.sql`, `src/db/postgres.py`, `src/services/auth.py`, `src/api/v1/auth.py`, and `src/api/v1/sessions.py`)
- **Delegated to:** Antigravity (Gemini-4 neon), with `AIPSD-F26/W9/Lab-9/{MILESTONE-2-RUBRIC.md, SAFETY-EVAL-AUDIT.md, templates/audit.md}`, `docs/gate-proof.md`, `docs/state-contract.md`, `evals/golden.yaml`, `evals/results/2026-12-04-1339.json`, and our local red-team transcript as context
- **Plan check:** I reviewed every row against `MILESTONE-2-RUBRIC.md` (zero `<...>` placeholders, zero API keys or real user data, exact CI run links for A1 green/red and B2 red/green, human-first A2 verdicts, 3 real CI failures in A4, verbatim B1 payloads/responses with team roles `jabaadamia` / `PhkhakadzeJumber` / `mr-irrational`, and exact B3 deletion paths matching code)
- **Came back wrong:** nothing broke; verified zero remaining template placeholders, zero leaked secrets, and exact line numbers across all referenced files on `main` (`b8620d5`)
- **Caught by:** automated placeholder/secret grep on `docs/audit.md` and `make test` (`501 passed, 3 skipped`)
- **Decision:** committed locally on `slice-milestone-2-audit` without pushing so I can review `docs/audit.md` and verify every link before pushing and opening the final PR
- **AGENTS.md change:** none needed
- **Cost:** one session; zero model calls; `make test` green (`501 passed, 3 skipped`)

### Entry 23 · Deployment: web on Vercel, API on Cloud Run (#80, ADR 0016)
- **Task:** put MockMate on the internet without changing its rules: the web on Vercel, the API on Google Cloud Run in Frankfurt next to Neon, the sign-in cookie still first-party, and the guest cap (1 session per 24 hours) still per visitor, with least-privilege secrets
- **Delegated to:** Claude Code (Opus 5.5), with `Dockerfile`, `src/services/rate_limit.py`, `src/api/v1/{auth,sessions}.py`, `web/src/lib/api.ts`, the Next 16 docs in `web/node_modules/next/dist/docs/` (proxy, rewrites) and ADRs 0013 to 0015 as context
- **Plan check:** I approved the plan before any file was written: the browser talks only to Vercel and `web/src/proxy.ts` forwards `/api/v1/*` (instead of `SameSite=None` cookies, which Safari and private windows block); the visitor's IP travels in a header the API trusts only with a shared secret; the guest counter moves to Neon so it survives Cloud Run stopping the idle API; Frankfurt for Cloud Run because Neon is there. I ran the two commands that read my `.env` into Secret Manager myself; the agent never read `.env`
- **Came back wrong:** (1) the agent's first secrets command ran in `web/`, where there is no `.env`, and created two empty secrets; caught by checking each secret's length before deploying, fixed with `gcloud secrets versions add`. (2) Its first live browser run typed into the sign-up form before React had loaded, so registering silently did nothing; a fault in the test script, fixed by waiting for hydration. (3) The live bypass check found that an IPv6 visitor could pick a new address in their /64 for each guest session; the API now counts IPv6 visitors by /64 (`visitor_address`), with tests
- **Caught by:** `tests/test_deploy.py` (14 tests; the per-visitor tests fail with the proxied-IP branch switched off), `web/src/proxy.test.ts` (6), and a live end-to-end run in headless Edge against https://mockmate-ruby-theta.vercel.app: register, sign in, cookie `Secure` + `httpOnly` + `SameSite=Lax` on the Vercel domain, three sessions while signed in, a streamed turn, 6/6 hidden tests, a report, account deletion; plus forged-header attempts through the site and straight to Cloud Run, all refused with 429
- **Decision:** opened as a pull request for a teammate to review and merge; deploys stay manual (`make deploy-api`, `make deploy-web`); no CI change
- **AGENTS.md change:** none needed
- **Cost:** one session; the live checks made two short model calls (one turn, one report) on the team key; Cloud Run scales to zero

### Entry 24 · Auto-deploy on merge to main (#82)
- **Task:** make a merge to `main` update the live site by itself: the API on Cloud Run when API files change, the web on Vercel when `web/` changes, with no key file and the least access that works
- **Delegated to:** Claude Code (Opus 5.5), with `docs/deploy.md`, ADR 0016, `.github/workflows/ci.yml` and the Vercel CI/CD guidance as context
- **Plan check:** the team agreed to the CI change first (AGENTS.md: ask before editing CI). I approved the plan before anything was created: keyless sign-in from GitHub limited to this repository's id on `main`; a separate `mockmate-deployer` with per-resource grants only (one image repository, one service, act-as the API's account); `ci.yml` untouched; each workflow runs its own tests before deploying and checks the live site after. I created the Vercel token (90 days); Jaba, as repository owner, added it as the `VERCEL_TOKEN` secret, turned on branch protection for `main`, and merged #81 first so that `main` already had the proxy before anything deployed it
- **Came back wrong:** (1) the first permission test ran before Google had applied the new grants, so it proved nothing; caught because the error was "failed to impersonate", not a deploy error, and redone after waiting. (2) The second test deployed the image from the old Cloud Build repository, which the deployer was deliberately not given; the image was copied into its own `mockmate` repository and the deploy then succeeded as the deployer (revision `00003`, settings and secrets kept). (3) The agent added `gha-creds-*.json` to `.dockerignore` and `.gitignore` so the sign-in step's credentials file can never reach an image or a commit
- **Caught by:** deploying as the deployer by impersonation before writing the workflow (works on `mockmate-api`; refused on the app's secrets and on another service); YAML checks of both workflows; the first real runs after merge (recorded in the pull request)
- **Decision:** opened as a pull request for a teammate to review and merge; the merge itself is the first live test
- **AGENTS.md change:** none needed
- **Cost:** one session; no model calls; GitHub Actions minutes are free for a public repository

### Entry 25 · Fix the failed web deploy and check the web in CI
- **Task:** the first `deploy-web` run after #82 failed at `npm run typecheck` with `src/app/layout.tsx(28,50): error TS2304: Cannot find name 'LayoutProps'` (run `50632687676`), so the site kept its previous version while `deploy-api` succeeded. Fix it, and make a pull request able to see web failures before they reach a deploy
- **Delegated to:** Claude Code (Opus 5.5), with the failed run's log, `.github/workflows/deploy-web.yml` and `ci.yml`, and `web/` as context
- **Plan check:** the human asked for the cause first, then for the web checks to be added to CI before any pull request, so the fix ships together with the check that would have caught it. `ci.yml` gets a separate `web` job rather than more steps in `test`, so the required `test` check and the golden set gate are untouched
- **Came back wrong:** nothing, after one wrong lead: `npm run typecheck` passed on the human's machine, because `LayoutProps` is a global type Next 16 generates into `web/.next/types/`, which is gitignored and only exists after `next dev` or `next build`. A fresh checkout reproduced the CI error exactly. `typecheck` now runs `next typegen` first. `ci.yml` had no web steps at all, which is why every PR was green
- **Caught by:** a clean `git worktree` checkout with no `.next/` and no `node_modules`, running the new `web` job's steps in order: `npm ci`, `npm test` (72 passed), `npm run lint`, `npm run typecheck` (route types generated, then `tsc` clean); `make test` (589 passed, 5 skipped)
- **Decision:** committed and pushed on `fix-web-typecheck` and opened as a pull request at the human's request, for a teammate to review and merge; merging it re-runs `deploy-web`. The agent did not merge
- **AGENTS.md change:** none. Editing CI configuration is on the "ask first" list, and the human asked for it in this session
- **Cost:** one session; no model calls

### Entry 26 · Production on Azure AI Foundry, so speech works live
- **Task:** the live site's speech (transcription and spoken replies) did not work. Production's API used OpenRouter, because `make deploy-api` set only `OPENROUTER_API_KEY` and no `LLM_PROVIDER`, while the team had moved to Azure AI Foundry locally. Switch production to Azure and make the deploy keep it
- **Delegated to:** Claude Code (Opus 5.5), with `.github/workflows/deploy-api.yml`, the `Makefile`'s `deploy-api` target, `docs/deploy.md`, `src/llm.py`'s provider selection and the live Cloud Run service's configuration as context
- **Plan check:** two parts, because `--set-env-vars` replaces every setting on each `make deploy-api`: change the live service now, and change the `Makefile` so the next deploy does not quietly put OpenRouter back. The human ran the two commands that read `.env` (the agent never reads it) to create `mockmate-azure-openai-api-key` and `mockmate-azure-openai-endpoint` in Secret Manager. The endpoint is stored as a secret too, so nothing about the Azure resource is written into the repo. The OpenRouter key stays as an unused fallback
- **Came back wrong:** nothing. Checked before relying on it: both secrets non-empty (lengths only, never printed) and the endpoint an `https://` URL; Azure's defaults in `src/llm.py` already include the speech models, so no model name had to be set
- **Caught by:** the live service itself, on revision `mockmate-api-00005-gcv` (same image, `--update-env-vars LLM_PROVIDER=azure`, `--update-secrets` for the two, every other setting kept): `/health/ready` ready on Postgres; grounded help answered with a citation in 2.6 s; a spoken WAV made with Windows text-to-speech transcribed by `gpt-4o-mini-transcribe` word for word at confidence 0.98 in 1.7 s; a `mode: voice` turn returned a 780 KB WAV from `gpt-audio-mini` in 5.3 s. The speech checks used temporary accounts, deleted afterwards with their sessions (204, 204), so no test data stayed in Neon. `make test`: 589 passed, 5 skipped
- **Decision:** the live change is done. The `Makefile` and `docs/deploy.md` change is committed, pushed and opened as a pull request at the human's request, for a teammate to review and merge; the agent did not merge
- **AGENTS.md change:** none
- **Cost:** one session; a handful of live calls (one help answer, one transcription, one voice turn)
