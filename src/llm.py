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
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"



def env(name: str, default: str) -> str:
    """A setting from the environment. Set but empty (`MODEL_ID=` in .env) counts as unset."""
    return os.environ.get(name) or default


# Models come from the environment (AGENTS.md); these defaults match docs/spec.md.
MODEL_ID = env("MODEL_ID", "google/gemini-3.8-flash")
VOICE_MODEL = env("VOICE_MODEL", "openai/gpt-audio-mini")
STT_MODEL = env("STT_MODEL", "deepgram/nova-3")

USAGE_LOG = Path(os.environ.get("MOCKMATE_USAGE_LOG", "logs/usage.jsonl"))

# A turn answers in ~250 output tokens (docs/spec.md); the cap stops one reply from
# spending the budget.
MAX_TOKENS = int(os.environ.get("MOCKMATE_MAX_TOKENS", "1024"))

# How hard a thinking model may think before an interviewer reply. Measured on gemini-3.8-flash
# in Week 9: with the provider default, a two-sentence reply spent ~1,000 output tokens thinking,
# took 8-11 s to its first token, and one reply hit MAX_TOKENS mid-sentence. "low" is sent as
# OpenRouter's `reasoning.effort`; set MOCKMATE_REASONING_EFFORT=none to send nothing.
REASONING_EFFORT = env("MOCKMATE_REASONING_EFFORT", "low")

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


def log_usage(resp, latency_ms: int = 0, kind: str = "chat", **extra) -> dict:
    """One line per model call. No prompt text, no key, no personal data.

    `extra` carries numbers only: `ttft_ms` for a stream (docs/decisions/0008).
    """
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
        **extra,
    }
    USAGE_LOG.parent.mkdir(parents=True, exist_ok=True)
    with USAGE_LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(line) + "\n")
    return line


def reasoning_body() -> dict:
    """The extra request field that caps thinking for interviewer calls, or nothing."""
    if REASONING_EFFORT.lower() in {"none", "off", ""}:
        return {}
    return {"extra_body": {"reasoning": {"effort": REASONING_EFFORT}}}


def complete_tools(messages: list[dict], tools: list[dict] | None = None,
                   model: str | None = None) -> dict:
    """One model turn that may ask for tools. The model only ASKS; src/act.py decides.

    Returns {"content", "tool_calls": [{"id", "name", "arguments"}], "reasoning_details",
    "finish_reason"}. finish_reason "length" means the reply was cut off at MAX_TOKENS.
    """
    kwargs: dict = {"model": model or MODEL_ID, "messages": messages,
                   "temperature": 0, "max_tokens": MAX_TOKENS, **reasoning_body()}
    if tools:
        kwargs["tools"] = tools
        kwargs["tool_choice"] = "auto"
    t0 = time.perf_counter()
    resp = get_client().chat.completions.create(**kwargs)
    log_usage(resp, latency_ms=ms_since(t0))
    choice = resp.choices[0]
    message = choice.message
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
        "finish_reason": getattr(choice, "finish_reason", None),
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


# ---------------------------------------------------------------- Week 6: streaming

def usage_numbers(usage) -> tuple[int, int, float | None]:
    """tokens in, tokens out and the provider's cost from a usage object (or None)."""
    if usage is None:
        return 0, 0, None
    return (getattr(usage, "prompt_tokens", 0) or 0,
            getattr(usage, "completion_tokens", 0) or 0,
            _provider_cost(usage))


class Stream:
    """One model round, streamed (docs/decisions/0008-stream-sentences-after-the-guard.md).

    Iterate it for text pieces as they arrive. Afterwards read .text, .tool_calls,
    .reasoning_details, .ttft_ms and .usage. The model may ask for tools mid-stream: the
    fragments arrive keyed by index and are stitched here; src/act.py decides whether anything
    runs, through the same gates as a non-streamed call.

    Usage is logged once per stream, after the last chunk, with time to first token. The log
    line is written even when the model asked for a tool and wrote no text (ttft_ms is then null).

    Nothing here is safe to show a candidate: a turn's text goes through
    src/services/guard.SentenceGate before it leaves the server.
    """

    def __init__(self, messages: list[dict], tools: list[dict] | None = None,
                 model: str | None = None):
        self.messages, self.tools = messages, tools or []
        self.model = model or MODEL_ID
        self.text = ""
        self.tool_calls: list[dict] = []
        self.reasoning_details: list | None = None
        self.ttft_ms: int | None = None
        self.usage = None
        self.finish_reason: str | None = None     # "length": cut off at MAX_TOKENS

    def __iter__(self):
        t0 = time.perf_counter()
        parts: dict[int, dict] = {}
        model = self.model
        try:
            for chunk in self._chunks():
                model = getattr(chunk, "model", None) or model
                if getattr(chunk, "usage", None) is not None:      # OpenRouter: the last chunk
                    self.usage = chunk.usage
                choices = getattr(chunk, "choices", None) or []
                delta = choices[0].delta if choices else None
                if choices and getattr(choices[0], "finish_reason", None):
                    self.finish_reason = choices[0].finish_reason
                if delta is None:
                    continue
                details = (getattr(delta, "model_extra", None) or {}).get("reasoning_details")
                if details:                                         # Gemini 3 sends it in pieces
                    self.reasoning_details = (self.reasoning_details or []) + list(details)
                for tc in getattr(delta, "tool_calls", None) or []:
                    p = parts.setdefault(tc.index, {"id": "", "name": "", "arguments": ""})
                    p["id"] = tc.id or p["id"]
                    if tc.function is not None:
                        p["name"] = tc.function.name or p["name"]
                        p["arguments"] += tc.function.arguments or ""
                if delta.content:
                    if self.ttft_ms is None:
                        self.ttft_ms = ms_since(t0)                 # the number the user feels
                    self.text += delta.content
                    yield delta.content
        finally:
            self.tool_calls = [
                {"id": p["id"], "name": p["name"], "arguments": p["arguments"] or "{}"}
                for _, p in sorted(parts.items())
            ]
            log_usage(SimpleNamespace(model=model, usage=self.usage),
                      latency_ms=ms_since(t0), kind="stream", ttft_ms=self.ttft_ms)

    def _chunks(self):
        kwargs: dict = {"model": self.model, "messages": self.messages, "temperature": 0,
                        "max_tokens": MAX_TOKENS, "stream": True,
                        "stream_options": {"include_usage": True}, **reasoning_body()}
        if self.tools:
            kwargs["tools"] = self.tools
            kwargs["tool_choice"] = "auto"
        yield from get_client().chat.completions.create(**kwargs)


def stream(messages: list[dict], tools: list[dict] | None = None,
           model: str | None = None) -> Stream:
    """One streamed model round. Nothing is sent to the provider until it is iterated."""
    return Stream(messages, tools, model)
