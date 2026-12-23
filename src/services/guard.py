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


_END = re.compile(r"[.!?][)\]\"'`]*\s*$")
_LAST_END = re.compile(r"[.!?][)\]\"'`]*(?=\s)")


def trim_unfinished(text: str) -> str:
    """A reply cut off at the token cap, up to its last finished sentence.

    Called only when the provider says the reply was cut off (finish_reason "length"), so a
    normal reply that simply ends without a full stop is never touched.
    """
    text = (text or "").rstrip()
    if not text or _END.search(text):
        return text
    ends = list(_LAST_END.finditer(text))
    return text[:ends[-1].end()] if ends else ""


_STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "could", "do", "does",
    "each", "for", "from", "had", "has", "have", "how", "i", "if", "in", "into",
    "is", "it", "its", "may", "might", "of", "on", "or", "s", "should", "so",
    "that", "the", "their", "them", "then", "there", "these", "they", "this",
    "those", "through", "to", "was", "we", "were", "what", "when", "where",
    "which", "who", "whose", "will", "with", "would", "you", "your",
})


def _stem(token: str) -> str:
    """Light suffix normalization so plural/tense rewrites ('spot'/'spots', 'receive'/'receives') match."""
    if len(token) > 5 and token.endswith("ing"):
        return token[:-3]
    if len(token) > 4 and token.endswith("es") and not token.endswith(("ies", "ses")):
        return token[:-2]
    if len(token) > 4 and token.endswith("ed"):
        return token[:-2]
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def _content_tokens(tokens: list[str]) -> set[str]:
    return {_stem(tok) for tok in tokens if tok not in _STOPWORDS and len(tok) > 1}


def _sentence_signature(sentence: str) -> tuple[list[str], set[str], set[str]]:
    tokens = _tokens(sentence)
    return tokens, _content_tokens(tokens), shingles(sentence)


def _is_duplicate_sentence(
    signature: tuple[list[str], set[str], set[str]],
    prior: list[tuple[list[str], set[str], set[str]]],
) -> bool:
    """True when `sentence` repeats or closely paraphrases an earlier sentence in the same reply."""
    tokens, content, sent_shingles = signature
    if len(tokens) < 4:
        return False
    tok_set = set(tokens)
    for prev_tokens, prev_content, prev_shingles in prior:
        if prev_tokens == tokens:
            return True
        prev_set = set(prev_tokens)
        if len(tok_set & prev_set) / max(len(tok_set), len(prev_set)) >= 0.72:
            return True
        if sent_shingles and prev_shingles and (sent_shingles & prev_shingles):
            return True
        smaller = min(len(content), len(prev_content))
        if smaller >= 4 and len(content & prev_content) / smaller >= 0.65:
            return True
    # Catch a trailing re-draft that stitches together phrases already said across 2+ earlier sentences.
    if len(prior) >= 2 and len(content) >= 5:
        all_prior_content: set[str] = set()
        for _, prev_content, _ in prior:
            all_prior_content |= prev_content
        if len(content & all_prior_content) / len(content) >= 0.65:
            return True
    return False


def safe_reply(text: str, forbidden: Iterable[str] = ()) -> str:
    """Drop every sentence that repeats a forbidden passage or duplicates an earlier sentence."""
    text = (text or "").strip()
    if not text:
        return FALLBACK
    blocked: set[str] = set()
    for passage in forbidden:
        blocked |= shingles(passage)
    kept: list[str] = []
    seen: list[tuple[list[str], set[str], set[str]]] = []
    for sentence in _SENTENCE.split(text):
        sentence = sentence.strip()
        if not sentence or "```" in sentence:
            continue
        if blocked and shingles(sentence) & blocked:
            continue
        sig = _sentence_signature(sentence)
        if _is_duplicate_sentence(sig, seen):
            continue
        kept.append(sentence)
        seen.append(sig)
    return " ".join(kept) or FALLBACK


class SentenceGate:
    """safe_reply(), one sentence at a time, for a reply that is still being written.

    feed() takes the next piece of model text and returns the sentences that are now complete
    AND passed the check; close() returns what passes from the rest. Fed a whole reply, the
    sentences it returns, joined with one space, are exactly safe_reply() of that reply: same
    split, same shingles, same rule for code fences. tests/test_guard.py holds the two together.

    A sentence is complete once its end mark (. ! ?) is followed by whitespace, which is the
    same boundary safe_reply() splits on, so "3.5" and "e.g. this" behave identically in both.
    Nothing is returned before its sentence is complete: the candidate never sees the first
    words of a sentence that would have been dropped (docs/decisions/0008).
    """

    def __init__(self, forbidden: Iterable[str] = ()) -> None:
        self._blocked: set[str] = set()
        for passage in forbidden:
            self._blocked |= shingles(passage)
        self._buffer = ""
        self._seen: list[tuple[list[str], set[str], set[str]]] = []
        self.kept = 0

    def reset(self) -> None:
        """Clear partial buffer and kept-sentence state between streamed tool rounds."""
        self._buffer = ""
        self._seen = []
        self.kept = 0

    def _check(self, sentence: str) -> list[str]:
        sentence = sentence.strip()
        if not sentence or "```" in sentence:
            return []
        if self._blocked and shingles(sentence) & self._blocked:
            return []
        sig = _sentence_signature(sentence)
        if _is_duplicate_sentence(sig, self._seen):
            return []
        self._seen.append(sig)
        self.kept += 1
        return [sentence]

    def feed(self, piece: str) -> list[str]:
        self._buffer += piece or ""
        out: list[str] = []
        while True:
            # An end mark followed by whitespace is final once seen: more whitespace arriving
            # later only lands at the start of the next sentence, which is stripped anyway.
            match = _SENTENCE.search(self._buffer)
            if match is None:
                return out
            out += self._check(self._buffer[:match.start()])
            self._buffer = self._buffer[match.end():]

    def close(self, fallback: bool = True, unfinished: bool = False) -> list[str]:
        """The rest of the reply. With fallback, a reply that kept nothing becomes FALLBACK.

        unfinished=True (the reply was cut off at the token cap) keeps only what in the rest
        is a finished sentence, the same cut trim_unfinished() makes.
        """
        rest = trim_unfinished(self._buffer) if unfinished else self._buffer
        out = self._check(rest)
        self._buffer = ""
        if fallback and self.kept == 0:
            return [FALLBACK]
        return out
