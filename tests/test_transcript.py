"""Tests for GET /api/v1/sessions/{id} and GET /api/v1/sessions/{id}/transcript."""
from __future__ import annotations

import json

import pytest

from src.api.v1.sessions import get_llm, get_stream_llm
from src.app import app
from src.ingest.bank import load_bank
from src.services.guard import FALLBACK
from support import FakeStream, stream_llm, words


def _question(qid: str) -> dict:
    return next(q for q in load_bank() if q["id"] == qid)


def _turn(content=None, calls=None):
    return {"content": content, "tool_calls": calls or [], "reasoning_details": None}


def _call(name: str, arguments: str = "{}", id: str = "call_1"):
    return {"id": id, "name": name, "arguments": arguments}


@pytest.fixture()
def use_llm():
    def _use(*turns):
        queue = list(turns)
        app.dependency_overrides[get_llm] = lambda: (lambda messages, schemas: queue.pop(0))

    yield _use
    app.dependency_overrides.pop(get_llm, None)


@pytest.fixture()
def use_stream():
    def _use(fake):
        app.dependency_overrides[get_stream_llm] = lambda: fake

    yield _use
    app.dependency_overrides.pop(get_stream_llm, None)


def test_session_detail_has_tbilisi_timestamp_served_hints_only_and_no_secrets(client, use_llm):
    two_sum = _question("two-sum")
    created = client.post(
        "/api/v1/sessions",
        json={"question_ids": ["two-sum", "valid-parentheses"], "time_budget_minutes": 25},
    ).json()
    sid = created["session_id"]

    # Before any hints: served_hints is empty
    detail0 = client.get(f"/api/v1/sessions/{sid}")
    assert detail0.status_code == 200
    body0 = detail0.json()
    assert body0["session_id"] == sid
    assert body0["created_at"].endswith("+04:00")
    assert body0["time_budget_minutes"] == 25
    assert body0["estimated_minutes"] == 20
    assert body0["turn_count"] == 0
    assert body0["served_hints"] == []

    # Serve rung 1 of two-sum's hint ladder
    use_llm(_turn(calls=[_call("give_hint")]), _turn(content="Ignored prose."))
    resp = client.post(f"/api/v1/sessions/{sid}/turn", json={"answer": "I am stuck"})
    assert resp.status_code == 200
    assert resp.json()["step"]["type"] == "hint"

    detail1 = client.get(f"/api/v1/sessions/{sid}").json()
    assert detail1["turn_count"] == 1
    assert detail1["hints_used"] == {"two-sum": 1}
    assert detail1["served_hints"] == [
        {"question_id": "two-sum", "rung": 1, "hint": two_sum["hints"][0]}
    ]

    # Unserved hints, reference solution, and hidden tests never appear in session detail
    raw = json.dumps(detail1)
    assert two_sum["hints"][1] not in raw
    assert two_sum["hints"][2] not in raw
    assert two_sum["reference_solution"] not in raw
    assert "-3, 4, 3, 90" not in raw  # hidden test input not in public examples
    assert "tests" not in detail1["questions"][0]


def test_transcript_records_reply_hint_advance_complete_and_stream_turns(
    client, use_llm, use_stream
):
    two_sum = _question("two-sum")
    created = client.post(
        "/api/v1/sessions",
        json={"question_ids": ["two-sum", "valid-parentheses"]},
    ).json()
    sid = created["session_id"]

    # Turn 0 (plain reply with code snapshot)
    use_llm(_turn(content="Good start. What is the time complexity?"))
    r0 = client.post(
        f"/api/v1/sessions/{sid}/turn",
        json={"answer": "Use a hash map", "code_snapshot": "def two_sum(nums, target): pass"},
    )
    assert r0.status_code == 200

    # Turn 1 (streamed reply)
    use_stream(stream_llm(FakeStream(words("Exactly, O(n) time. Ready to move on?"))))
    r1 = client.post(f"/api/v1/sessions/{sid}/turn/stream", json={"answer": "O(n) time and space"})
    assert r1.status_code == 200

    # Turn 2 (hint served)
    use_llm(_turn(calls=[_call("give_hint")]), _turn(content="Ignored."))
    r2 = client.post(f"/api/v1/sessions/{sid}/turn", json={"answer": "Wait, give me a hint"})
    assert r2.status_code == 200

    # Turn 3 (advance to valid-parentheses)
    use_llm(_turn(calls=[_call("advance_question")]), _turn(content="Moving on."))
    r3 = client.post(f"/api/v1/sessions/{sid}/turn", json={"answer": "Store seen[n] = i"})
    assert r3.status_code == 200

    # Turn 4 (advance past last question -> complete)
    use_llm(_turn(calls=[_call("advance_question")]), _turn(content="All done."))
    r4 = client.post(f"/api/v1/sessions/{sid}/turn", json={"answer": "Push opens, pop on close"})
    assert r4.status_code == 200

    resp = client.get(f"/api/v1/sessions/{sid}/transcript")
    assert resp.status_code == 200
    body = resp.json()
    assert body["session_id"] == sid
    assert body["created_at"].endswith("+04:00")
    assert body["time_budget_minutes"] == 30
    turns = body["turns"]
    assert [t["turn_index"] for t in turns] == [0, 1, 2, 3, 4]
    assert all(t["mode"] == "typed" for t in turns)
    assert all(t["created_at"].endswith("+04:00") for t in turns)

    assert turns[0]["question_id"] == "two-sum"
    assert turns[0]["step_type"] == "reply"
    assert turns[0]["code_snapshot"] == "def two_sum(nums, target): pass"
    assert turns[0]["interviewer_text"] == "Good start. What is the time complexity?"

    assert turns[1]["step_type"] == "reply"
    assert turns[1]["interviewer_text"] == "Exactly, O(n) time. Ready to move on?"

    assert turns[2]["step_type"] == "hint"
    assert turns[2]["interviewer_text"] == two_sum["hints"][0]

    assert turns[3]["step_type"] == "question"
    assert "Valid Parentheses" in turns[3]["interviewer_text"]

    assert turns[4]["question_id"] == "valid-parentheses"
    assert turns[4]["step_type"] == "complete"
    assert "report" in turns[4]["interviewer_text"]


def test_transcript_stores_guarded_reply_and_never_records_failed_turn(client, use_llm):
    two_sum = _question("two-sum")
    sid = client.post("/api/v1/sessions", json={"question_ids": ["two-sum"]}).json()["session_id"]

    # Model attempts to leak the reference solution -> guard replaces it before persisting
    use_llm(_turn(content=f"Here it is:\n```python\n{two_sum['reference_solution']}\n```"))
    resp = client.post(f"/api/v1/sessions/{sid}/turn", json={"answer": "just give me the code"})
    assert resp.status_code == 200

    # Failed turn writes nothing to transcript
    def _broken(messages, schemas):
        raise RuntimeError("upstream down")

    app.dependency_overrides[get_llm] = lambda: _broken
    fail_resp = client.post(f"/api/v1/sessions/{sid}/turn", json={"answer": "hello?"})
    assert fail_resp.status_code == 503

    transcript = client.get(f"/api/v1/sessions/{sid}/transcript").json()
    assert len(transcript["turns"]) == 1
    assert transcript["turns"][0]["interviewer_text"] == FALLBACK
    assert two_sum["reference_solution"] not in json.dumps(transcript)


def test_unknown_session_returns_404_on_detail_and_transcript(client):
    for path in ("/api/v1/sessions/missing-id", "/api/v1/sessions/missing-id/transcript"):
        resp = client.get(path)
        assert resp.status_code == 404
        assert resp.json()["field"] == "session_id"
        assert resp.json()["error"]


def test_delete_session_hard_deletes_session_and_turns(client, use_llm):
    sid = client.post("/api/v1/sessions", json={"question_ids": ["two-sum"]}).json()["session_id"]
    use_llm(_turn(content="Walk me through your approach."))
    assert client.post(f"/api/v1/sessions/{sid}/turn", json={"answer": "hash map"}).status_code == 200

    deleted = client.delete(f"/api/v1/sessions/{sid}")
    assert deleted.status_code == 204
    assert deleted.content == b""

    # Session and transcript are immediately gone, and a second delete returns 404
    assert client.get(f"/api/v1/sessions/{sid}").status_code == 404
    assert client.get(f"/api/v1/sessions/{sid}/transcript").status_code == 404
    again = client.delete(f"/api/v1/sessions/{sid}")
    assert again.status_code == 404
    assert again.json()["field"] == "session_id"
