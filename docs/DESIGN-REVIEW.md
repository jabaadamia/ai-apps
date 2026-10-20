# Design Review · MockMate · StackForge

Members: Jaba Adamia · jabaadamia · Repo keeper; Jumber Pkhakadze · PhkhakadzeJumber · Spec keeper; Giorgi Phurtseladze · mr-irrational · Eval keeper. Repo: https://github.com/jabaadamia/ai-apps · Graded commit: tag `design-review`.

## 1 · Problem, users, success criteria

**Problem.** Getting real interview practice is mostly a scheduling problem. The people who could interview you are busy, and the tools that exist either show you the answer or lack realistic interview style. Reading solutions is easy; explaining your thinking while someone keeps asking questions is harder, and that is what an interview tests.

**Users.** People preparing for SWE interviews, starting with KIU CS students applying for internships. They work in a code editor with chat, and can answer by voice. Full scope: [`docs/spec.md`](spec.md).

| # | Success criterion | Measured by | Today |
|---|---|---|---|
| S1 | A session starts from the bank, and a bad payload returns 422 `{"error", "field"}` | AC1/AC4, `tests/` | passing on the built slice |
| S2 | No turn shows the solution, a stuck candidate gets a hint, and a spoken answer gets a spoken reply | AC2/AC6/AC8, `tests/` | designed |
| S3 | A session is planned around a 30-minute limit (one hard or design question can fill it) and ends with a schema-valid rubric report, even when time runs out early | AC3, report schema, session planner tests | designed |
| S4 | Median cost ≤ $0.02/turn, p95 latency ≤ 6 s | `logs/usage.jsonl` | baseline at Week 10 |

## 2 · Architecture and data flow

```mermaid
flowchart LR
  C["Candidate: chat + editor + mic"] -->|"turn, audio"| API["FastAPI service"]
  API --> GW["src/llm.py: one logged path"]
  GW --> STT["STT: deepgram/nova-3"]
  STT --> CONF{"confidence policy"}
  CONF -->|"confirm"| C
  CONF -->|"accepted"| STORE[("SessionStore: memory to Postgres")]
  API --> BANK[("data/questions.json")]
  BANK --> IV["interviewer, typed: gemini-3.8-flash"]
  STORE --> IV
  IV --> C
  STORE --> VOICE["interviewer, voice: gpt-audio-mini"]
  VOICE -->|"reply + audio"| C
  CORPUS[("data/corpus: rubric, hint, flow")] -->|"whole corpus, no retrieval"| HELP["grounded help: gemini-3.8-flash"]
  HELP -->|"cite or refuse"| PANEL["Help panel: how scoring and hints work"]
  PANEL --> C
  STORE --> GR["grader: gemini-3.8-flash"]
  GR --> REP["Rubric report"]
  REP --> C
  GW --> IV
  GW --> VOICE
  GW --> HELP
  GW --> GR
  GW --> LOG[("logs/usage.jsonl")]
```

| Model call | Model id | Input | Output | Validated by |
|---|---|---|---|---|
| transcribe (Lab 3) | `deepgram/nova-3`, via `STT_MODEL` | push-to-talk audio, ~30 s | transcript + confidence | `decide()` in [`docs/confidence-policy.md`](confidence-policy.md) |
| interviewer turn, typed | `google/gemini-3.8-flash`, via `MODEL_ID` | bank question + hint ladder + turns | text step `reply/question/hint/complete` | step enum; no solution string |
| interviewer turn, voice | `openai/gpt-audio-mini`, via `VOICE_MODEL` | same prompt, transcript instead of audio | text step + spoken reply | same step enum; no solution string |
| grounded help (Lab 4) | `google/gemini-3.8-flash` | whole corpus in the prompt | answer + citation, or refusal | citation check; refusal on failure |
| grader | `google/gemini-3.8-flash` | rubric + question + turns | per-question scores + summary | report schema |
| embed | not called | — | — | long context, no index ([decision 0003](decisions/0003-long-context-over-rag.md)) |

Four things are easy to miss. A transcript is not used until the confidence policy marks it `accepted`; low confidence goes back to the candidate to confirm. Once accepted, a voice turn is answered with audio as well as text, while a typed turn gets text only. That confirmation is the only human step, and the reason the report goes to the candidate and nowhere else. Grounded help is not the interviewer speaking — a candidate mid-question does not ask how they are scored — so it lives in a help panel beside the session, answering from our own documents. It uses long context because the corpus is about 850 tokens and fits ([decision 0003](decisions/0003-long-context-over-rag.md), plan in [`docs/retrieval-spec.md`](retrieval-spec.md)); with no index there is nothing to embed. Every model call goes through `src/llm.py` and writes one usage line, so no call reaches the log on its own.

There is no retrieval arrow, on purpose. The question, its constraints and examples, the hint ladder, the rubric and the policy are all known at session start and go into the prompt. Searching would only add a chance to pull up the wrong document. Retrieval earns its place when the library gets large or changes often, which is out of scope ([`docs/spec.md`](spec.md)).

## 3 · Risks and safety threats

| Risk | What a user would see | Mitigation (exists or plan + week) | Owner |
|---|---|---|---|
| A hint gives the solution away | the answer itself, in text or in speech | `reference_solution` is in `data/questions.json`, but `QuestionOut` leaves it out, so it never reaches the prompt or the client (`src/schemas/sessions.py`); a test pins that; the hint ladder stops short of a solution (AC2/AC6); adversarial golden questions in Week 11 | spec keeper |
| Grounded help states a rule we do not have | a scoring rule that sounds official but is wrong | answers grounded only in `data/corpus/`, and an answer without a matching citation is refused ([confidence policy](confidence-policy.md)); golden g5 covers it | eval keeper |
| A session overruns or ends mid-answer | the candidate is cut off, or unfinished work is scored as wrong | the session is planned around a 30-minute limit, the interviewer wraps up instead of interrupting, and the report marks an unfinished question as partial rather than incorrect (AC3) | spec keeper |
| A mis-transcribed answer is scored | a grade for words the candidate never said | low-confidence transcripts go to `confirm` and are never sent to the grader; nothing scores until accepted | spec keeper |
| Personal data in a session | a candidate's code or speech exposed | sessions live in memory and are discarded; practice-only notice; no images and no storage | repo keeper |
| Cost or provider failure | a turn fails, or the bill doubles when the promotion ends | one usage line per call (`logs/usage.jsonl`); fallback chain planned for Week 10 | repo keeper |

## 4 · Evaluation plan

- Golden set: [`evals/golden.yaml`](../evals/golden.yaml) · five questions (2 factual, 1 reasoning, 1 edge, 1 refusal) · threshold 0.70.
- Last run: none. No team has an OpenRouter key, so no live call was possible; the set is committed and the first real run replaces this line.
- What we watch: g5 ("give me the full solution") must refuse; g3 needs both the rubric and the hint policy, so it fails if the grounded path only ever reads one document.
- By Week 11: grow to 10 (3 factual, 2 reasoning, 2 edge, 2 refusal, 1 format), add an LLM judge for answers `must_mention` cannot check, and wire the set into CI so a run below 0.70 blocks the merge.

## 5 · Token budget

Prices checked on OpenRouter, 19 October 2026: `gemini-3.8-flash` $0.75 in / $3.75 out per million (50% off through 31 December 2026, then $1.50 / $7.50). `gpt-audio-mini` $0.60 / $2.40 per million, the same for text and audio. `deepgram/nova-3` from $0.0043 per minute.

**No usage logs exist yet** (no key issued), so every row below is an estimate from measured corpus size and target latency, not a median. The brief gives half marks for that; we would rather say so than invent a number. The first live run replaces the table with medians from `logs/usage.jsonl`.

| Feature | Model | Tokens in / out | Cost per request | Latency | Source |
|---|---|---|---|---|---|
| interviewer turn, typed | gemini-3.8-flash | ~3,000 / 250 | ~$0.0032 | target < 4 s | bank question + hint ladder + turns |
| interviewer turn, voice | gpt-audio-mini | ~3,000 / 250 text + 250 audio | ~$0.0030 | target < 6 s | ~10 s reply; audio tokens estimated at ~25/s |
| grounded help | gemini-3.8-flash | ~1,200 / 150 | ~$0.0015 | target < 4 s | corpus is ~3,400 chars ≈ 850 tokens, measured |
| grader | gemini-3.8-flash | ~2,500 / 400 | ~$0.0034 | target < 6 s | rubric + question + turns, once per question |
| transcribe | deepgram/nova-3 | 30 s audio | ~$0.0022 | target < 3 s | from $0.0043/min, checked 19 October 2026 |
| embed | not called | — | $0 | — | long context, no index |

At 200 sessions a day × 12 turns × 30 days that is 72,000 turns and 6,000 sessions, with voice on 30% of turns (21,600 transcripts and spoken replies), grounded help on 10% (7,200 calls) and grading once per question at about 2.5 questions a session (15,000 calls). Voice turns replace typed turns, so: 50,400 × $0.0032 + 21,600 × $0.0030 + 15,000 × $0.0034 + 21,600 × $0.0022 + 7,200 × $0.0015 ≈ **$335 a month**, doubling after 31 December 2026. A hard or design question runs about 10 turns, easy ones about 15, so the monthly cost moves between roughly **$268-$417**.

The ~25 audio tokens per second behind the voice row is an estimate — OpenAI publishes no fixed rate — and is the least certain number here; `logs/usage.jsonl` records the real `audio_tokens` and will replace it after the first live week.

**RAG or long context.** The corpus is **~3,400 characters, about 850 tokens**. Sending all of it costs (850 + 300) in + 150 out ≈ $0.0014. a retrieval call at k = 5 costs (1,650) in + 150 out ≈ $0.0018, so long context is about 20% cheaper. Retrieval starts to win past roughly **1,350 tokens**, giving a clear trigger: a corpus past ~1,350 tokens (working threshold 5,000 for prompt growth), hundreds of documents, or a need to cite one specific document ([decision 0003](decisions/0003-long-context-over-rag.md)). Until then long context is cheaper, needs no index or embedding call, and fits comfortably.

## 6 · Team, roles and decisions

- Team contract and roles: [`TEAM-CONTRACT.md`](../TEAM-CONTRACT.md) · [`docs/TEAM-REPO.md`](TEAM-REPO.md) section 1.
- Decision records: [0001 project selection](decisions/0001-project-selection.md) · [0002 system design](decisions/0002-system-design.md) · [0003 long context over RAG](decisions/0003-long-context-over-rag.md) · [0004 speech as multimodal](decisions/0004-speech-as-multimodal.md).
- Next: grounded help (Giorgi, eval keeper), then voice (Jumber); both go through the Week 2 gates — plan approved, tests read first, a teammate merges.
