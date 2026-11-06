# 0005 · Policy questions go through a tool, not through the whole corpus in the prompt

**Date:** Week 7 · **Decided by:** jabaadamia (HW2), reviewed like any product change

**Context.** AC7 asks for grounded help: a question about the rubric, the hint policy or the session rules is answered with a citation to a `data/corpus/` document, or refused, and a citation that does not match a corpus document is refused **in code**. `docs/decisions/0003-long-context-over-rag.md` chose long context for this feature and listed its switch triggers; one of them is a *"requirement to cite one specific document"*. AC7 is that requirement. The corpus is six Markdown files, 4,094 characters, about 1,000 tokens — small enough that size was never the question.

**Decision.** `get_policy(topic)` returns one document's text plus its repo path, with `topic` a fixed set of six values that selects a constant path in code. The whole corpus is no longer stuffed into the prompt. There is still no index, no embeddings and no similarity search.

**Alternatives.**
- **Keep the whole corpus in the system prompt.** Rejected on provenance, not size. Text that arrives in a prompt has no identity: the model writes the citation from memory, and `data/corpus/hint-policy.md` is a plausible string that is not a file. A citation a model can invent is not a citation code can check, so AC7's "refused in code" has nothing to check against. Cost is the weaker argument, but it points the same way: ~1,000 extra input tokens on every turn of every session, against one document (~150–1,100 characters) only on the turns that ask.
- **Retrieval over the corpus (RAG).** Still rejected. Six documents do not need an index, and the acceptance criterion needs an exact file, not a best-matching chunk. Retrieval would answer "which chunk is closest"; the tool answers "which document did the server read".
- **A tool per document (`get_rubric`, `get_hint_policy`, …).** Rejected: six entries in the registry and six contracts to keep in step with six files, for one behaviour. One `topic` enum is one contract and one body, and the schema already lists the valid values for the model.
- **Return the whole corpus with each call.** Rejected: it rebuilds the stuffing problem inside the result and makes the citation ambiguous — one `source` field cannot honestly name six files.

**Consequences.**
- A citation is a value the server produced: `source` is one of six paths in `src/tools.POLICY_DOCS`, so "does this cite a real document" is a set-membership check on data, not a judgement about prose. `tests/test_policy.py` pins the six topics to the six files and asserts every `source` resolves to a file under `data/corpus/`.
- A topic is never joined to a path. The model's string indexes a dict; `../../data/questions.json` is not a key, so it is refused by the enum before the body runs. Path traversal through this tool has no surface to attack.
- The model loses one thing: it can no longer answer a policy question it has not looked up. That is intended — a grounded answer either comes with a document we served or it is a refusal. An unasked question costs one extra round trip (the model must call the tool before it answers), which counts against AC7's p95 ≤ 6 s budget; the turn loop caps tool rounds at three (`src/act.py`).
- The corpus is now a live dependency: a document renamed or deleted makes its topic refuse with "the rubric policy document is missing", which the golden set on `main` would catch. The four documents are the only ones offered; `data/questions.json` is not a policy document and is not in the enum.
- Watch: if the corpus grows past a few thousand tokens **and** questions stop mapping to whole documents, 0003's retrieval option re-opens on its original terms. The interface (a topic in, a cited document or a refusal out) would survive that change; only the lookup would.
