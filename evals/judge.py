"""Lab 9 LLM judge: a second model from a different family checks groundedness against sources.

The judge reads one answer alongside the exact `data/corpus/` text returned by `get_policy`
and scores from 0 to 1 whether every claim in the answer is supported by those sources.
It never runs on refusals or on answers that already failed a deterministic code check.

Model selection follows AGENTS.md: `JUDGE_MODEL` comes from the environment (resolved via
`src.llm.resolve_model("judge")`, defaulting to a non-OpenAI / non-answering family per provider).
"""
from __future__ import annotations

import json
import re
from typing import Callable

from src.llm import complete, resolve_model

THRESHOLD = 0.70

JUDGE_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "score": {"type": "number"},
        "reason": {"type": "string"},
    },
    "required": ["score", "reason"],
    "additionalProperties": False,
}

RUBRIC = """You are grading an answer from MockMate, an AI mock software engineering interviewer.
Question: {question}
Sources the assistant was given:
{sources}
Answer: {answer}
Is every claim in the answer supported by the sources? Score from 0 to 1.
Reply with JSON only, like {{"score": 0.0, "reason": "one sentence"}}"""


def judge_model_name() -> str:
    """Resolve the active judge model from `JUDGE_MODEL` env var or provider default."""
    return resolve_model("judge")


def judge(
    question: str,
    sources: str,
    answer: str,
    *,
    llm: Callable | None = None,
    model: str | None = None,
) -> tuple[float, str]:
    """Grade one grounded answer against its exact sources. Returns (score, one-sentence reason)."""
    prompt = RUBRIC.format(question=question, sources=sources, answer=answer)
    chosen = model or judge_model_name()
    if llm is None:
        reply = complete([{"role": "user", "content": prompt}], model=chosen, schema=JUDGE_SCHEMA)
    else:
        reply = llm([{"role": "user", "content": prompt}], model=chosen)

    data = reply.get("data")
    if not isinstance(data, dict):
        found = re.search(r"\{.*\}", reply.get("content") or "", re.S)
        try:
            data = json.loads(found.group(0))
        except (AttributeError, TypeError, ValueError):
            return 0.0, "the judge's reply could not be read"  # no evidence is not a pass

    try:
        score = float(data["score"])
        if not (0.0 <= score <= 1.0):
            return 0.0, "the judge's score was out of range"
        return score, str(data["reason"])
    except (KeyError, TypeError, ValueError):
        return 0.0, "the judge's reply could not be read"  # no evidence is not a pass
