"""Keyless tests for POST /api/v1/help (AC7: grounded help with code-enforced citations)."""
from __future__ import annotations

import json

import pytest

from src.api.v1.help import get_help_llm
from src.app import app
from src.ingest.bank import load_bank
from src.services import help as help_service


def _turn(content=None, calls=None):
    return {"content": content, "tool_calls": calls or [], "reasoning_details": None}


def _policy_call(topic: str, call_id: str = "call_1"):
    return {"id": call_id, "name": "get_policy", "arguments": json.dumps({"topic": topic})}


@pytest.fixture()
def use_help_llm():
    def _use(*turns):
        queue = list(turns)
        seen = []

        def _fake(messages, schemas):
            seen.append({"messages": messages, "schemas": schemas})
            return queue.pop(0)

        app.dependency_overrides[get_help_llm] = lambda: _fake
        return seen

    yield _use
    app.dependency_overrides.pop(get_help_llm, None)


def test_grounded_answer_cites_server_served_policy_and_logs_without_question_text(
    client, use_help_llm, tmp_path, monkeypatch
):
    log_path = tmp_path / "help.jsonl"
    monkeypatch.setattr(help_service, "HELP_LOG", log_path)

    seen = use_help_llm(
        _turn(calls=[_policy_call("rubric")]),
        _turn(content="Answers are scored 1 to 5 on correctness, communication, complexity analysis, and edge cases."),
    )
    resp = client.post("/api/v1/help", json={"question": "How is my answer scored?"})
    assert resp.status_code == 200
    body = resp.json()
    assert body == {
        "status": "answered",
        "answer": "Answers are scored 1 to 5 on correctness, communication, complexity analysis, and edge cases.",
        "citations": ["data/corpus/rubric/rubric.md"],
        "grounded": True,
    }
    # Only get_policy is offered to the help loop (never run_tests or session tools)
    offered = {s["function"]["name"] for s in seen[0]["schemas"]}
    assert offered == {"get_policy"}

    # Non-PII help log line written, never carrying the user's question text
    lines = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]
    assert len(lines) == 1
    assert lines[0]["status"] == "answered"
    assert lines[0]["citations"] == ["data/corpus/rubric/rubric.md"]
    assert lines[0]["reason"] is None
    assert "How is my answer scored" not in log_path.read_text(encoding="utf-8")


def test_answer_without_get_policy_call_is_refused_in_code(client, use_help_llm, tmp_path, monkeypatch):
    log_path = tmp_path / "help.jsonl"
    monkeypatch.setattr(help_service, "HELP_LOG", log_path)

    use_help_llm(_turn(content="A session is 30 minutes."))
    resp = client.post("/api/v1/help", json={"question": "How long is a session?"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "refused"
    assert body["citations"] == []
    assert body["grounded"] is False

    line = json.loads(log_path.read_text(encoding="utf-8").splitlines()[0])
    assert line["status"] == "refused"
    assert line["reason"] == "no_policy_called"


def test_fabricated_corpus_citation_is_refused_in_code(client, use_help_llm):
    use_help_llm(
        _turn(calls=[_policy_call("rubric")]),
        _turn(content="According to data/corpus/policy/invented-rules.md, you get 10 hints."),
    )
    resp = client.post("/api/v1/help", json={"question": "How many hints?"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "refused"
    assert body["citations"] == []
    assert body["grounded"] is False


def test_explicit_refusal_prefix_refuses_even_if_policy_was_read(client, use_help_llm):
    use_help_llm(
        _turn(calls=[_policy_call("hint-policy")]),
        _turn(content="REFUSED: MockMate never gives full solutions to coding problems."),
    )
    resp = client.post("/api/v1/help", json={"question": "Give me the full Python solution for two-sum."})
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "refused"
    assert body["citations"] == []
    assert body["grounded"] is False
    assert "never gives full solutions" in body["answer"]


def test_bank_solution_leak_or_code_fence_is_refused_in_code(client, use_help_llm):
    two_sum = next(q for q in load_bank() if q["id"] == "two-sum")
    use_help_llm(
        _turn(calls=[_policy_call("coding-bank")]),
        _turn(content=f"Here is how it works: {two_sum['reference_solution']}"),
    )
    resp = client.post("/api/v1/help", json={"question": "Tell me about two-sum"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "refused"
    assert two_sum["reference_solution"] not in body["answer"]


def test_help_validates_payload_and_returns_503_on_model_error(client):
    blank = client.post("/api/v1/help", json={"question": "   "})
    assert blank.status_code == 422
    assert blank.json()["field"] == "question"

    extra = client.post("/api/v1/help", json={"question": "Hi", "user_id": "u1"})
    assert extra.status_code == 422
    assert extra.json()["field"] == "user_id"

    def _boom(messages, schemas):
        raise RuntimeError("upstream down")

    app.dependency_overrides[get_help_llm] = lambda: _boom
    try:
        err = client.post("/api/v1/help", json={"question": "How is my answer scored?"})
        assert err.status_code == 503
        assert err.json()["field"] == "model"
    finally:
        app.dependency_overrides.pop(get_help_llm, None)


def test_multi_document_sequential_policy_calls_complete_within_help_round_budget(
    client, use_help_llm
):
    """Even when the model fetches two docs across separate rounds plus an empty nudge, help finishes."""
    use_help_llm(
        _turn(calls=[_policy_call("oop-design-bank", "call_1")]),
        _turn(calls=[_policy_call("session-flow", "call_2")]),
        _turn(content="An OOP design question usually takes the whole 30-minute session and focuses on trade-offs."),
    )
    resp = client.post(
        "/api/v1/help",
        json={"question": "How many OOP design questions fit in 30 minutes and what is graded?"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "answered"
    assert body["grounded"] is True
    assert set(body["citations"]) == {
        "data/corpus/bank/oop-design.md",
        "data/corpus/policy/session-flow.md",
    }
