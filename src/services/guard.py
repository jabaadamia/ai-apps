"""The deterministic anti-leak filter: the second of the three layers in docs/decisions/0002.

Layer 1 is the prompt (the model is told never to reveal a solution). This file is layer 2: every
sentence the interviewer writes is checked in code against the reference solution and against the
hint rungs the candidate has not been served yet. A sentence that repeats either one is dropped,
and a reply that loses every sentence is replaced with a safe line. Layer 3 is the offline
adversarial eval, which measures the leak rate of the whole pipeline.

The check is deliberately dumb and deterministic: normalized words, five-word shingles, exact
overlap. It does not try to understand paraphrases. It catches the model quoting the ladder or
the reference solution back, which is the failure a prompt alone does not stop.
"""
from __future__ import annotations

import re
from collections.abc import Iterable

# The line a candidate sees when the model's whole reply had to be dropped.
FALLBACK = "Let's stay with the current question. What would you try next?"

# Five normalized words in a row. Short enough to catch a quoted sentence, long enough that
# ordinary interview phrasing does not collide with the code or the ladder.
SHINGLE = 5

_SENTENCE = re.compile(r"(?<=[.!?])\s+")
_WORD = re.compile(r"[a-z0-9]+")


def _tokens(text: str) -> list[str]:
    return _WORD.findall((text or "").lower())


def shingles(text: str, n: int = SHINGLE) -> set[str]:
    """Every run of n normalized words in the text. Punctuation and case do not matter."""
    tokens = _tokens(text)
    return {" ".join(tokens[i:i + n]) for i in range(len(tokens) - n + 1)}


def safe_reply(text: str, forbidden: Iterable[str] = ()) -> str:
    """Drop every sentence that repeats a forbidden passage, or return the fallback line."""
    text = (text or "").strip()
    if not text:
        return FALLBACK
    blocked: set[str] = set()
    for passage in forbidden:
        blocked |= shingles(passage)
    kept = []
    for sentence in _SENTENCE.split(text):
        sentence = sentence.strip()
        if not sentence or "```" in sentence:
            continue
        if blocked and shingles(sentence) & blocked:
            continue
        kept.append(sentence)
    return " ".join(kept) or FALLBACK
