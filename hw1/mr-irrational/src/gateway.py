"""HW1 · model gateway — the single door to "a model".

Every call goes through `complete()`, which:
- sends the prompt to an injected transport (a fake in this slice),
- measures real latency,
- estimates tokens from a fixed ratio (deterministic, no tokenizer),
- prices the call from a per-model table in code,
- appends exactly one JSON log line per call,
- returns the call record.

No key is ever read here; the transport owns how the model is reached.
"""

import json
import time

# USD per 1M tokens, per model. Checked against the team spec's
# napkin math; re-check before wiring the real OpenRouter model.
PRICES_PER_1M = {
    "google/gemini-3.8-flash": {"input": 0.10, "output": 0.40},
}

# Deterministic token estimate: one token per ~4 characters in,
# plus a fixed completion size unless the transport says otherwise.
CHARS_PER_TOKEN = 4
DEFAULT_COMPLETION_TOKENS = 100


class UnknownModelError(ValueError):
    field = "model"

    def __init__(self, model: str) -> None:
        super().__init__(f"unknown model: {model}")


class UsageLog:
    """Append-only sink of JSONL log lines, one per model call."""

    def __init__(self) -> None:
        self._lines: list[str] = []

    def append(self, record: dict) -> str:
        line = json.dumps(record, sort_keys=True)
        self._lines.append(line)
        return line

    @property
    def lines(self) -> list[str]:
        return list(self._lines)

    def all(self) -> list[dict]:
        return [json.loads(line) for line in self._lines]


def estimate_tokens(prompt: str) -> int:
    """Deterministic token estimate for the request."""
    return max(1, len(prompt) // CHARS_PER_TOKEN + (1 if len(prompt) % CHARS_PER_TOKEN else 0))


def price_call(model: str, tokens_in: int, tokens_out: int) -> float:
    """Cost in USD from the code table; unknown model raises."""
    if model not in PRICES_PER_1M:
        raise UnknownModelError(model)
    p = PRICES_PER_1M[model]
    return round(tokens_in / 1_000_000 * p["input"] + tokens_out / 1_000_000 * p["output"], 6)


def complete(
    transport,
    prompt: str,
    model: str = "google/gemini-3.8-flash",
    usage_log: UsageLog | None = None,
    clock=time.monotonic,
) -> dict:
    """One model call through the gateway: transport does the "model" work.

    transport(prompt, tokens_in) -> (text, tokens_out)  # dict allowed
    """
    started = clock()
    # money-affecting math happens before the call so a bad model can
    # never spend anything
    tokens_in = estimate_tokens(prompt)
    price_call(model, tokens_in, 1)  # validates the model early
    text, tokens_out = transport(prompt, tokens_in)
    latency_ms = round((clock() - started) * 1000, 3)
    record = {
        "model": model,
        "tokens_in": tokens_in,
        "tokens_out": int(tokens_out),
        "cost_usd": price_call(model, tokens_in, int(tokens_out)),
        "latency_ms": latency_ms,
    }
    if usage_log is not None:
        usage_log.append(record)
    return {**record, "text": text}


def default_fake_transport(prompt: str, tokens_in: int) -> tuple[str, int]:
    """Deterministic offline stand-in for a model. Canned reply."""
    out = DEFAULT_COMPLETION_TOKENS
    return f"[fake {model_name()}] answer to: {prompt[:40]}", out


def model_name() -> str:
    return "google/gemini-3.8-flash"
