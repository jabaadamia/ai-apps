"""Confidence policy and in-memory transcription for push-to-talk voice answers (AC6).

Implements the route table and signals in `docs/confidence-policy.md`:
  - silence / missing transcript  -> rejected (nothing scored, transcript hidden)
  - wrong language (!= English)   -> review   (nothing scored, transcript hidden)
  - any soft flag, no hard flag   -> confirm  (transcript shown, candidate must confirm)
  - no flags                      -> accepted (ready to submit as a voice turn)

Privacy invariant (`docs/state-contract.md`): audio bytes exist only in memory during the
request and are never written to disk, database, or logs.
"""
from __future__ import annotations

import base64
import binascii
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Literal

from src.llm import transcribe as llm_transcribe
from src.services.interview import (
    Session,
    SessionCompletedError,
    SessionStore,
    current_question,
    get_session,
)

Route = Literal["accepted", "confirm", "review", "rejected"]

CONFIDENCE_THRESHOLD = 0.60
MIN_WORDS = 2
MAX_AUDIO_BYTES = 10 * 1024 * 1024  # 10 MiB hard cap on decoded audio
ALLOWED_AUDIO_EXTS = frozenset({".wav", ".webm", ".mp3", ".m4a", ".ogg", ".flac"})

_WORD = re.compile(r"[a-z0-9]+")
_STOPWORDS = frozenset({
    "the", "and", "for", "that", "this", "with", "from", "have", "are", "was", "were",
    "will", "would", "could", "should", "can", "into", "about", "there", "their", "they",
    "them", "then", "than", "what", "when", "where", "which", "who", "how", "why", "all",
    "any", "each", "some", "one", "two", "just", "very", "also", "use", "using", "used",
    "you", "your", "our", "out", "not", "but", "its", "has", "had", "been", "being",
})


class AudioInputError(ValueError):
    """Invalid audio payload or filename; surfaces as HTTP 422."""

    def __init__(self, message: str, field: str = "audio_b64") -> None:
        super().__init__(message)
        self.field = field


class TranscriptionUnavailable(RuntimeError):
    """The STT provider failed; surfaces as HTTP 503."""


@dataclass(frozen=True)
class ConfidenceDecision:
    route: Route
    transcript: str | None
    hard_flags: list[str] = field(default_factory=list)
    soft_flags: list[str] = field(default_factory=list)
    reason: str | None = None


def _normalize(text: str) -> str:
    return " ".join(_WORD.findall((text or "").lower()))


def _content_words(text: str) -> set[str]:
    return {w for w in _WORD.findall((text or "").lower()) if len(w) >= 3 and w not in _STOPWORDS}


def _is_english(language: str | None) -> bool:
    if not language:
        return True
    cleaned = language.strip().lower()
    return cleaned == "en" or cleaned.startswith(("en-", "en_")) or cleaned == "english"


def _reason_for(flag: str, value: str) -> str:
    if flag == "missing":
        return "We didn't catch an answer. Try again or type it."
    if flag == "wrong_language":
        return "We heard something that isn't English. Answers must be in English for now."
    if flag == "too_short":
        return f'That was very short. Did you mean just "{value}"?'
    if flag == "low_confidence":
        return f'We think you said "{value}". Is that right?'
    if flag == "unstable":
        return "We heard two different things. Which one did you mean?"
    if flag == "off_topic":
        return "This doesn't seem to answer the question. Send it anyway?"
    return "We couldn't hear that clearly — type it?"


def decide(
    transcript: str | None,
    *,
    confidence: float | None = None,
    language: str | None = None,
    second_transcript: str | None = None,
    question_text: str | None = None,
) -> ConfidenceDecision:
    """Apply `docs/confidence-policy.md` to one transcribed answer."""
    cleaned = (transcript or "").strip()

    # 1. Presence / silence check first (before model self-confidence)
    if not cleaned:
        return ConfidenceDecision(
            route="rejected",
            transcript=None,
            hard_flags=["missing"],
            soft_flags=[],
            reason=_reason_for("missing", ""),
        )

    # 2. Language check (hard flag -> review, transcript hidden, nothing scored)
    if not _is_english(language):
        return ConfidenceDecision(
            route="review",
            transcript=None,
            hard_flags=["wrong_language"],
            soft_flags=[],
            reason=_reason_for("wrong_language", cleaned),
        )

    # 3. Soft flags (confirm -> transcript prefilled, highlighted, not scored until confirmed)
    soft: list[str] = []
    words = _WORD.findall(cleaned.lower())
    if len(words) < MIN_WORDS:
        soft.append("too_short")

    if confidence is not None and confidence < CONFIDENCE_THRESHOLD:
        soft.append("low_confidence")

    if second_transcript is not None and _normalize(second_transcript) != _normalize(cleaned):
        soft.append("unstable")

    if question_text and len(words) >= MIN_WORDS:
        q_words = _content_words(question_text)
        a_words = _content_words(cleaned)
        if q_words and a_words and not (q_words & a_words):
            soft.append("off_topic")

    if soft:
        return ConfidenceDecision(
            route="confirm",
            transcript=cleaned,
            hard_flags=[],
            soft_flags=soft,
            reason=_reason_for(soft[0], cleaned),
        )

    return ConfidenceDecision(
        route="accepted",
        transcript=cleaned,
        hard_flags=[],
        soft_flags=[],
        reason=None,
    )


def _double_pass_enabled() -> bool:
    return (os.environ.get("MOCKMATE_STT_DOUBLE_PASS") or "").strip().lower() in {
        "1", "true", "yes", "on"
    }


def _sanitize_filename(filename: str) -> str:
    base = Path((filename or "").strip()).name
    if not base:
        raise AudioInputError("filename must not be empty", field="filename")
    ext = Path(base).suffix.lower()
    if ext not in ALLOWED_AUDIO_EXTS:
        allowed = ", ".join(sorted(ALLOWED_AUDIO_EXTS))
        raise AudioInputError(f"unsupported audio format {ext!r}; use one of: {allowed}", field="filename")
    return base


def _decode_audio(audio_b64: str) -> bytes:
    raw = (audio_b64 or "").strip()
    if not raw:
        raise AudioInputError("audio_b64 must not be empty", field="audio_b64")
    # Allow optional data URL prefix (e.g. "data:audio/webm;base64,...")
    if "," in raw and raw[:64].lower().startswith("data:"):
        raw = raw.split(",", 1)[1].strip()
    try:
        decoded = base64.b64decode(raw, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise AudioInputError("audio_b64 is not valid base64", field="audio_b64") from exc
    if not decoded:
        raise AudioInputError("audio payload is empty", field="audio_b64")
    if len(decoded) > MAX_AUDIO_BYTES:
        raise AudioInputError(
            f"audio payload exceeds maximum size of {MAX_AUDIO_BYTES // (1024 * 1024)} MiB",
            field="audio_b64",
        )
    return decoded


def _question_context_text(session: Session) -> str | None:
    question = current_question(session)
    if question is None:
        return None
    parts = [
        question.get("title", ""),
        question.get("statement", ""),
        " ".join(question.get("topics") or []),
        " ".join(question.get("constraints") or []),
        " ".join(question.get("requirements") or []),
        " ".join(question.get("deliverables") or []),
    ]
    return " ".join(p for p in parts if p)


@dataclass(frozen=True)
class TranscribeResult:
    session_id: str
    decision: ConfidenceDecision
    confidence: float | None
    language: str | None
    duration_s: float | None


def transcribe_answer(
    store: SessionStore,
    session_id: str,
    *,
    audio_b64: str,
    filename: str = "answer.webm",
    stt: Callable | None = None,
    double_pass: bool | None = None,
    owner_hash: str | None = None,
) -> TranscribeResult:
    """Transcribe push-to-talk audio in memory and route it through `decide()` (AC6).

    Never saves audio and never writes to session turns: the candidate submits the accepted or
    confirmed transcript on `POST /api/v1/sessions/{id}/turn` with `mode="voice"`.
    """
    session = get_session(store, session_id, owner_hash=owner_hash)
    if session.status == "completed":
        raise SessionCompletedError(session_id)
    safe_name = _sanitize_filename(filename)
    audio_bytes = _decode_audio(audio_b64)

    transcriber = stt or llm_transcribe
    try:
        first = transcriber(audio_bytes, filename=safe_name)
    except Exception as exc:
        raise TranscriptionUnavailable("speech transcription is unavailable right now. Try again or type your answer") from exc

    second_text: str | None = None
    use_double = _double_pass_enabled() if double_pass is None else double_pass
    if use_double and (first.get("text") or "").strip():
        try:
            second = transcriber(audio_bytes, filename=safe_name)
            second_text = second.get("text")
        except Exception as exc:
            raise TranscriptionUnavailable("speech transcription is unavailable right now. Try again or type your answer") from exc

    decision = decide(
        first.get("text"),
        confidence=first.get("confidence"),
        language=first.get("language"),
        second_transcript=second_text,
        question_text=_question_context_text(session),
    )
    return TranscribeResult(
        session_id=session.id,
        decision=decision,
        confidence=first.get("confidence"),
        language=first.get("language"),
        duration_s=first.get("duration_s"),
    )
