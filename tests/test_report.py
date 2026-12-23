"""Keyless unit tests for AC3: rubric grading report and time-budget wrap-up.

No API key or network calls: every test injects a scripted grader via `get_report_llm`.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta

import pytest

from src.api.v1.sessions import get_llm, get_report_llm, get_stream_llm
from src.app import app
from src.db.postgres import PostgresSessionStore
from src.ingest.bank import load_bank
from src.llm import TBILISI
from src.schemas.report import OOP_RUBRIC_DIMENSIONS, RUBRIC_DIMENSIONS, ReportOut
from src.services.report import REPORT_GUARD_FALLBACK
from tests.test_postgres_store import FakePool


def _dims(
    scores: tuple[int, int, int, int] = (4, 4, 3, 4),
    note: str = "Solid approach.",
    names: tuple[str, ...] = RUBRIC_DIMENSIONS,
) -> list[dict]:
    return [
        {
            "dimension": name,
            "score": score,
            "note": note,
            "evidence": "Candidate said: 'use a hash map for O(1) lookup'.",
        }
        for name, score in zip(names, scores)
    ]


def _grader_payload(question_specs: list[tuple[str, tuple[int, int, int, int]]], **extra) -> dict:
    return {
        "questions": [
            {
                "question_id": qid,
                "dimensions": _dims(scores),
                "summary": f"Good progress on {qid}.",
            }
            for qid, scores in question_specs
        ],
        "summary": extra.get("summary", "Clear problem solving with minor edge-case gaps."),
        "next_steps": extra.get(
            "next_steps",
            ["Check empty and duplicate inputs before coding.", "State space complexity explicitly."],
        ),
    }


def _fake_grader(*responses):
    queue = list(responses)

    def _call(messages, schema=None):
        _call.seen.append({"messages": [dict(m) for m in messages], "schema": schema})
        nxt = queue.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return nxt

    _call.seen = []
    return _call


@pytest.fixture()
def use_grader(client):
    def _use(fake):
        app.dependency_overrides[get_report_llm] = lambda: fake
        return fake

    yield _use
    app.dependency_overrides.pop(get_report_llm, None)


@pytest.fixture()
def use_turn_llm(client):
    def _use(fake):
        app.dependency_overrides[get_llm] = lambda: fake
        return fake

    yield _use
    app.dependency_overrides.pop(get_llm, None)


@pytest.fixture()
def use_stream_llm(client):
    def _use(fake):
        app.dependency_overrides[get_stream_llm] = lambda: fake
        return fake

    yield _use
    app.dependency_overrides.pop(get_stream_llm, None)


def _advance_llm():
    calls = [
        {"content": None, "tool_calls": [{"id": "c1", "name": "advance_question", "arguments": "{}"}]},
        {"content": "Good, moving on.", "tool_calls": []},
    ]

    def _llm(messages, schemas):
        return calls.pop(0)

    return _llm


# ---------------------------------------------------------------- AC3 happy path & idempotency


def test_completed_session_report_validates_schema_and_persists(client, make_session, use_turn_llm, use_grader):
    session = make_session(["two-sum"])
    sid = session["session_id"]

    use_turn_llm(_advance_llm())
    t_resp = client.post(
        f"/api/v1/sessions/{sid}/turn",
        json={"answer": "Use a hash map for O(n) time.", "code_snapshot": "def two_sum(nums, target): ..."},
    )
    assert t_resp.status_code == 200
    assert t_resp.json()["step"]["type"] == "complete"

    # GET before generation is 404
    assert client.get(f"/api/v1/sessions/{sid}/report").status_code == 404

    grader = use_grader(_fake_grader({"content": "", "data": _grader_payload([("two-sum", (5, 4, 4, 3))])}))
    resp = client.post(f"/api/v1/sessions/{sid}/report")
    assert resp.status_code == 200, resp.text
    report = ReportOut.model_validate(resp.json())

    assert report.session_id == sid
    assert report.rubric_version == "v1"
    assert report.practice_only is True
    assert report.ended_reason == "completed"
    assert report.overall_score == 4.0  # (5 + 4 + 4 + 3) / 4
    assert report.turn_count == 1
    assert report.generated_at.endswith("+04:00")
    assert len(report.questions) == 1
    assert report.questions[0].outcome == "completed"
    assert [d.dimension for d in report.questions[0].dimensions] == list(RUBRIC_DIMENSIONS)
    assert len(grader.seen) == 1
    assert grader.seen[0]["schema"] is not None

    # Session is now marked completed with ended_at
    detail = client.get(f"/api/v1/sessions/{sid}").json()
    assert detail["status"] == "completed"
    assert detail["ended_at"] is not None

    # Idempotent repeat POST and GET do not call the model again
    again = client.post(f"/api/v1/sessions/{sid}/report")
    assert again.status_code == 200
    assert again.json() == resp.json()
    fetched = client.get(f"/api/v1/sessions/{sid}/report")
    assert fetched.status_code == 200
    assert fetched.json() == resp.json()
    assert len(grader.seen) == 1


# ---------------------------------------------------------------- time-budget wrap-up (AC3)


def test_time_budget_expired_wraps_up_turn_and_marks_partial_and_unattempted(
    client, make_session, use_turn_llm, use_stream_llm, use_grader
):
    session = make_session(["two-sum", "valid-parentheses"])
    sid = session["session_id"]

    # Record one reply turn on two-sum (unfinished)
    use_turn_llm(lambda messages, schemas: {"content": "What is the time complexity?", "tool_calls": []})
    r0 = client.post(f"/api/v1/sessions/{sid}/turn", json={"answer": "I would scan nums once."})
    assert r0.status_code == 200
    assert r0.json()["step"]["type"] == "reply"

    # Simulate 35 minutes elapsed past a 30-minute budget
    stored = app.state.store.get(sid)
    stored.created_at = (datetime.now(TBILISI) - timedelta(minutes=35)).isoformat(timespec="seconds")
    app.state.store.save(stored)

    # Next typed turn wraps up without calling the model
    called = []
    use_turn_llm(lambda messages, schemas: called.append(1) or {"content": "nope", "tool_calls": []})
    r1 = client.post(f"/api/v1/sessions/{sid}/turn", json={"answer": "O(n) time."})
    assert r1.status_code == 200
    assert r1.json()["step"]["type"] == "complete"
    assert "time budget" in r1.json()["step"]["message"].lower()
    assert called == []

    # Streaming turn also wraps up without calling the model
    stream_called = []
    use_stream_llm(lambda messages, tools=None: stream_called.append(1))
    s_resp = client.post(f"/api/v1/sessions/{sid}/turn/stream", json={"answer": "still typing"})
    assert s_resp.status_code == 200
    assert "time budget" in s_resp.text.lower()
    assert stream_called == []

    # Report handles unfinished question (partial) + untouched question (unattempted)
    use_grader(
        _fake_grader(
            {
                "content": "",
                "data": _grader_payload(
                    [("two-sum", (3, 4, 3, 2))],  # omit unattempted -> server fills default
                ),
            }
        )
    )
    rep = client.post(f"/api/v1/sessions/{sid}/report")
    assert rep.status_code == 200, rep.text
    body = rep.json()
    assert body["ended_reason"] == "time_budget"
    assert body["elapsed_minutes"] >= 30.0
    by_qid = {q["question_id"]: q for q in body["questions"]}
    assert by_qid["two-sum"]["outcome"] == "partial"
    assert by_qid["valid-parentheses"]["outcome"] == "unattempted"
    assert all(d["score"] == 1 for d in by_qid["valid-parentheses"]["dimensions"])


# ---------------------------------------------------------------- anti-leak & privacy


def test_grader_prompt_and_report_never_leak_reference_solutions_or_unserved_hints(
    client, make_session, use_grader
):
    session = make_session(["two-sum"])
    sid = session["session_id"]
    bank_q = next(q for q in load_bank() if q["id"] == "two-sum")

    leaked_payload = _grader_payload(
        [("two-sum", (2, 2, 2, 2))],
        summary=f"You should have written: {bank_q['hints'][0]}",
        next_steps=[f"Try this:\n```python\n{bank_q['reference_solution']}\n```"],
    )
    grader = use_grader(_fake_grader({"content": "", "data": leaked_payload}))

    resp = client.post(f"/api/v1/sessions/{sid}/report")
    assert resp.status_code == 200, resp.text
    body = resp.json()

    # Prompt sent to model includes constraints so grader never penalizes out-of-constraint inputs,
    # and never contains reference_solution, unserved hints, or hidden tests
    prompt_text = "\n".join(m["content"] for m in grader.seen[0]["messages"])
    assert "Constraints: 2 <= len(nums) <= 10^4" in prompt_text
    assert "Fair grading on unasked details" in prompt_text
    assert "No double-penalizing" in prompt_text
    assert bank_q["reference_solution"] not in prompt_text
    for hint in bank_q["hints"]:
        assert hint not in prompt_text
    assert "[-3, 4, 3, 90]" not in prompt_text

    # Guard replaced leaked summary & code-fenced next_steps
    assert bank_q["hints"][0] not in body["summary"]
    assert body["summary"] == REPORT_GUARD_FALLBACK
    assert "```" not in body["next_steps"][0]
    assert "def two_sum" not in body["next_steps"][0]


# ---------------------------------------------------------------- error handling & delete


def test_report_errors_follow_error_shape_and_do_not_corrupt_session(client, make_session, use_grader):
    # Unknown session -> 404
    for method in (client.post, client.get):
        r = method("/api/v1/sessions/does-not-exist/report")
        assert r.status_code == 404
        assert r.json()["field"] == "session_id"
        assert r.json()["error"]

    session = make_session(["two-sum"])
    sid = session["session_id"]

    # Model outage -> 503, session stays in_progress
    use_grader(_fake_grader(RuntimeError("upstream timeout")))
    r503 = client.post(f"/api/v1/sessions/{sid}/report")
    assert r503.status_code == 503
    assert r503.json()["field"] == "model"
    assert client.get(f"/api/v1/sessions/{sid}").json()["status"] == "in_progress"

    # Malformed grader JSON (missing dimension) -> 503
    bad_payload = {
        "questions": [{"question_id": "two-sum", "dimensions": _dims()[:2], "summary": "Short."}],
        "summary": "Summary.",
        "next_steps": ["Practice more."],
    }
    use_grader(_fake_grader({"content": "", "data": bad_payload}))
    r_bad = client.post(f"/api/v1/sessions/{sid}/report")
    assert r_bad.status_code == 503
    assert r_bad.json()["field"] == "model"


def test_delete_session_also_removes_report(client, make_session, use_grader):
    session = make_session(["two-sum"])
    sid = session["session_id"]
    use_grader(_fake_grader({"content": "", "data": _grader_payload([("two-sum", (3, 3, 3, 3))])}))
    assert client.post(f"/api/v1/sessions/{sid}/report").status_code == 200
    assert client.delete(f"/api/v1/sessions/{sid}").status_code == 204
    assert client.get(f"/api/v1/sessions/{sid}/report").status_code == 404


# ---------------------------------------------------------------- Postgres store persistence


def test_postgres_store_save_and_get_report():
    fixed_now = datetime(2026, 12, 9, 21, 0, 0, tzinfo=TBILISI)
    sample_report = {"session_id": "sess_rep", "overall_score": 4.25, "rubric_version": "v1"}

    pool = FakePool(responses=[None, (json.dumps(sample_report),)])
    store = PostgresSessionStore(pool, ttl_hours=24, bank_loader=load_bank, clock=lambda: fixed_now)

    store.save_report("sess_rep", sample_report, 4.25, fixed_now.isoformat(timespec="seconds"))
    loaded = store.get_report("sess_rep")

    assert loaded == sample_report
    assert "INSERT INTO reports" in pool.cursor.executed[0][0]
    assert "FROM reports r" in pool.cursor.executed[1][0]
    assert "s.expires_at > %s" in pool.cursor.executed[1][0]


# ---------------------------------------------------------------- OOP design_tradeoffs & backward compatibility


def test_oop_and_mixed_session_reports_use_design_tradeoffs_for_oop_and_complexity_for_coding(
    client, make_session, use_turn_llm, use_grader
):
    session = make_session(["two-sum", "parking-lot"])
    sid = session["session_id"]

    use_turn_llm(lambda messages, schemas: {"content": "Good breakdown.", "tool_calls": []})
    client.post(
        f"/api/v1/sessions/{sid}/turn",
        json={"answer": "Use a hash map for O(n) time.", "code_snapshot": "def two_sum(nums, target):\n    return [0, 1]"},
    )

    payload = {
        "questions": [
            {
                "question_id": "two-sum",
                "dimensions": _dims((4, 4, 5, 4), names=RUBRIC_DIMENSIONS),
                "summary": "Clean O(n) hash-map solution.",
            },
            # Omit unattempted OOP question to verify server fills OOP_RUBRIC_DIMENSIONS defaults
        ],
        "summary": "Strong coding round; OOP question not reached.",
        "next_steps": ["Practice pacing across mixed rounds."],
    }
    grader = use_grader(_fake_grader({"content": "", "data": payload}))
    resp = client.post(f"/api/v1/sessions/{sid}/report")
    assert resp.status_code == 200, resp.text
    report = ReportOut.model_validate(resp.json())

    by_qid = {q.question_id: q for q in report.questions}
    assert [d.dimension for d in by_qid["two-sum"].dimensions] == list(RUBRIC_DIMENSIONS)
    assert [d.dimension for d in by_qid["parking-lot"].dimensions] == list(OOP_RUBRIC_DIMENSIONS)

    prompt_text = "\n".join(m["content"] for m in grader.seen[0]["messages"])
    assert "Required dimensions: correctness, communication, complexity_analysis, edge_cases" in prompt_text
    assert "Required dimensions: correctness, communication, design_tradeoffs, edge_cases" in prompt_text


def test_new_oop_report_requires_design_tradeoffs_while_legacy_saved_oop_report_still_loads(
    client, make_session, use_turn_llm, use_grader
):
    session = make_session(["parking-lot"])
    sid = session["session_id"]

    use_turn_llm(lambda messages, schemas: {"content": "How would spots lock under concurrency?", "tool_calls": []})
    client.post(
        f"/api/v1/sessions/{sid}/turn",
        json={
            "answer": "I separated ParkingLot, Floor, Spot, and PricingStrategy.",
            "code_snapshot": "## Code (Java)\npublic class ParkingLot {}\n\n## Design Notes\nPer-floor locks",
        },
    )

    # New OOP grading payload using old complexity_analysis is rejected as 503
    wrong_oop = {
        "questions": [
            {
                "question_id": "parking-lot",
                "dimensions": _dims((4, 4, 4, 4), names=RUBRIC_DIMENSIONS),
                "summary": "Good OOP model.",
            }
        ],
        "summary": "Solid design.",
        "next_steps": ["Detail concurrent reservation locking."],
    }
    use_grader(_fake_grader({"content": "", "data": wrong_oop}))
    assert client.post(f"/api/v1/sessions/{sid}/report").status_code == 503

    # New OOP grading payload using design_tradeoffs succeeds
    good_oop = {
        "questions": [
            {
                "question_id": "parking-lot",
                "dimensions": _dims((4, 5, 4, 3), names=OOP_RUBRIC_DIMENSIONS),
                "summary": "Clear class boundaries and strategy pattern.",
            }
        ],
        "summary": "Strong OOP modeling with minor concurrency gaps.",
        "next_steps": ["Add explicit locking strategy for multi-gate entry."],
    }
    use_grader(_fake_grader({"content": "", "data": good_oop}))
    ok_resp = client.post(f"/api/v1/sessions/{sid}/report")
    assert ok_resp.status_code == 200, ok_resp.text
    assert [d["dimension"] for d in ok_resp.json()["questions"][0]["dimensions"]] == list(OOP_RUBRIC_DIMENSIONS)

    # Legacy saved OOP report (with complexity_analysis from before this change) still validates on GET
    legacy_session = make_session(["parking-lot"])
    legacy_sid = legacy_session["session_id"]
    legacy_report = {
        **ok_resp.json(),
        "session_id": legacy_sid,
        "questions": [
            {
                **ok_resp.json()["questions"][0],
                "dimensions": _dims((4, 4, 4, 4), names=RUBRIC_DIMENSIONS),
            }
        ],
    }
    app.state.store.save_report(legacy_sid, legacy_report, 4.0, legacy_report["generated_at"])
    loaded = client.get(f"/api/v1/sessions/{legacy_sid}/report")
    assert loaded.status_code == 200
    assert [d["dimension"] for d in loaded.json()["questions"][0]["dimensions"]] == list(RUBRIC_DIMENSIONS)
