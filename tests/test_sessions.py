from fastapi.testclient import TestClient

from src.app import app
from src.ingest.bank import load_bank

client = TestClient(app)

# With no question_ids, a session gets the whole bank in bank order (start_session).
EXPECTED_IDS = [q["id"] for q in load_bank()]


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
    questions = resp.json()["questions"]
    coding = [q for q in questions if q["kind"] == "coding"]
    design = [q for q in questions if q["kind"] == "oop-design"]
    assert len(coding) >= 35
    assert len(design) >= 17
    for question in coding:
        assert len(question["examples"]) >= 1
        assert all("input" in ex and "output" in ex for ex in question["examples"])
    for question in design:
        assert len(question["requirements"]) >= 1
        assert len(question["deliverables"]) >= 1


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
