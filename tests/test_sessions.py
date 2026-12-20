from fastapi.testclient import TestClient

from src.app import app

client = TestClient(app)

# With no question_ids, a session gets the whole bank in bank order (start_session). Two design
# questions joined the bank with find_questions (docs/decisions/0010-question-bank-search.md).
EXPECTED_IDS = [
    "two-sum",
    "valid-parentheses",
    "product-except-self",
    "merge-intervals",
    "find-anagrams",
    "parking-lot",
    "rate-limiter",
    "booking-system",
    "backlog-spike",
    "config-expander",
]


def test_create_session_returns_bank_questions() -> None:
    resp = client.post("/api/v1/sessions", json={})
    assert resp.status_code == 201
    body = resp.json()
    assert body["session_id"]
    assert body["status"] == "in_progress"
    assert body["current_index"] == 0
    assert [q["id"] for q in body["questions"]] == EXPECTED_IDS
    for question in body["questions"]:
        assert {"id", "kind", "title", "difficulty", "statement"} <= set(question)
        assert "hints" not in question
        assert "reference_solution" not in question
        assert "tests" not in question  # run_tests' hidden cases, with their expected answers


def test_bank_shape_per_kind() -> None:
    resp = client.post("/api/v1/sessions", json={})
    assert resp.status_code == 201
    by_id = {q["id"]: q for q in resp.json()["questions"]}
    for qid in (
        "two-sum",
        "valid-parentheses",
        "product-except-self",
        "merge-intervals",
        "find-anagrams",
        "backlog-spike",
        "config-expander",
    ):
        question = by_id[qid]
        assert question["kind"] == "coding"
        assert len(question["examples"]) >= 1
        assert all("input" in ex and "output" in ex for ex in question["examples"])
    design = by_id["parking-lot"]
    assert design["kind"] == "oop-design"
    assert len(design["requirements"]) >= 1
    assert len(design["deliverables"]) >= 1


def test_create_session_with_subset_ids() -> None:
    resp = client.post("/api/v1/sessions", json={"question_ids": ["parking-lot"]})
    assert resp.status_code == 201
    assert [q["id"] for q in resp.json()["questions"]] == ["parking-lot"]


def test_unknown_question_id_is_422_shape() -> None:
    resp = client.post("/api/v1/sessions", json={"question_ids": ["nope"]})
    assert resp.status_code == 422
    body = resp.json()
    assert body["error"]
    assert body["field"] == "question_ids"


def test_wrong_type_is_422_shape() -> None:
    resp = client.post("/api/v1/sessions", json={"question_ids": "nope"})
    assert resp.status_code == 422
    body = resp.json()
    assert body["error"]
    assert "field" in body


def test_missing_body_is_422_shape() -> None:
    resp = client.post("/api/v1/sessions")
    assert resp.status_code == 422
    body = resp.json()
    assert body["error"]
    assert "field" in body
