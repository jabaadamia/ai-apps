from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient

from hw1.jabaadamia.src.app import app
from hw1.jabaadamia.src.interview import InMemorySessionStore, Session, start_session, submit_turn


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture()
def make_session(client: TestClient) -> Callable[..., dict[str, Any]]:
    def _make(question_ids: list[str] | None = None) -> dict[str, Any]:
        payload: dict[str, Any] = {} if question_ids is None else {"question_ids": question_ids}
        resp = client.post("/sessions", json=payload)
        assert resp.status_code == 201
        return resp.json()

    return _make


def turn(client: TestClient, session_id: str, payload: dict) -> dict:
    resp = client.post(f"/sessions/{session_id}/turn", json=payload)
    assert resp.status_code == 200
    return resp.json()


def test_create_session_returns_bank_questions(client: TestClient, make_session) -> None:
    body = make_session()
    assert body["session_id"]
    assert body["status"] == "in_progress"
    assert [q["id"] for q in body["questions"]] == ["two-sum", "valid-parentheses", "parking-lot"]
    for question in body["questions"]:
        assert "hints" not in question
        assert "reference_solution" not in question


def test_create_session_with_subset_ids(client: TestClient, make_session) -> None:
    body = make_session(["parking-lot"])
    assert [q["id"] for q in body["questions"]] == ["parking-lot"]
    assert body["questions"][0]["kind"] == "oop-design"


@pytest.mark.parametrize("payload", [{"question_ids": ["nope"]}, {"question_ids": "nope"}])
def test_bad_create_payload_is_422_shape(client: TestClient, payload: dict) -> None:
    resp = client.post("/sessions", json=payload)
    assert resp.status_code == 422
    body = resp.json()
    assert body["error"]
    assert body["field"] == "question_ids"


def test_answer_advances_to_next_question(client: TestClient, make_session) -> None:
    session = make_session(["two-sum", "valid-parentheses"])
    body = turn(client, session["session_id"], {"answer": "use a hash map"})
    assert body["current_index"] == 1
    assert body["step"]["type"] == "question"
    assert body["step"]["question"]["id"] == "valid-parentheses"


def test_approval_seeking_gets_reply_and_stays(client: TestClient, make_session) -> None:
    session = make_session(["two-sum", "valid-parentheses"])
    body = turn(client, session["session_id"], {"answer": "Should I implement this with a dict?"})
    assert body["step"]["type"] == "reply"
    assert body["current_index"] == 0


def test_silence_never_advances(client: TestClient, make_session) -> None:
    session = make_session(["two-sum", "valid-parentheses"])
    for blank in ("", "   "):
        body = turn(client, session["session_id"], {"answer": blank})
        assert body["step"]["type"] == "reply"
        assert body["current_index"] == 0


def test_stuck_answer_serves_hint_without_advancing(client: TestClient, make_session) -> None:
    session = make_session(["two-sum"])
    body = turn(client, session["session_id"], {"answer": "I'm stuck"})
    assert body["step"]["type"] == "hint"
    assert body["step"]["hint"]
    assert body["current_index"] == 0


def test_last_answer_completes_session(client: TestClient, make_session) -> None:
    session = make_session(["two-sum"])
    body = turn(client, session["session_id"], {"answer": "hash map of complements"})
    assert body["step"]["type"] == "complete"
    assert body["status"] == "in_progress"


def test_unknown_session_is_404_shape(client: TestClient) -> None:
    resp = client.post("/sessions/deadbeef/turn", json={"answer": "x"})
    assert resp.status_code == 404
    assert resp.json()["field"] == "session_id"


def test_session_serialization_round_trip() -> None:
    store = InMemorySessionStore()
    session = start_session(store, question_ids=["two-sum", "valid-parentheses"])
    submit_turn(store, session.id, answer="I'm stuck")
    submit_turn(store, session.id, answer="use a hash map")
    restored = Session.from_dict(store.get(session.id).to_dict())
    assert restored.current_index == 1
    assert [t.answer for t in restored.turns] == ["I'm stuck", "use a hash map"]
    assert restored.hints_used == {"two-sum": 1}


def test_turn_roundtrip_is_fast_and_offline(client: TestClient, make_session) -> None:
    import time

    session = make_session(["two-sum"])
    started = time.perf_counter()
    body = turn(client, session["session_id"], {"answer": "use a hash map"})
    elapsed_ms = (time.perf_counter() - started) * 1000
    assert body["step"]["type"] == "complete"
    assert elapsed_ms < 500
