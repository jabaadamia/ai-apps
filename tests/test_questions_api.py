"""Tests for the read-only question bank API (GET /api/v1/questions)."""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from src.app import app
from src.ingest.bank import load_bank

client = TestClient(app)
PRIVATE_KEYS = {"hints", "tests", "reference_solution", "entry", "scoring_notes"}


def _keys_anywhere(node) -> set[str]:
    if isinstance(node, dict):
        return set(node) | set().union(*( _keys_anywhere(v) for v in node.values() ))
    if isinstance(node, list):
        return set().union(set(), *(_keys_anywhere(v) for v in node))
    return set()


def test_list_questions_returns_full_bank_with_topics_and_estimates():
    bank = load_bank()
    resp = client.get("/api/v1/questions")
    assert resp.status_code == 200
    body = resp.json()

    assert body["total"] == len(bank) == 10
    assert [q["id"] for q in body["questions"]] == [q["id"] for q in bank]
    assert body["topics"] == sorted({t for q in bank for t in q["topics"]})
    assert all(q["estimated_minutes"] >= 10 for q in body["questions"])


def test_questions_api_never_leaks_private_fields_or_text():
    bank = load_bank()
    list_resp = client.get("/api/v1/questions")
    assert list_resp.status_code == 200
    list_body = list_resp.json()
    assert not (_keys_anywhere(list_body) & PRIVATE_KEYS)
    serialized = json.dumps(list_body)

    for question in bank:
        assert question["reference_solution"] not in serialized
        for hint in question["hints"]:
            assert hint not in serialized
        for case in question.get("tests", []):
            assert json.dumps(case) not in serialized

        detail_resp = client.get(f"/api/v1/questions/{question['id']}")
        assert detail_resp.status_code == 200
        detail_body = detail_resp.json()
        assert not (_keys_anywhere(detail_body) & PRIVATE_KEYS)
        detail_text = json.dumps(detail_body)
        assert question["reference_solution"] not in detail_text


@pytest.mark.parametrize(
    "params, expected_ids",
    [
        ({"round": "coding"}, ["two-sum", "valid-parentheses", "product-except-self", "merge-intervals", "find-anagrams", "backlog-spike", "config-expander"]),
        ({"round": "oop-design"}, ["parking-lot", "rate-limiter", "booking-system"]),
        ({"difficulty": "easy"}, ["two-sum", "valid-parentheses"]),
        ({"difficulty": "medium"}, ["product-except-self", "merge-intervals", "find-anagrams", "parking-lot", "rate-limiter"]),
        ({"difficulty": "hard"}, ["booking-system", "backlog-spike", "config-expander"]),
        ({"topic": "hash-map"}, ["two-sum", "find-anagrams", "config-expander"]),
        ({"round": "coding", "difficulty": "medium", "topic": "arrays"}, ["product-except-self", "merge-intervals"]),
        ({"round": "coding", "difficulty": "hard"}, ["backlog-spike", "config-expander"]),
        ({"round": "oop-design", "difficulty": "easy"}, []),
    ],
)
def test_list_questions_filters_combine_as_and(params, expected_ids):
    resp = client.get("/api/v1/questions", params=params)
    assert resp.status_code == 200
    body = resp.json()
    assert [q["id"] for q in body["questions"]] == expected_ids
    assert body["total"] == len(expected_ids)


def test_list_questions_search_matches_public_text_only_never_private_secrets():
    # Matches title/statement/id/topic case-insensitively
    by_title = client.get("/api/v1/questions", params={"q": "INTERVALS"})
    assert by_title.status_code == 200
    assert [q["id"] for q in by_title.json()["questions"]] == ["merge-intervals", "backlog-spike"]

    by_id = client.get("/api/v1/questions", params={"q": "find-anagrams"})
    assert by_id.status_code == 200
    assert [q["id"] for q in by_id.json()["questions"]] == ["find-anagrams"]

    # Search oracle defense: snippets from reference_solution or hints must NEVER match
    secret_hit = client.get("/api/v1/questions", params={"q": "TokenBucketLimiter"})
    assert secret_hit.status_code == 200
    assert secret_hit.json()["questions"] == []

    hint_hit = client.get("/api/v1/questions", params={"q": "incoming character and drops"})
    assert hint_hit.status_code == 200
    assert hint_hit.json()["questions"] == []


@pytest.mark.parametrize(
    "params, field",
    [
        ({"round": "whiteboard"}, "query.round"),
        ({"difficulty": "expert"}, "query.difficulty"),
        ({"topic": "graphs"}, "query.topic"),
        ({"q": "x" * 101}, "query.q"),
    ],
)
def test_list_questions_invalid_filters_return_422_error_shape(params, field):
    resp = client.get("/api/v1/questions", params=params)
    assert resp.status_code == 422
    body = resp.json()
    assert body["error"]
    assert body["field"] == field


def test_read_single_question_and_404_on_unknown_id():
    ok = client.get("/api/v1/questions/merge-intervals")
    assert ok.status_code == 200
    body = ok.json()
    assert body["id"] == "merge-intervals"
    assert body["estimated_minutes"] == 15
    assert len(body["examples"]) == 2

    hard_q = client.get("/api/v1/questions/config-expander")
    assert hard_q.status_code == 200
    assert hard_q.json()["difficulty"] == "hard"
    assert hard_q.json()["estimated_minutes"] == 25

    missing = client.get("/api/v1/questions/does-not-exist")
    assert missing.status_code == 404
    assert missing.json()["field"] == "question_id"
    assert "does-not-exist" in missing.json()["error"]


def test_bank_question_ids_can_start_a_session():
    resp = client.post(
        "/api/v1/sessions",
        json={"question_ids": ["merge-intervals", "find-anagrams"], "time_budget_minutes": 30},
    )
    assert resp.status_code == 201
    assert [q["id"] for q in resp.json()["questions"]] == ["merge-intervals", "find-anagrams"]
