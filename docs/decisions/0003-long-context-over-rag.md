# 0003 · Ground with long context, not retrieval

**Date:** Week 4 · **Decided by:** team

**Context.** MockMate needs one grounded feature: questions about the rubric, hint policy or session rules answered from our own documents, or refused. The Week 4 lab offers two ways to ground: retrieval (chunk, embed, index, retrieve k chunks) or long context (put the whole corpus in the prompt). Our corpus measures **3,415 characters, about 850 tokens** across six short documents: the rubric, the hint policy, the practice-only notice, the session flow, and two bank descriptions.

**Decision.** Ground with long context. Send the whole corpus in the prompt and read the answer from it; do not build an index or embeddings for this feature.

**Alternatives.**
- **Retrieval (RAG).** Rejected for now. Its wins — a large or growing corpus, thousands of questions, per-source citation, per-user document filtering — do not apply to a corpus of 850 tokens. It also costs more at this size: see the arithmetic below.
- **No grounded feature at all.** Rejected: the Week 4 lab asks for one, and "answer about our own rules, or refuse" is genuinely useful to a candidate.

**Consequences.**
- Cost: stuffing 850 tokens plus ~300 of instructions and question, with 150 output tokens, costs `(1,150 / 1e6 × $0.75) + (150 / 1e6 × $3.75) ≈ $0.0014` per call. A RAG call at k = 5 with ~300-token chunks costs `(1,650 / 1e6 × $0.75) + (150 / 1e6 × $3.75) ≈ $0.0018`. Long context is **about 20% cheaper today**, not more expensive, and adds no embedding call or index to own.
- Crossover: the two are equal when the corpus plus instructions reach 1,650 input tokens, i.e. a corpus of about **1,350 tokens**. Past that, retrieval is cheaper. We set the working switch threshold at **5,000 corpus tokens** to leave headroom for prompt growth, and revisit earlier if the corpus passes ~1,350 tokens.
- Other switch triggers: hundreds of documents, a requirement to cite one specific document, or per-user document filtering. At that point retrieval earns its keep; the interface (question in, cited answer or refusal out) stays the same.
- We watch context length: at ~850 tokens "lost in the middle" is negligible, but if the corpus grows this decision is the first to re-open.
- Prices verified on OpenRouter, 19 October 2026: `google/gemini-3.8-flash` $0.75 in / $3.75 out per million (50% promotional through 31 December 2026; $1.50 / $7.50 after). The ratio between the two options is unchanged when the promotion ends.
