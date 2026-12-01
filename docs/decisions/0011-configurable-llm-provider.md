# 0011 · Configurable LLM provider (OpenRouter + Azure AI Foundry) and estimated cost logging

**Date:** 2026-12-01 · **Decided by:** team

**Context.** MockMate was originally configured solely for OpenRouter (`google/gemini-3.8-flash`, `openai/gpt-audio-mini`, `deepgram/nova-3`). OpenRouter credits are exhausted while the team has Azure AI Foundry credits available. Google Gemini and Deepgram are not hosted natively on Azure AI Foundry, whereas Azure AI Foundry hosts OpenAI's `gpt-6-luna` ($0.10 in / $0.50 out per 1M tokens), `gpt-audio-mini` (audio-in/audio-out), and `gpt-4o-mini-transcribe` (~$0.27/hr). Additionally, Azure responses omit OpenRouter's custom `usage.cost` field, and Azure `/audio/transcriptions` requires the deployment-scoped `AzureOpenAI` endpoint rather than `/openai/v1/`.

**Decision.**
- Keep **OpenRouter** as the default (`LLM_PROVIDER=openrouter`) so existing configs and tests remain unchanged, and add **Azure AI Foundry** (`LLM_PROVIDER=azure`) behind `src/llm.py` using the already-installed `openai` SDK (`OpenAI` at `{endpoint}/openai/v1/` for chat/voice, `AzureOpenAI` for `/audio/transcriptions`). No new dependency.
- Resolve provider defaults when `MODEL_ID` / `VOICE_MODEL` / `STT_MODEL` are unset:
  - `openrouter`: `google/gemini-3.8-flash`, `openai/gpt-audio-mini`, `deepgram/nova-3`
  - `azure`: `gpt-6-luna`, `gpt-audio-mini`, `gpt-4o-mini-transcribe`
- Translate reasoning-effort parameters per provider (`extra_body.reasoning.effort` on OpenRouter vs top-level `reasoning_effort` on Azure reasoning models only).
- Cost logging hierarchy in `log_usage()`:
  1. Provider-reported `usage.cost` → `cost_source: "provider"` (OpenRouter, never adjusted).
  2. Rate-table fallback when `LLM_PROVIDER=azure` or `MOCKMATE_COST_RATES_JSON` supplies a rate → `cost_source: "estimated"`.
  3. Otherwise `cost_usd: null`, `cost_source: "unknown"`.

**Alternatives.**
- **Replace OpenRouter with Azure permanently.** Rejected: breaks portability (Week 13) and existing team/grader OpenRouter setups.
- **Log `cost_usd: null` on Azure.** Rejected: makes Week 10 cost-budget measurements (`median <= $0.02/turn`) blind on Azure.
- **Add LiteLLM as a proxy dependency.** Rejected: violates the minimal-dependency principle when the `openai` SDK already supports both providers natively.

**Consequences.**
- Switching providers is a `.env` / environment-variable change only; zero application code outside `src/llm.py` knows which provider is active.
- `logs/usage.jsonl` distinguishes exact provider billing (`provider`) from list-price estimates (`estimated`), keeping the audit trail honest.
- Every live voice and STT call passes through `src/llm.py` and logs one telemetry line.
