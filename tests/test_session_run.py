"""Unit tests for POST /api/v1/sessions/{id}/run (direct hidden-test execution for the UI)."""
from __future__ import annotations

from src.ingest.bank import load_bank


def test_run_endpoint_executes_current_coding_question_and_returns_counts_only(client, make_session):
    session = make_session(["two-sum"])
    sid = session["session_id"]
    ref = next(q for q in load_bank() if q["id"] == "two-sum")["reference_solution"]

    resp = client.post(f"/api/v1/sessions/{sid}/run", json={"code": ref})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["question_id"] == "two-sum"
    assert body["status"] == "passed"
    assert body["passed"] == body["total"] == 6
    assert body["failed"] == 0
    assert body["failures"] == []


def test_run_endpoint_rejects_design_question_and_foreign_question_id(client, make_session):
    session = make_session(["parking-lot"])
    sid = session["session_id"]

    r_design = client.post(f"/api/v1/sessions/{sid}/run", json={"code": "class ParkingLot: pass"})
    assert r_design.status_code == 422
    assert r_design.json()["field"] == "question_id"

    r_foreign = client.post(
        f"/api/v1/sessions/{sid}/run",
        json={"question_id": "two-sum", "code": "def two_sum(a, b): return [0, 1]"},
    )
    assert r_foreign.status_code == 422
    assert r_foreign.json()["field"] == "question_id"

    r_404 = client.post("/api/v1/sessions/unknown/run", json={"code": "x = 1"})
    assert r_404.status_code == 404
    assert r_404.json()["field"] == "session_id"


def test_run_example_captures_stdout_and_returned_value_on_public_example(client, make_session):
    session = make_session(["two-sum"])
    sid = session["session_id"]

    code = (
        "def two_sum(nums, target):\n"
        "    print('hello', target)\n"
        "    return [0, 1]\n"
    )
    resp = client.post(f"/api/v1/sessions/{sid}/run-example", json={"code": code})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["question_id"] == "two-sum"
    assert body["status"] == "passed"
    assert body["passed"] is True
    assert body["stdout"].strip() == "hello 9"
    assert body["returned"] == "[0, 1]"
    assert body["expected"] == "[0, 1]"


def test_run_example_handles_syntax_error_and_runtime_exception(client, make_session):
    session = make_session(["two-sum"])
    sid = session["session_id"]

    r_syn = client.post(f"/api/v1/sessions/{sid}/run-example", json={"code": "def two_sum(nums, target:\n    pass"})
    assert r_syn.status_code == 200, r_syn.text
    assert r_syn.json()["status"] == "error"
    assert "SyntaxError" in r_syn.json()["message"]

    r_err = client.post(
        f"/api/v1/sessions/{sid}/run-example",
        json={"code": "def two_sum(nums, target):\n    print('before crash')\n    raise ValueError('boom')"},
    )
    assert r_err.status_code == 200, r_err.text
    assert r_err.json()["status"] == "failed"
    assert "ValueError" in r_err.json()["message"]
    assert "before crash" in r_err.json()["stdout"]


