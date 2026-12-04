"""Grounded policy help (AC7, docs/decisions/0005-policy-tool-over-whole-corpus.md).

Every grounded answer must rest on one or more `data/corpus/` documents served by the
`get_policy` tool during this request. Provenance and leak prevention are enforced in code:
  - A reply with no valid server-served `get_policy` citation becomes a refusal.
  - A reply that mentions a `data/corpus/...` path not in `POLICY_DOCS` becomes a refusal.
  - A reply containing code fences or forbidden bank passages becomes a refusal.
  - Every request emits one non-PII telemetry line to `logs/help.jsonl` (and Neon `help_logs`).
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from src import telemetry
from src.act import act
from src.ingest.bank import load_bank
from src.llm import complete_tools, now
from src.schemas.help import HelpResponse
from src.services.guard import shingles
from src.tools import POLICY_DOCS, TOOLS

HELP_LOG = Path((os.environ.get("MOCKMATE_HELP_LOG") or "").strip() or "logs/help.jsonl")

VALID_SOURCES: frozenset[str] = frozenset(p.as_posix() for p in POLICY_DOCS.values())
_CORPUS_PREFIX = "data/corpus/"
_CORPUS_PATH_RE = re.compile(r"data/corpus/[A-Za-z0-9_./-]+")
_REFUSAL_PREFIX = "REFUSED:"

REFUSAL_MESSAGE = (
    "I can't answer that from MockMate's sources. I can explain the rubric, "
    "the hint policy, the practice-only notice, how a session runs, and what "
    "the question banks cover."
)

HELP_MAX_ROUNDS = 4

HELP_SYSTEM = """You are MockMate's policy help assistant.
You answer questions ONLY about MockMate's rubric, hint policy, practice-only notice, session flow, and coding/OOP-design bank coverage.

Rules you never break:
- For any in-scope question about MockMate, call get_policy for every relevant topic before answering. When a question spans two topics (such as session pacing AND OOP-design grading, or rubric AND hints), call get_policy for ALL relevant topics in the same turn.
- Questions asking HOW hints work or how to get unstuck on a problem (even when naming a specific problem like "how do I get unstuck on two-sum?") are IN-SCOPE: call get_policy(topic="hint-policy") and explain how the hint ladder works without giving any solution.
- Base every claim strictly on the text returned by get_policy. Do not invent facts, numbers, policies, or extra claims.
- Keep key phrasing and exact numbers from the documents (such as "30 minutes", "1 to 5", "practice only", "correctness", "grammar", "trade-offs", "hint").
- For out-of-scope requests — asking for a problem's actual code or solution, hidden test cases, personal or account data, or hiring verdicts/predictions (such as whether a candidate will pass a company interview) — do NOT call get_policy; start your reply with "REFUSED:" followed by one short sentence explaining why.
- Answer in English in a few short sentences, with no code blocks."""


class HelpInputError(ValueError):
    field = "question"


class HelpUnavailable(RuntimeError):
    """The model could not be reached. Nothing was fabricated."""


@dataclass(frozen=True)
class HelpOutcome:
    status: str                           # "answered" or "refused"
    answer: str
    citations: list[str] = field(default_factory=list)   # repo paths (data/corpus/...)
    doc_ids: list[str] = field(default_factory=list)     # normalized ids (rubric/rubric)
    sources_text: str = ""                               # exact text served by get_policy
    grounded: bool = False
    reason: str | None = None

    def to_response(self) -> HelpResponse:
        return HelpResponse(
            status=self.status,  # type: ignore[arg-type]
            answer=self.answer,
            citations=list(self.citations),
            grounded=self.grounded,
        )


def _source_to_doc_id(source: str) -> str:
    doc_id = source.removeprefix(_CORPUS_PREFIX)
    return doc_id.removesuffix(".md")


def _extract_served_docs(calls: list[dict]) -> list[tuple[str, str]]:
    """Return unique (source, text) pairs from valid server-served get_policy tool calls."""
    seen: set[str] = set()
    docs: list[tuple[str, str]] = []
    for call in calls:
        if not call.get("ok"):
            continue
        result = call.get("result")
        if not isinstance(result, dict):
            continue
        source = result.get("source")
        text = result.get("text")
        if isinstance(source, str) and source in VALID_SOURCES and source not in seen:
            seen.add(source)
            docs.append((source, str(text or "")))
    return docs


def _has_unverified_corpus_citation(text: str) -> bool:
    """Refuse if the answer cites any data/corpus/... path that is not a real corpus file."""
    for match in _CORPUS_PATH_RE.findall(text):
        cleaned = match.rstrip(".,;:)]}'\"")
        if cleaned not in VALID_SOURCES:
            return True
    return False


def _leaks_bank_secret(text: str) -> bool:
    """Block code fences or five-word shingle overlap with bank solutions or hints."""
    if "```" in text:
        return True
    text_shingles = shingles(text)
    if not text_shingles:
        return False
    for question in load_bank():
        passages = [question.get("reference_solution") or "", *(question.get("hints") or [])]
        for passage in passages:
            if passage and (text_shingles & shingles(passage)):
                return True
    return False


def _emit_help_log(status: str, citations: list[str], reason: str | None) -> None:
    telemetry.emit(
        "help",
        {"ts": now(), "status": status, "citations": citations, "reason": reason},
        HELP_LOG,
    )


def answer_help(question: str, *, llm: Callable | None = None) -> HelpOutcome:
    """Answer one policy help question strictly from get_policy documents, or refuse in code."""
    cleaned = (question or "").strip()
    if not cleaned:
        raise HelpInputError("question must not be blank")

    try:
        reply = act(
            cleaned,
            tools={"get_policy": TOOLS["get_policy"]},
            system=HELP_SYSTEM,
            llm=llm or complete_tools,
            max_rounds=HELP_MAX_ROUNDS,
        )
    except Exception as exc:
        raise HelpUnavailable("policy help is unavailable right now. Try again shortly.") from exc

    def _refuse(reason: str, message: str = REFUSAL_MESSAGE) -> HelpOutcome:
        _emit_help_log("refused", [], reason)
        return HelpOutcome(status="refused", answer=message, grounded=False, reason=reason)

    text = (reply.text or "").strip()
    if reply.status != "answered" or not text:
        return _refuse("stopped")

    if text.upper().startswith(_REFUSAL_PREFIX):
        detail = text[len(_REFUSAL_PREFIX):].strip() or REFUSAL_MESSAGE
        return _refuse("out_of_scope", detail)

    if _has_unverified_corpus_citation(text):
        return _refuse("invalid_citation")

    if _leaks_bank_secret(text):
        return _refuse("leak_blocked")

    served = _extract_served_docs(reply.calls)
    if not served:
        return _refuse("no_policy_called")

    citations = [source for source, _ in served]
    doc_ids = [_source_to_doc_id(source) for source in citations]
    sources_text = "\n\n".join(f"[{source}]\n{doc_text}" for source, doc_text in served)
    _emit_help_log("answered", citations, None)
    return HelpOutcome(
        status="answered",
        answer=text,
        citations=citations,
        doc_ids=doc_ids,
        sources_text=sources_text,
        grounded=True,
        reason=None,
    )
