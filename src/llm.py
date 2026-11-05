"""The only file that talks to a model.

Every call goes through here so that every call writes one line to logs/usage.jsonl:
model, tokens in and out, cost_usd, latency_ms (AGENTS.md, AC5).

Cost is read from the response (`usage.cost`, the amount the provider charged) and logged
unchanged; a response that carries no cost logs null. Every call is capped by MAX_TOKENS.

The client is built lazily: importing this module needs no key.
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

# Models come from the environment (AGENTS.md); these defaults match docs/spec.md.
MODEL_ID = os.environ.get("MODEL_ID", "google/gemini-3.8-flash")
VOICE_MODEL = os.environ.get("VOICE_MODEL", "openai/gpt-audio-mini")
STT_MODEL = os.environ.get("STT_MODEL", "deepgram/nova-3")

USAGE_LOG = Path(os.environ.get("MOCKMATE_USAGE_LOG", "logs/usage.jsonl"))

# A turn answers in ~250 output tokens (docs/spec.md); the cap stops one reply from
# spending the budget.
MAX_TOKENS = int(os.environ.get("MOCKMATE_MAX_TOKENS", "1024"))

# Every timestamp carries the product timezone offset (AGENTS.md).
TBILISI = ZoneInfo("Asia/Tbilisi")

_client: OpenAI | None = None


def now() -> str:
    """An ISO 8601 timestamp in the product's timezone, e.g. 2026-11-05T14:03:11+04:00."""
    return datetime.now(TBILISI).isoformat(timespec="seconds")


def ms_since(t0: float) -> int:
    return int((time.perf_counter() - t0) * 1000)


def get_client() -> OpenAI:
    """Built on first use, so importing this module needs no key."""
    global _client
    if _client is None:
        key = os.environ.get("OPENROUTER_API_KEY")
        if not key:
            raise RuntimeError(
                "OPENROUTER_API_KEY is not set: export it, or put it in .env (see .env.example)"
            )
        _client = OpenAI(base_url=OPENROUTER_BASE_URL, api_key=key)
    return _client


def _provider_cost(usage) -> float | None:
    """What the provider says it charged, or None. Never a guess."""
    if usage is None:
        return None
    value = getattr(usage, "cost", None)
    if value is None:
        value = (getattr(usage, "model_extra", None) or {}).get("cost")
    try:
        return None if value is None else round(float(value), 6)
    except (TypeError, ValueError):
        return None


def log_usage(resp, latency_ms: int = 0, kind: str = "chat") -> dict:
    """One line per model call. No prompt text, no key, no personal data."""
    usage = getattr(resp, "usage", None)
    cost = _provider_cost(usage)
    line = {
        "ts": now(),
        "kind": kind,
        "model": getattr(resp, "model", None) or MODEL_ID,
        "tokens_in": getattr(usage, "prompt_tokens", 0) or 0,
        "tokens_out": getattr(usage, "completion_tokens", 0) or 0,
        "cost_usd": cost,                                   # `usage.cost`: credits, USD 1:1
        "cost_source": "provider" if cost is not None else "unknown",
        "latency_ms": latency_ms,
    }
    USAGE_LOG.parent.mkdir(parents=True, exist_ok=True)
    with USAGE_LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(line) + "\n")
    return line


def complete_tools(messages: list[dict], tools: list[dict] | None = None,
                   model: str | None = None) -> dict:
    """One model turn that may ask for tools. The model only ASKS; src/act.py decides.

    Returns {"content", "tool_calls": [{"id", "name", "arguments"}], "reasoning_details"}.
    """
    kwargs: dict = {"model": model or MODEL_ID, "messages": messages,
                   "temperature": 0, "max_tokens": MAX_TOKENS}
    if tools:
        kwargs["tools"] = tools
        kwargs["tool_choice"] = "auto"
    t0 = time.perf_counter()
    resp = get_client().chat.completions.create(**kwargs)
    log_usage(resp, latency_ms=ms_since(t0))
    message = resp.choices[0].message
    calls = [
        {"id": c.id, "name": c.function.name, "arguments": c.function.arguments or "{}"}
        for c in (message.tool_calls or [])
    ]
    extra = getattr(message, "model_extra", None) or {}
    return {
        "content": message.content,
        "tool_calls": calls,
        # Gemini 3 rejects the next turn unless its reasoning is echoed back (see act.as_assistant)
        "reasoning_details": extra.get("reasoning_details"),
    }


def complete(messages: list[dict], model: str | None = None,
             schema: dict | None = None) -> dict:
    """One typed turn: text, or parsed JSON when a schema is given. Returns {"content", "data"}."""
    kwargs: dict = {"model": model or MODEL_ID, "messages": messages,
                   "temperature": 0, "max_tokens": MAX_TOKENS}
    if schema is not None:
        kwargs["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": "reply", "schema": schema, "strict": True},
        }
    t0 = time.perf_counter()
    resp = get_client().chat.completions.create(**kwargs)
    log_usage(resp, latency_ms=ms_since(t0))
    content = resp.choices[0].message.content or ""
    return {"content": content, "data": json.loads(content) if schema is not None else None}
