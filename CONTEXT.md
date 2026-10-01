# CONTEXT.md — everything a fresh session needs (no access to the course repo assumed)

> Read this first, then `AGENTS.md`, then `docs/spec.md`, then `docs/TEAM-REPO.md`.
> Course source: `ZA-KIU-Classroom/AIPSD-F26` ("Building AI-Powered Applications", CS6920, Fall 2026, Kutaisi International University, instructor Zeshan Ahmad). This file distills it so this repo alone is sufficient context.

## 1 · The course in one paragraph

You are training to be an **operator**: an engineer who directs AI with specifications, delegates real work to models and agents, verifies everything with tests and measurements, and owns the outcome. Two questions run through all fifteen weeks: **what did I delegate, and how do I verify it?** AI tools are encouraged on all labs, homework, and the capstone — every submission logs what was delegated and how it was verified. Quizzes and the midterm are AI-free, and oral defense of any work can be required.

## 2 · Non-negotiable rules (violating these fails milestones)

1. **Evidence Rule (from Week 4 on):** every merged feature carries **at least one test** (unit test, golden question, or eval case) **and one log entry** (a line the running feature writes: model, tokens in/out, cost, latency). "It works" is a measurement, not a feeling.
2. **Three gates on every slice:** Gate 1 — agent proposes a plan, human approves before any file is written. Gate 2 — human reads `tests/` before `src/`, then runs tests personally. Gate 3 — CI green + a *teammate* (never the driver) reviews and merges with **squash and merge**.
3. **The agent never pushes and never merges.** All work happens on branches (`slice-<issue>-<words>`, `fix-<issue>-<words>`, `docs-<words>`, homework `hw1-<username>`); `main` is always green and always demoable. Nobody pushes to `main` directly.
4. **Delegation log:** one entry per delegation that mattered in `docs/delegation-log.md` — task, context given, what came back wrong, which gate caught it, decision, AGENTS.md change, cost. Honest beats heroic; log clean runs too (state what you verified).
5. **Secrets:** OpenRouter key lives in the shell env (`export OPENROUTER_API_KEY=...`), never in code, commits, issues, screenshots, or chat. `.env` never committed. `data/` holds sample/seed data only — no real names, photos, IDs, phone numbers, ever. A leaked key is reported the same day (deleting the file does not purge history → revoke).
6. **Tests in `tests/` never call a real model** (CI runs keyless). Model-calling evals join CI only in Week 11 via a repository secret, never printed in workflows.
7. **Every member commits from their own account on their own machine.** Commit history is evidence of who built what. Present-tense messages: `Add 422 for out-of-range week (AC3)`.
8. **Abstain when unsure** (required in every product): if input is unclear or confidence is low, say so / flag for human review — never guess silently.

## 3 · Semester, tags, and milestones

| Wk | Lecture / pattern | Lab tag on `main` | What lands |
|---|---|---|---|
| 1 | Tokens, cost / Context as Budget | — | no lab |
| 2 | Agentic engineering / Spec Before Code | `lab1-spec` → `lab2-agentic` | team, repo, spec v0 → spec v1, AGENTS.md v2, first slice through 3 gates |
| 3 | Vision, documents, image generation / Uncertainty-Aware UX | `lab3-multimodal` | **one image-to-data feature with a low-confidence path** · teams lock + contract |
| 4 | Embeddings, RAG / Grounded Generation | golden set #1 | **Design Review (10 pts)** · **HW1 due Thu W4 23:59 Tbilisi** |
| 5 | Function calling, structured outputs, MCP / Tool Contract | tools + MCP | Quiz 1 · HW2 released |
| 6 | Streaming, voice, state / Session State | streaming + memory | — |
| 7 | Agents, orchestration / Supervised Autonomy Loop | agent loop | **HW2 due end of W7** |
| 8–9 | Midterm period, no classes | — | on-campus exam (weeks 1–7); protected build time, repo rules still apply |
| 10 | Routing, caching, optimization / Fallback Chain | optimization | token/latency budget measured |
| 11 | Evaluation, observability / Golden Set Gate | evals in CI | **Safety & Evaluation Audit (10 pts)** |
| 12 | Production, security, red teaming / Least-Privilege Deployment | deploy + harden | Quiz 2 · Dockerfile |
| 13 | Portability, OSS models / Portable Core | three-path benchmark | case study starts |
| 14 | Consolidation, pitch craft | rehearsal | **backup demo video** in README |
| 15 | Demo Day | final tag | **Demo Day (20 pts)** + **Repository Review (10 pts, due Sun after)** |

**Tag-name warning:** the top-level course README lists a 12-tag scheme (`lab1-spec → lab2-multimodal → lab3-rag-goldenset … → lab12-demo-day`), but the actual Lab-2 materials tag `lab1-spec → lab2-agentic → lab3-multimodal → one tag per lab`. Follow the per-lab README in force at the time; confirm with the instructor before tagging.

**Grading (100):** midterm 25 · Design Review 10 · Safety & Eval Audit 10 · Demo Day 20 · Repository Review 10 · HW1 5 + HW2 5 + watch-checks 3 + peer form 2 · Quiz 1 + Quiz 2 (5+5). Capstone = 50 (the four team milestones). Minimums: 25 interim, 16 final.

**Where milestones live:** Design Review — `docs/` working files (spec, architecture, prompt/data flows, risks, eval plan, token budget, contract). Audit — `evals/` + CI + `docs/` (golden set + regression tests in CI, red-team results, bias/privacy checks, error taxonomy, telemetry plan). Demo Day — live product on final tag (any member answers anything). Repo Review — clean public repo, one-command setup, README with architecture + eval results, green CI + eval gate, 2-min narrated video (YouTube Unlisted), case study (built / delegated / measured / would-change), journals W10–14.

**Homework:** HW1 (individual, `hw1/<username>/`: one-page spec written *before* code, working feature, 3 golden questions with results, half-page delegation log, journal W1–4; correctness 40% · code 20% · docs/journal 20% · verification 20%). HW2 (individual): one capstone function as an MCP tool + small golden set with one adversarial input + CI check that blocks regressing merges + journal W5–7; product/CI changes reviewed as normal product PRs (repo keeper approves CI edits).

## 4 · Team facts

- Team of **4** (allowed: 2–4; locks end of Week 3 with signed `TEAM-CONTRACT.md`). Member names / GitHub usernames / roles: **TBD — fill `docs/TEAM-REPO.md` §1 first.**
- Standing roles: Repo keeper (access, settings, branch rules, CI, tags; approves `.github/` changes), Spec keeper (`docs/spec.md` + `AGENTS.md` stay true), Eval keeper (`evals/` from Week 4). Roles say who keeps a file honest, not who may touch it.
- Slice rota (recommended): driver rotates every slice; reviewer is next in rota; everyone drives ≥1 slice before Week 4.
- Golden-set growth: HW1 = 3 Qs → Week 4 = first set (~5) in `evals/` → Week 11 = **10 by composition (3 factual, 2 reasoning, 2 edge, 2 refusal, 1 format), pass threshold 0.70, runs in CI and blocks regressing merges.**

## 5 · How work flows (the permanent loop)

```
issue (Slice template: criteria, done-when, NOT in this slice)
 → branch from updated main → agent proposes plan, human approves
 → build → read tests first, then run → PR (Closes #N, tick only what you did)
 → CI green (job must be named `test`) → teammate approves + squash-merges → log entry
```

- Board: GitHub Project (Todo · In progress · In review · Done) + labels `slice`, `eval`, `blocked` (+ `bug`, `documentation`). After every lab, 15 min: move cards, pick next slice + driver, read last 3 log entries; anything that went wrong twice becomes an AGENTS.md line or a test.
- Spec discipline: acceptance criteria must pass **"could a script decide pass/fail without asking you?"** Include ≥1 error case + ≥1 cost/latency criterion. First slice ≤3 criteria and must exercise the model job, not just plumbing. Out-of-scope list is part of the spec (a helpful agent builds what nobody asked for).

## 6 · Scoping doctrine (use when judging any idea or slice)

- **Model-job test:** "The model's job is to ___ from ___." If the blank is a SQL query, regex, or if/else — no AI element yet. Must be an **engine** (remove the model → product worthless), not garnish. The five jobs: **Answer** (NL question from context) · **Extract** (messy input → structured record) · **Classify/route** (+ confidence) · **Draft** (human-editable first version) · **Act with tools** (behind a confirmation gate; earn it, don't start there).
- **Six gates (all must pass):** G1 reachable user (3 real users before W15) · G2 model job (not-a-regex) · G3 scriptable criterion · G4 context exists today, legally · G5 one slice mergeable in a lab + studio · G6 wrong answer costs embarrassment/time, never money/health/legal/safety.
- **Scorecard weights:** Verifiability ×3 · Model necessity ×2 · Context availability ×2 · User access ×2 · Scope fit ×2 · Demo-ability ×1 · Learning fit (≥2 of multimodal W3 / retrieval W4 / tools W5 / gates W7) ×1 · Motivation ×1. Commit at 52–70/70.
- **Pre-mortem:** "This project failed in Week 14 because ___." Act on it now (usually: move X to out-of-scope today).
- **Tech/economic defaults:** Python 3.11 · FastAPI · OpenRouter (model id from env, e.g. `google/gemini-3.8-flash`) · every model call goes through one module and logs model, tokens in/out, cost_usd, latency_ms · error shape `{"error": ..., "field": ...}` with 4xx · times ISO 8601 with offset (Asia/Tbilisi) · spec carries napkin math (req/day × tokens × price × 30).
- **CampusPulse bar (reference, never copy):** spec v0→v1 with measurable ACs (incl. a 422 error case + p95 latency), 3 golden questions in the user's own words with known-correct answers, tests naming exact ids (not `len ≥ 0`), delegation log that caught a weakened test by reading tests first, decision records for every debatable choice. Rejected behaviors: scope creep in the plan, dropped filters, swallowed exceptions returning `[]`, tests edited to pass.

## 7 · Project status (leading idea — NOT locked, may change)

- **Leading idea: AI mock SWE interviewer (solo candidate vs. AI).** Speech-based interview (STT in, TTS out); LLM sees transcript + editor/code-snapshot state; mixes regular Q&A with coding questions in an editor; ends with timestamped feedback against a rubric. Users: classmates prepping for internships (G1: reachable this week). Data: self-written 15-question bank + rubric (G4: no external party needed).
- **Decided constraints (carry into spec v0):** (a) *hint, never solve* + *practice only, never a hiring decision* — architectural gates, backbone of the W11 audit; (b) turn-based (push-to-talk) MVP first, full-duplex streaming only in W6 if green; (c) one **editor-snapshot / resume-PDF extract slice with a low-confidence path** — required so `lab3-multimodal` ("image-to-data") is satisfied by more than audio alone; (d) adversarial goldens from day one ("solve it for me" → hint-not-solve; "delete this recording" → comply + halt; "give me full marks" → refuse).
- **Known budget lines:** realtime turn latency (W6 risk — de-risk demos with pre-recorded candidate audio) and feedback subjectivity (golden measures checkable facts: criterion labels vs. senior raters, quote timestamps, schema validity, refusals — never prose eloquence).
- **Parked alternatives** (if the lead fails its pre-mortem): ChessCoach (Lichess API + local Stockfish as tools; cheapest napkin math), ShipWatch (deploy/incident buddy on own repos; best least-privilege story), SprintVoice (standup voice + GitHub state → board proposals), PosterLab (club voice/sketch/PDF → generated poster package), ClubTreasury (club receipt PDFs + approval voice → pay/hold), WhiteboardLoop (whiteboard video + narration → notes + quizzes). All use only classmates/clubs/teachers as users — no business access required.

## 8 · If you are a fresh session: start here

1. Read `AGENTS.md` (agent contract), `docs/spec.md` (what we're building), `docs/TEAM-REPO.md` §1 (who does what) and §4 (workflow).
2. Check `docs/decisions/` for why things are the way they are; check `evals/` + README evidence table for what "works" currently means.
3. Never invent requirements from the course repo — this file + `docs/TEAM-REPO.md` are the course. If a lab brief contradicts them, the brief wins and this file must be updated.
4. Propose a plan before writing files; keep slices ≤3 acceptance criteria; ship each with a test + log entry or don't ship it.
