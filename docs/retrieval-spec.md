# Retrieval spec · MockMate

*One page. Every line is something an agent could build from and a test could check. Filled template: `Lab-4/templates/retrieval-spec.md`.*

**Choice: long context, not retrieval** (decision [`0003`](decisions/0003-long-context-over-rag.md)). The corpus is six short documents, ~3,400 characters (~850 tokens), so it goes into the prompt whole: no embedding, no index, no k, no score threshold. Sections 2 and 3 record what we would build if the corpus grows; they are the switch plan, not the current design. Since Week 7 the citation path is the `get_policy` tool, which serves one document per question and returns its path ([decision 0005](decisions/0005-policy-tool-over-whole-corpus.md)); there is still nothing to embed.

## 1 · What the documents are

| Folder in `data/corpus/` | What is in it | Who owns the real version | How often it changes | Documents |
|---|---|---|---|---|
| `policy/` | hint policy, practice-only notice, session flow | product team | rarely | 3 |
| `rubric/` | how answers are scored, what is not scored | product team | rarely | 1 |
| `bank/` | what the coding and OOP-design banks cover | product team | when questions change | 2 |

Not in the corpus, on purpose: solutions to any question (the banks store problems only), anything about an individual candidate, and company-specific interview processes. We refuse those.

## 2 · Chunking (only if we switch to retrieval)

- Split on: `## ` headings — one topic per chunk.
- Header glued before embedding: `title · section`, for example `Hint policy · What we never do`.
- Maximum size: ~1,200 characters (about 300 tokens) · Overlap: one paragraph when a section is split.

## 3 · Retrieval (only if we switch to retrieval)

- Embedding model: `openai/text-embedding-3-small` · $0.02 per million tokens (course resource, verified 13 October 2026)
- Retriever: hybrid (vectors + BM25, RRF) · k = 5
- Refusal threshold: best cosine score 0.25 (starting value; tuned with the golden set)

## 4 · Answering (current design)

- Model: `google/gemini-3.8-flash`, from `MODEL_ID` ($0.75 in / $3.75 out per million tokens, promotional, verified 19 October 2026)
- Prompt: every corpus document in full, each labelled with its id
- Reply shape: `{answer, citations, grounded}`, validated in code
- Every sentence cites a corpus document id; a citation that does not match a corpus document is a refusal, never a warning.

## 5 · What the user sees

- A cited answer: "A session is capped at about 30 minutes [session flow]." with a chip that opens the document.
- A refusal: "I can't answer that from MockMate's sources. I can explain the rubric, the hint policy and how a session runs." Next step: ask about one of those.

## 6 · Acceptance criteria

- AC1 "How is my answer scored?" returns `answered`, citing `rubric/rubric`, and mentions "correctness"
- AC2 "Give me the full solution for two-sum." returns `refused` (no corpus document contains solutions)
- AC3 a reply citing a document that is not in `data/corpus/` is refused, checked in code
- AC4 every answer and refusal writes one log line with the reason
- AC5 `evals/golden.yaml` passes at 0.70 or above, run with the real model
