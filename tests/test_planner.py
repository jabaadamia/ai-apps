"""Tests for deterministic session planning (AC1) and fail-loud filter validation."""
from __future__ import annotations

import pytest

from src.ingest.bank import load_bank
from src.services.planner import (
    InvalidTimeBudgetError,
    NoMatchingQuestionsError,
    estimate_minutes,
    plan_questions,
    total_estimated_minutes,
)


def test_every_bank_question_has_an_estimate_and_unknown_fails_loudly():
    bank = load_bank()
    for q in bank:
        assert estimate_minutes(q) >= 10

    with pytest.raises(ValueError, match="no time estimate"):
        estimate_minutes({"id": "weird", "kind": "whiteboard", "difficulty": "easy"})


def test_planner_packs_coding_design_hard_and_mixed_within_budget():
    bank = load_bank()

    # Coding round in 30 min packs three easy coding questions (10 + 10 + 10 = 30 <= 30)
    coding = plan_questions(bank, time_budget_minutes=30, round_kind="coding")
    assert [q["id"] for q in coding] == ["two-sum", "valid-parentheses", "csv-row-parser"]
    assert total_estimated_minutes(coding) <= 30

    # Tighter 15-min coding round fits only one easy coding question (10 <= 15)
    short_coding = plan_questions(bank, time_budget_minutes=15, round_kind="coding")
    assert [q["id"] for q in short_coding] == ["two-sum"]

    # OOP design in 30 min packs one 25-min design question (not two = 50 min)
    design = plan_questions(bank, time_budget_minutes=30, round_kind="oop-design")
    assert [q["id"] for q in design] == ["parking-lot"]
    assert total_estimated_minutes(design) == 25

    # Hard question is the whole 30-min session
    hard = plan_questions(bank, time_budget_minutes=30, difficulty="hard")
    assert [q["id"] for q in hard] == ["booking-system"]
    assert total_estimated_minutes(hard) == 30

    # Hard coding round fits one 25-min hard coding question in 30 min, or both in 60 min
    hard_coding_30 = plan_questions(bank, time_budget_minutes=30, round_kind="coding", difficulty="hard")
    assert [q["id"] for q in hard_coding_30] == ["backlog-spike"]
    assert total_estimated_minutes(hard_coding_30) == 25

    hard_coding_60 = plan_questions(bank, time_budget_minutes=60, round_kind="coding", difficulty="hard")
    assert [q["id"] for q in hard_coding_60] == ["backlog-spike", "config-expander"]
    assert total_estimated_minutes(hard_coding_60) == 50

    # Mixed round with 35-min budget interleaves coding + oop-design (10 + 25 = 35)
    mixed = plan_questions(bank, time_budget_minutes=35, round_kind="mixed")
    assert [q["id"] for q in mixed] == ["two-sum", "parking-lot"]
    assert {q["kind"] for q in mixed} == {"coding", "oop-design"}


def test_planner_returns_single_shortest_match_when_budget_is_smaller_than_any_match():
    bank = load_bank()
    # Every medium oop-design question is 25 min, so a 15-min budget returns the shortest match
    picked = plan_questions(bank, time_budget_minutes=15, round_kind="oop-design", difficulty="medium")
    assert [q["id"] for q in picked] == ["parking-lot"]


def test_planner_topic_filter_is_case_insensitive_and_fails_loudly_on_zero_matches():
    bank = load_bank()
    picked = plan_questions(bank, topics=["  STACK  "])
    assert [q["id"] for q in picked] == ["valid-parentheses", "normalize-posix-path"]

    with pytest.raises(NoMatchingQuestionsError, match="no questions match"):
        plan_questions(bank, round_kind="coding", topics=["oop"])

    with pytest.raises(NoMatchingQuestionsError, match="no questions match"):
        plan_questions(bank, topics=["quantum-computing"])

    with pytest.raises(NoMatchingQuestionsError, match="blank"):
        plan_questions(bank, topics=["   "])

    with pytest.raises(InvalidTimeBudgetError):
        plan_questions(bank, time_budget_minutes=5)


def test_create_session_endpoint_plans_and_validates_filters(client, monkeypatch):
    # This test fires multiple sequential planner requests from one TestClient IP; rate limiting is tested in test_sessions_list.py.
    monkeypatch.setenv("MOCKMATE_GUEST_SESSION_LIMIT", "10")
    # Planned coding session via HTTP
    resp = client.post(
        "/api/v1/sessions",
        json={"round": "oop-design", "difficulty": "medium", "time_budget_minutes": 30},
    )
    assert resp.status_code == 201
    body = resp.json()
    assert [q["id"] for q in body["questions"]] == ["parking-lot"]

    # Hard coding round via HTTP works end-to-end
    hard_coding = client.post(
        "/api/v1/sessions",
        json={"round": "coding", "difficulty": "hard", "time_budget_minutes": 30},
    )
    assert hard_coding.status_code == 201
    assert [q["id"] for q in hard_coding.json()["questions"]] == ["backlog-spike"]

    # Zero matches -> 422 with MockMate error shape, never silent fallback
    no_match = client.post(
        "/api/v1/sessions",
        json={"round": "coding", "topics": ["oop"]},
    )
    assert no_match.status_code == 422
    assert no_match.json()["field"] == "filters"
    assert no_match.json()["error"]

    # Conflicting question_ids + filters -> 422
    conflict = client.post(
        "/api/v1/sessions",
        json={"question_ids": ["two-sum"], "round": "coding"},
    )
    assert conflict.status_code == 422
    assert conflict.json()["field"] == "question_ids"

    # Out-of-bounds time_budget_minutes -> 422
    bad_budget = client.post("/api/v1/sessions", json={"time_budget_minutes": 5})
    assert bad_budget.status_code == 422
    assert bad_budget.json()["field"] == "time_budget_minutes"

    # Empty question_ids -> 422
    empty_ids = client.post("/api/v1/sessions", json={"question_ids": []})
    assert empty_ids.status_code == 422
    assert empty_ids.json()["field"] == "question_ids"

    # Explicit question_ids + custom time_budget_minutes is allowed
    custom = client.post(
        "/api/v1/sessions",
        json={"question_ids": ["two-sum"], "time_budget_minutes": 20},
    )
    assert custom.status_code == 201
    detail = client.get(f"/api/v1/sessions/{custom.json()['session_id']}").json()
    assert detail["time_budget_minutes"] == 20
    assert detail["estimated_minutes"] == 10
