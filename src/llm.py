"""The only file that talks to a model.

Every call goes through here so that every call writes one line to logs/usage.jsonl (and optional
durable sinks via src/telemetry.py): model, tokens in and out, cost_usd, latency_ms (AGENTS.md, AC5).

Provider behavior is encapsulated behind `_Provider` strategies selected by `LLM_PROVIDER`:
  - `openrouter` (default): OpenRouter (`OPENROUTER_API_KEY`).
  - `azure`: Azure AI Foundry / Azure OpenAI (`AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`).

Cost priority:
  1. Provider-reported `usage.cost` (OpenRouter) -> `cost_source: "provider"`.
  2. Explicit `MOCKMATE_COST_RATES_JSON` or provider default rate table -> `cost_source: "estimated"`.
  3. Otherwise `cost_usd: null`, `cost_source: "unknown"`.

Streaming (`stream()`, docs/decisions/0008) goes through the same provider parameters and the same
cost resolution, and logs one line per stream with `ttft_ms`.

Clients are built lazily: importing this module needs no key.
"""
from __future__ import annotations

import io
import json
import math
import os
import re
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, ClassVar, Protocol
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from openai import AzureOpenAI, OpenAI

from src import telemetry

load_dotenv()

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_AZURE_API_VERSION = "2025-03-01-preview"

# Built-in Global Standard USD rates for Azure AI Foundry models (per 1M tokens, or per minute
# for STT). Used only when the active provider enables default estimates (Azure) or overridden
# via `MOCKMATE_COST_RATES_JSON`.
DEFAULT_COST_RATES: dict[str, dict[str, float]] = {
    "gpt-6-luna": {"in": 0.10, "out": 0.50},
    "gpt-4o": {"in": 2.50, "out": 10.00},
    "gpt-5-mini": {"in": 0.25, "out": 2.00},
    "gpt-4.1-mini": {"in": 0.40, "out": 1.60},
    "gpt-audio-mini": {"in": 0.60, "out": 2.40, "audio_in": 10.00, "audio_out": 20.00},
    "gpt-4o-mini-transcribe": {"per_minute": 0.0045},
    "gpt-4o-transcribe": {"per_minute": 0.006},
    "whisper": {"per_minute": 0.006},
    "whisper-1": {"per_minute": 0.006},
}

_MODEL_ENV_KEYS = {
    "model": "MODEL_ID",
    "voice": "VOICE_MODEL",
    "stt": "STT_MODEL",
    "judge": "JUDGE_MODEL",
}
_REASONING_PREFIXES = ("gpt-6", "gpt-5", "o1", "o3", "o4")
_THINKING_CHAT_PREFIXES = ("kimi-k2",)
_DATE_SUFFIX = re.compile(r"-\d{4}-\d{2}-\d{2}$")

USAGE_LOG = Path((os.environ.get("MOCKMATE_USAGE_LOG") or "").strip() or "logs/usage.jsonl")
MAX_TOKENS = int((os.environ.get("MOCKMATE_MAX_TOKENS") or "").strip() or "1024")
TBILISI = ZoneInfo("Asia/Tbilisi")


def env(name: str, default: str = "") -> str:
    """Read an environment variable; an empty string (`MODEL_ID=` in .env) counts as unset."""
    return (os.environ.get(name) or "").strip() or default


def _reasoning_effort() -> str | None:
    effort = env("MOCKMATE_REASONING_EFFORT", "none").lower()
    return None if effort in {"none", "off", ""} else effort


# ---------------------------------------------------------------- provider strategies


class _Provider(Protocol):
    name: str
    defaults: ClassVar[dict[str, str]]
    uses_default_cost_rates: bool

    def build_client(self) -> OpenAI: ...
    def build_audio_client(self) -> Any: ...
    def completion_params(self, model: str, *, has_tools: bool = False) -> dict[str, Any]: ...


@dataclass(frozen=True)
class OpenRouterProvider:
    name: str = "openrouter"
    uses_default_cost_rates: bool = False
    defaults: ClassVar[dict[str, str]] = {
        "model": "google/gemini-3.8-flash",
        "voice": "openai/gpt-audio-mini",
        "stt": "deepgram/nova-3",
        "judge": "anthropic/claude-haiku-5.5",
    }

    def build_client(self) -> OpenAI:
        key = os.environ.get("OPENROUTER_API_KEY")
        if not key:
            raise RuntimeError(
                "OPENROUTER_API_KEY is not set: export it, or put it in .env (see .env.example)"
            )
        return OpenAI(base_url=OPENROUTER_BASE_URL, api_key=key)

    def build_audio_client(self) -> OpenAI:
        return get_client()

    def completion_params(self, model: str, *, has_tools: bool = False) -> dict[str, Any]:
        params: dict[str, Any] = {"temperature": 0, "max_tokens": MAX_TOKENS}
        effort = _reasoning_effort()
        if effort is not None:
            params["extra_body"] = {"reasoning": {"effort": effort}}
        return params


@dataclass(frozen=True)
class AzureFoundryProvider:
    name: str = "azure"
    uses_default_cost_rates: bool = True
    defaults: ClassVar[dict[str, str]] = {
        "model": "gpt-6-luna",
        "voice": "gpt-audio-mini",
        "stt": "gpt-4o-mini-transcribe",
        "judge": "Kimi-K2.6",
    }

    @staticmethod
    def _credentials() -> tuple[str, str]:
        endpoint = env("AZURE_OPENAI_ENDPOINT")
        key = os.environ.get("AZURE_OPENAI_API_KEY")
        if not endpoint or not key:
            raise RuntimeError(
                "AZURE_OPENAI_ENDPOINT and AZURE_OPENAI_API_KEY must be set when "
                "LLM_PROVIDER=azure (see .env.example)"
            )
        return endpoint.rstrip("/"), key

    @staticmethod
    def _is_reasoning_model(model: str) -> bool:
        return model.lower().split("/")[-1].startswith(_REASONING_PREFIXES)

    def build_client(self) -> OpenAI:
        endpoint, key = self._credentials()
        base_url = f"{endpoint}/" if endpoint.endswith("/openai/v1") else f"{endpoint}/openai/v1/"
        return OpenAI(base_url=base_url, api_key=key)

    def build_audio_client(self) -> AzureOpenAI:
        endpoint, key = self._credentials()
        return AzureOpenAI(
            azure_endpoint=endpoint,
            api_key=key,
            api_version=env("AZURE_OPENAI_API_VERSION", DEFAULT_AZURE_API_VERSION),
        )

    def completion_params(self, model: str, *, has_tools: bool = False) -> dict[str, Any]:
        if self._is_reasoning_model(model):
            params: dict[str, Any] = {"max_completion_tokens": MAX_TOKENS}
            if has_tools:
                # Azure `/openai/v1/chat/completions` rejects tools on GPT-6/reasoning models
                # unless reasoning_effort is explicitly set to "none".
                params["reasoning_effort"] = "none"
            else:
                # Forward explicit "none" by default so Azure reasoning models don't exhaust
                # max_completion_tokens on internal thinking during structured JSON calls.
                params["reasoning_effort"] = _reasoning_effort() or "none"
            return params
        params = {"temperature": 0, "max_tokens": MAX_TOKENS}
        if model.lower().split("/")[-1].startswith(_THINKING_CHAT_PREFIXES):
            # Kimi-K2 models default to thinking mode on Azure Foundry and can exhaust MAX_TOKENS
            # before emitting JSON unless reasoning_effort is explicitly forwarded.
            params["reasoning_effort"] = _reasoning_effort() or "none"
        return params


_PROVIDERS: dict[str, _Provider] = {
    "openrouter": OpenRouterProvider(),
    "azure": AzureFoundryProvider(),
}

_client: OpenAI | None = None
_audio_client: Any = None


def _active_provider() -> _Provider:
    name = env("LLM_PROVIDER", "openrouter").lower()
    provider = _PROVIDERS.get(name)
    if provider is None:
        raise RuntimeError(
            f"Unsupported LLM_PROVIDER={name!r}: expected one of {sorted(_PROVIDERS)}"
        )
    return provider


def get_provider() -> str:
    """Active LLM provider name (`openrouter` or `azure`)."""
    return _active_provider().name


def resolve_model(role: str, explicit: str | None = None) -> str:
    """Resolve model/deployment name from explicit override -> env var -> provider default."""
    if role not in _MODEL_ENV_KEYS:
        raise ValueError(f"Unknown model role {role!r}: expected one of {sorted(_MODEL_ENV_KEYS)}")
    if explicit:
        return explicit
    return env(_MODEL_ENV_KEYS[role]) or _active_provider().defaults[role]


def reset_clients() -> None:
    """Reset cached SDK clients (used in tests or when switching provider env vars)."""
    global _client, _audio_client
    _client = None
    _audio_client = None


def now() -> str:
    """An ISO 8601 timestamp in the product's timezone, e.g. 2026-11-05T14:03:11+04:00."""
    return datetime.now(TBILISI).isoformat(timespec="seconds")


def ms_since(t0: float) -> int:
    return int((time.perf_counter() - t0) * 1000)


def get_client() -> OpenAI:
    """Built on first use, so importing this module needs no key."""
    global _client
    if _client is None:
        _client = _active_provider().build_client()
    return _client


def get_audio_client():
    """Audio transcription client (deployment-scoped AzureOpenAI on Azure)."""
    global _audio_client
    if _audio_client is None:
        _audio_client = _active_provider().build_audio_client()
    return _audio_client


# ---------------------------------------------------------------- cost & usage logging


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


def _custom_rates() -> dict[str, dict[str, float]]:
    raw = env("MOCKMATE_COST_RATES_JSON")
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"MOCKMATE_COST_RATES_JSON is not valid JSON: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ValueError("MOCKMATE_COST_RATES_JSON must be a JSON object mapping model names to rates")
    return parsed


def _lookup_rate(model_name: str, *, allow_defaults: bool) -> dict[str, float] | None:
    short = model_name.split("/")[-1]
    candidates = (model_name, short, _DATE_SUFFIX.sub("", short))
    tables = (_custom_rates(), DEFAULT_COST_RATES) if allow_defaults else (_custom_rates(),)
    for table in tables:
        for key in candidates:
            if key in table:
                return table[key]
    return None


def _audio_tokens_out(usage) -> int | None:
    details = getattr(usage, "completion_tokens_details", None) if usage is not None else None
    val = getattr(details, "audio_tokens", None) if details is not None else None
    return int(val) if isinstance(val, (int, float)) and val > 0 else None


def _estimated_cost(model_name: str, usage, duration_s: float | None = None) -> float | None:
    """Estimate USD cost when provider omits usage.cost (Azure or explicit rate config)."""
    rate = _lookup_rate(model_name, allow_defaults=_active_provider().uses_default_cost_rates)
    if rate is None:
        return None
    if "per_minute" in rate:
        if duration_s is None or duration_s < 0:
            return None
        return round((duration_s / 60.0) * rate["per_minute"], 6)
    if usage is None:
        return None
    tokens_in = getattr(usage, "prompt_tokens", 0) or 0
    tokens_out = getattr(usage, "completion_tokens", 0) or 0
    audio_out = _audio_tokens_out(usage) or 0
    text_out = max(tokens_out - audio_out, 0)
    usd = (
        (tokens_in / 1_000_000.0) * rate.get("in", 0.0)
        + (text_out / 1_000_000.0) * rate.get("out", 0.0)
        + (audio_out / 1_000_000.0) * rate.get("audio_out", rate.get("out", 0.0))
    )
    return round(usd, 6)


def _resolve_cost(model_name: str, usage, duration_s: float | None = None
                  ) -> tuple[float | None, str]:
    """(cost_usd, cost_source) by the priority in the module docstring. Shared by the usage log
    and a stream's `done` event, so the two can never report different costs."""
    cost = _provider_cost(usage)
    if cost is not None:
        return cost, "provider"
    est = _estimated_cost(model_name, usage, duration_s=duration_s)
    return (est, "estimated") if est is not None else (None, "unknown")


def log_usage(
    resp,
    latency_ms: int = 0,
    kind: str = "chat",
    *,
    duration_s: float | None = None,
    **extra,
) -> dict:
    """One line per model call. No prompt text, no key, no personal data.

    `extra` carries numbers only, e.g. `ttft_ms` for a stream; a None value is kept, so a
    tool-only stream logs `ttft_ms: null` (docs/decisions/0008).
    """
    usage = getattr(resp, "usage", None)
    model_name = getattr(resp, "model", None) or resolve_model("model")
    cost, cost_source = _resolve_cost(model_name, usage, duration_s=duration_s)

    line: dict[str, Any] = {
        "ts": now(),
        "kind": kind,
        "model": model_name,
        "tokens_in": getattr(usage, "prompt_tokens", 0) or 0,
        "tokens_out": getattr(usage, "completion_tokens", 0) or 0,
        "cost_usd": cost,
        "cost_source": cost_source,
        "latency_ms": latency_ms,
    }
    audio_out = _audio_tokens_out(usage)
    if audio_out is not None:
        line["audio_tokens_out"] = audio_out
    line.update(extra)
    return telemetry.emit("usage", line, USAGE_LOG)


# ---------------------------------------------------------------- model calls


def complete_tools(messages: list[dict], tools: list[dict] | None = None,
                   model: str | None = None) -> dict:
    """One model turn that may ask for tools. The model only ASKS; src/act.py decides.

    Returns {"content", "tool_calls": [{"id", "name", "arguments"}], "reasoning_details",
    "finish_reason"}. finish_reason "length" means the reply was cut off at MAX_TOKENS.
    """
    chosen = resolve_model("model", model)
    kwargs: dict[str, Any] = {
        "model": chosen,
        "messages": messages,
        **_active_provider().completion_params(chosen, has_tools=bool(tools)),
    }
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
             schema: dict | None = None, max_tokens: int | None = None) -> dict:
    """One typed turn: text, or parsed JSON when a schema is given. Returns {"content", "data"}."""
    chosen = resolve_model("model", model)
    params = _active_provider().completion_params(chosen)
    if max_tokens is not None:
        if "max_completion_tokens" in params:
            params["max_completion_tokens"] = max_tokens
        else:
            params["max_tokens"] = max_tokens
    kwargs: dict[str, Any] = {
        "model": chosen,
        "messages": messages,
        **params,
    }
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


def _voice_max_tokens(messages: list[dict]) -> int:
    """Cap voice output tokens proportionally to the input text so audio never loops to MAX_TOKENS."""
    words = sum(len(str(m.get("content") or "").split()) for m in messages if m.get("role") == "user")
    if words <= 0:
        return MAX_TOKENS
    return min(MAX_TOKENS, max(200, words * 16))


def complete_voice(
    messages: list[dict],
    model: str | None = None,
    voice: str = "sage",
    audio_format: str = "wav",
) -> dict:
    """One spoken reply via VOICE_MODEL (gpt-audio-mini). Returns text + base64 audio."""
    chosen = resolve_model("voice", model)
    kwargs: dict[str, Any] = {
        "model": chosen,
        "messages": messages,
        "modalities": ["text", "audio"],
        "audio": {"voice": voice, "format": audio_format},
        "temperature": 0.5,
        "frequency_penalty": 0.35,
        "max_tokens": _voice_max_tokens(messages),
    }
    t0 = time.perf_counter()
    resp = get_client().chat.completions.create(**kwargs)
    log_usage(resp, latency_ms=ms_since(t0), kind="voice")
    message = resp.choices[0].message
    audio = getattr(message, "audio", None)
    audio_b64 = getattr(audio, "data", None) if audio is not None else None
    if not audio_b64:
        raise RuntimeError(f"voice model {chosen!r} returned no audio payload")
    transcript = getattr(audio, "transcript", None)
    content = (transcript or message.content or "").strip()
    return {"content": content, "audio_b64": audio_b64, "audio_format": audio_format}


def _extract_stt_confidence(resp) -> float | None:
    """Extract normalized [0, 1] confidence from token logprobs, Whisper segments, or direct score."""
    for attr, key in (("logprobs", "logprob"), ("segments", "avg_logprob")):
        items = getattr(resp, attr, None)
        if isinstance(items, list) and items:
            vals = [
                math.exp(lp)
                for item in items
                if isinstance(
                    lp := (item.get(key) if isinstance(item, dict) else getattr(item, key, None)),
                    (int, float),
                )
            ]
            if vals:
                return round(min(max(sum(vals) / len(vals), 0.0), 1.0), 4)

    conf = getattr(resp, "confidence", None)
    if isinstance(conf, (int, float)):
        return round(min(max(float(conf), 0.0), 1.0), 4)
    return None


def _extract_stt_language(resp) -> str | None:
    lang = getattr(resp, "language", None)
    if isinstance(lang, str) and lang.strip():
        return lang.strip().lower()
    langs = getattr(resp, "languages", None)
    if isinstance(langs, list) and langs:
        first = langs[0]
        code = (
            first if isinstance(first, str)
            else first.get("language") if isinstance(first, dict)
            else getattr(first, "language", None)
        )
        if isinstance(code, str) and code.strip():
            return code.strip().lower()
    return None


def transcribe(
    audio_bytes: bytes,
    filename: str = "answer.wav",
    model: str | None = None,
) -> dict:
    """Transcribe push-to-talk audio strictly in memory (never written to disk)."""
    chosen = resolve_model("stt", model)
    buf = io.BytesIO(audio_bytes)
    buf.name = filename
    kwargs: dict[str, Any] = {"model": chosen, "file": buf}
    if "whisper" in chosen.lower():
        kwargs["response_format"] = "verbose_json"
    else:
        kwargs["response_format"] = "json"
        kwargs["include"] = ["logprobs"]

    t0 = time.perf_counter()
    resp = get_audio_client().audio.transcriptions.create(**kwargs)
    raw_duration = getattr(resp, "duration", None)
    duration_s = float(raw_duration) if isinstance(raw_duration, (int, float)) else None
    log_usage(
        type("_STTResp", (), {"model": chosen, "usage": getattr(resp, "usage", None)})(),
        latency_ms=ms_since(t0),
        kind="stt",
        duration_s=duration_s,
    )
    return {
        "text": (getattr(resp, "text", None) or "").strip(),
        "confidence": _extract_stt_confidence(resp),
        "language": _extract_stt_language(resp),
        "duration_s": duration_s,
    }


# ---------------------------------------------------------------- Week 6: streaming


def usage_numbers(usage, model: str | None = None) -> tuple[int, int, float | None]:
    """tokens in, tokens out and cost from a usage object (or None), for a stream's `done` event.

    Cost follows the same priority as the usage log line (`_resolve_cost`): the provider's
    `usage.cost`, else an estimate from the rate table (Azure), else None.
    """
    if usage is None:
        return 0, 0, None
    cost, _ = _resolve_cost(model or resolve_model("model"), usage)
    return (getattr(usage, "prompt_tokens", 0) or 0,
            getattr(usage, "completion_tokens", 0) or 0,
            cost)


class Stream:
    """One model round, streamed (docs/decisions/0008-stream-sentences-after-the-guard.md).

    Iterate it for text pieces as they arrive. Afterwards read .text, .tool_calls,
    .reasoning_details, .ttft_ms, .usage, .finish_reason and .response_model. The model may ask
    for tools mid-stream: the fragments arrive keyed by index and are stitched here; src/act.py
    decides whether anything runs, through the same gates as a non-streamed call.

    Usage is logged once per stream, after the last chunk, with time to first token. The log
    line is written even when the model asked for a tool and wrote no text (ttft_ms is then null).

    Nothing here is safe to show a candidate: a turn's text goes through
    src/services/guard.SentenceGate before it leaves the server.
    """

    def __init__(self, messages: list[dict], tools: list[dict] | None = None,
                 model: str | None = None):
        self.messages, self.tools = messages, tools or []
        self.model = resolve_model("model", model)
        self.response_model = self.model           # the provider may answer with a dated snapshot
        self.text = ""
        self.tool_calls: list[dict] = []
        self.reasoning_details: list | None = None
        self.ttft_ms: int | None = None
        self.usage = None
        self.finish_reason: str | None = None     # "length": cut off at MAX_TOKENS

    def __iter__(self):
        t0 = time.perf_counter()
        parts: dict[int, dict] = {}
        try:
            for chunk in self._chunks():
                self.response_model = getattr(chunk, "model", None) or self.response_model
                if getattr(chunk, "usage", None) is not None:      # the last chunk carries usage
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
            log_usage(SimpleNamespace(model=self.response_model, usage=self.usage),
                      latency_ms=ms_since(t0), kind="stream", ttft_ms=self.ttft_ms)

    def _chunks(self):
        # Same per-provider parameters as complete_tools: on Azure a reasoning model gets
        # max_completion_tokens, and reasoning_effort="none" whenever tools are offered.
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": self.messages,
            "stream": True,
            "stream_options": {"include_usage": True},
            **_active_provider().completion_params(self.model, has_tools=bool(self.tools)),
        }
        if self.tools:
            kwargs["tools"] = self.tools
            kwargs["tool_choice"] = "auto"
        yield from get_client().chat.completions.create(**kwargs)

    def usage_numbers(self) -> tuple[int, int, float | None]:
        """tokens in, tokens out and cost for this stream, priced by the model that answered."""
        return usage_numbers(self.usage, self.response_model)


def stream(messages: list[dict], tools: list[dict] | None = None,
           model: str | None = None) -> Stream:
    """One streamed model round. Nothing is sent to the provider until it is iterated."""
    return Stream(messages, tools, model)
