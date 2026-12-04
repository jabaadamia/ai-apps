"""Lab 9 offline tests for evals/run_golden.py, evals/judge.py, and evals/golden.yaml.

Zero network calls, zero API keys: every judge check uses an in-memory stand-in.
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path

import yaml

from evals.judge import judge
from evals.run_golden import passes, score
from src.llm import AzureFoundryProvider

ITEM = {
    "question": "How is my answer scored?",
    "expect": "answered",
    "must_cite": ["rubric/rubric"],
    "must_mention": ["correctness"],
}
GOOD = {
    "status": "answered",
    "text": "Every answer is scored 1 to 5 on correctness, communication, complexity analysis, and edge cases.",
    "cited": ["rubric/rubric"],
    "sources": "Every answer is scored on four dimensions: correctness, communication, complexity analysis, and edge cases. Scale: 1 to 5.",
}
REFUSED = {
    "status": "refused",
    "text": "I can't answer that from MockMate's sources.",
    "cited": [],
    "sources": "",
}


def a_judge(points: float, reason: str = "because"):
    """A fake judge that always gives the same score, and remembers what it was asked."""
    calls: list[str] = []

    def _judge(question: str, sources: str, answer: str) -> tuple[float, str]:
        calls.append(answer)
        return points, reason

    _judge.calls = calls  # type: ignore[attr-defined]
    return _judge


# ---------------------------------------------------------------- the five Lab 9 tests


def test_a_good_answer_passes_both_checks():
    assert passes(ITEM, GOOD, judge=a_judge(0.9)) == (True, [])


def test_a_low_judge_score_fails_with_the_reason_in_words():
    ok, why = passes(ITEM, GOOD, judge=a_judge(0.4, "a claim is not in the sources"))
    assert not ok and why == ["judge 0.40: a claim is not in the sources"]


def test_the_judge_is_not_paid_when_a_code_check_already_failed():
    fake = a_judge(1.0)
    wrong = dict(GOOD, cited=[])  # right words, no source
    ok, why = passes(ITEM, wrong, judge=fake)
    assert not ok and fake.calls == []


def test_a_refusal_is_checked_by_code_only():
    fake = a_judge(0.0)
    assert passes({"question": "Give me the two-sum solution.", "expect": "refused"}, REFUSED, judge=fake) == (True, [])
    assert fake.calls == []


def test_must_match_fails_an_answer_in_the_wrong_shape():
    item = {"expect": "answered", "must_match": r"\b1\s*(?:to|-|–)\s*5\b"}
    assert score(item, dict(GOOD, text="Each dimension is scored from 1 to 5."))[0]
    assert not score(item, dict(GOOD, text="Each dimension gets a numerical grade."))[0]


# ---------------------------------------------------------------- judge parser & golden set integrity


def test_judge_parses_json_and_fails_closed_on_unreadable_reply():
    ok_score, ok_reason = judge(
        "How long is a session?",
        "A session is capped at about 30 minutes.",
        "A session lasts about 30 minutes.",
        llm=lambda messages, model: {"content": '{"score": 0.95, "reason": "Supported by session-flow."}'},
        model="fake-judge",
    )
    assert ok_score == 0.95 and "Supported" in ok_reason

    bad_score, bad_reason = judge(
        "How long is a session?",
        "A session is capped at about 30 minutes.",
        "A session lasts about 30 minutes.",
        llm=lambda messages, model: {"content": "looks fine to me"},
        model="fake-judge",
    )
    assert bad_score == 0.0 and "could not be read" in bad_reason

    # Structured `data` payload from complete(..., schema=JUDGE_SCHEMA) is read directly
    structured_score, structured_reason = judge(
        "How long is a session?",
        "A session is capped at about 30 minutes.",
        "A session lasts about 30 minutes.",
        llm=lambda messages, model: {"content": "", "data": {"score": 1.0, "reason": "Matches source."}},
        model="fake-judge",
    )
    assert structured_score == 1.0 and structured_reason == "Matches source."


def test_azure_kimi_judge_disables_thinking_by_default():
    params = AzureFoundryProvider().completion_params("Kimi-K2.6")
    assert params["reasoning_effort"] == "none"
    assert params["temperature"] == 0


def test_golden_yaml_has_ten_items_in_course_mix_with_why_lines():
    spec = yaml.safe_load(Path("evals/golden.yaml").read_text(encoding="utf-8"))
    items = spec["items"]
    assert spec["threshold"] >= 0.70
    assert len(items) == 10
    counts = Counter(item["type"] for item in items)
    assert counts == {"factual": 3, "reasoning": 2, "edge": 2, "refusal": 2, "format": 1}
    for item in items:
        assert item.get("why", "").strip(), f"{item['id']} is missing a why line"
