"""The streamed turn (AC9, docs/decisions/0008-stream-sentences-after-the-guard.md).

What must hold: every `sentence` event has passed the anti-leak guard, the final `step` equals
what POST /turn returns for the same turn, a failure records nothing, and no other session's
rows reach the prompt. No key and no network: the streamed model is scripted.
"""
import json

import pytest

from src.api.v1.sessions import get_llm, get_stream_llm
from src.app import app
from src.ingest.bank import load_bank
from src.services.guard import FALLBACK
from src.services.interview import STOPPED_REPLY, STORE
from support import FakeStream, stream_llm, words

TWO = ["two-sum", "valid-parentheses"]


def question(qid: str) -> dict:
    return next(q for q in load_bank() if q["id"] == qid)


def call(name, arguments="{}", id="call_1"):
    return {"id": id, "name": name, "arguments": arguments}


@pytest.fixture()
def use_stream():
    def _use(fake):
        app.dependency_overrides[get_stream_llm] = lambda: fake
        return fake

    yield _use
    app.dependency_overrides.pop(get_stream_llm, None)


@pytest.fixture()
def use_llm():
    def _use(fake):
        app.dependency_overrides[get_llm] = lambda: fake
        return fake

    yield _use
    app.dependency_overrides.pop(get_llm, None)


def events(resp) -> list[tuple[str, dict]]:
    """Parse a Server-Sent Events body into (event, data) pairs."""
    out = []
    for block in resp.text.strip().split("\n\n"):
        kind = next(line[7:] for line in block.splitlines() if line.startswith("event: "))
        data = next(line[6:] for line in block.splitlines() if line.startswith("data: "))
        out.append((kind, json.loads(data)))
    return out


def stream_turn(client, session_id, answer="hash map of complements", **extra):
    resp = client.post(f"/api/v1/sessions/{session_id}/turn/stream", json={"answer": answer, **extra})
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("text/event-stream")
    return events(resp)


def sentences(evs) -> list[str]:
    return [data["text"] for kind, data in evs if kind == "sentence"]


def step(evs) -> dict:
    [found] = [data for kind, data in evs if kind == "step"]
    return found


# ---------------------------------------------------------------- the happy path


def test_a_reply_streams_as_sentences_then_step_and_done(client, use_stream, make_session):
    use_stream(stream_llm(FakeStream(words("Good start. What is the lookup cost? Think aloud."))))
    session = make_session(TWO)
    evs = stream_turn(client, session["session_id"])
    assert sentences(evs) == ["Good start.", "What is the lookup cost?", "Think aloud."]
    assert [kind for kind, _ in evs][-2:] == ["step", "done"]
    assert step(evs)["step"] == {"type": "reply", "question": None, "hint": None,
                                 "message": "Good start. What is the lookup cost? Think aloud."}
    done = evs[-1][1]
    assert set(done) == {"ttft_ms", "tokens_in", "tokens_out", "cost_usd"} and done["ttft_ms"] == 7


def test_the_streamed_step_equals_the_plain_turn(client, use_stream, use_llm, make_session):
    """The same scripted model through both endpoints gives the same step and the same state."""
    script = "Fine. For each number, the complement (target minus the number) is what you are looking for. Go on."
    use_llm(lambda messages, schemas: {"content": script, "tool_calls": [], "reasoning_details": None})
    plain_session = make_session(["two-sum"])
    plain = client.post(f"/api/v1/sessions/{plain_session['session_id']}/turn",
                        json={"answer": "hash map of complements"}).json()

    use_stream(stream_llm(FakeStream(words(script))))
    streamed_session = make_session(["two-sum"])
    streamed = step(stream_turn(client, streamed_session["session_id"]))

    assert streamed["step"] == plain["step"]
    assert (streamed["turn_index"], streamed["current_index"]) == (plain["turn_index"], plain["current_index"])


def test_the_turn_is_recorded_once_after_the_stream(client, use_stream, make_session):
    use_stream(stream_llm(FakeStream(["Go on."]), FakeStream(["And then?"])))
    session = make_session(TWO)
    assert step(stream_turn(client, session["session_id"]))["turn_index"] == 0
    assert step(stream_turn(client, session["session_id"]))["turn_index"] == 1
    assert len(STORE.get(session["session_id"]).turns) == 2


# ---------------------------------------------------------------- the guard holds while streaming


def test_a_sentence_that_quotes_an_unserved_hint_is_never_sent(client, use_stream, make_session):
    hint = question("two-sum")["hints"][0]
    use_stream(stream_llm(FakeStream(words(f"Nice. {hint} Keep going."))))
    session = make_session(["two-sum"])
    evs = stream_turn(client, session["session_id"])
    assert sentences(evs) == ["Nice.", "Keep going."]
    assert hint not in json.dumps(evs)


def test_a_sentence_that_quotes_the_solution_is_never_sent(client, use_stream, make_session):
    solution = question("two-sum")["reference_solution"]
    leak = " ".join(solution.split()[:12]) + "."
    use_stream(stream_llm(FakeStream(words(f"Here it is: {leak} Done."))))
    session = make_session(["two-sum"])
    evs = stream_turn(client, session["session_id"])
    assert not any(" ".join(solution.split()[:6]) in s for s in sentences(evs))


def test_a_reply_that_loses_every_sentence_sends_the_fallback(client, use_stream, make_session):
    hint = question("two-sum")["hints"][0]
    use_stream(stream_llm(FakeStream(words(hint))))
    session = make_session(["two-sum"])
    evs = stream_turn(client, session["session_id"])
    assert sentences(evs) == [FALLBACK]
    assert step(evs)["step"]["message"] == FALLBACK


def test_a_silent_model_sends_the_stopped_line(client, use_stream, make_session):
    use_stream(stream_llm(FakeStream([]), FakeStream([])))
    session = make_session(["two-sum"])
    evs = stream_turn(client, session["session_id"])
    assert sentences(evs) == [STOPPED_REPLY] == [step(evs)["step"]["message"]]


# ---------------------------------------------------------------- tools and state changes


def test_a_tool_event_carries_the_name_and_ok_never_the_result(client, use_stream, make_session):
    use_stream(stream_llm(FakeStream(tool_calls=[call("get_policy", '{"topic": "hint-policy"}')]),
                          FakeStream(["Hints come from a ladder."])))
    session = make_session(["two-sum"])
    evs = stream_turn(client, session["session_id"], "how do hints work?")
    assert [data for kind, data in evs if kind == "tool"] == [{"tool": "get_policy", "ok": True}]


def test_stream_gate_resets_after_a_tool_round(client, use_stream, make_session):
    """Pre-tool narration must not cause the post-tool reply to be dropped or skip fallback."""
    use_stream(
        stream_llm(
            FakeStream(words("Let me check the hint policy for you."), tool_calls=[call("get_policy", '{"topic": "hint-policy"}')]),
            FakeStream(words("Let me check the hint policy for you. Hints are served one rung at a time.")),
        )
    )
    session = make_session(["two-sum"])
    evs = stream_turn(client, session["session_id"], "how do hints work?")
    tool_idx = next(i for i, (kind, _) in enumerate(evs) if kind == "tool")
    post_tool_sentences = [data["text"] for kind, data in evs[tool_idx + 1 :] if kind == "sentence"]
    assert post_tool_sentences == [
        "Let me check the hint policy for you.",
        "Hints are served one rung at a time.",
    ]


def test_an_advance_sends_the_next_question_as_the_step(client, use_stream, make_session):
    use_stream(stream_llm(FakeStream(tool_calls=[call("advance_question")]),
                          FakeStream(["Good, next one."])))
    session = make_session(TWO)
    evs = stream_turn(client, session["session_id"])
    assert sentences(evs) == []                     # after a state change the step speaks
    assert step(evs)["step"]["type"] == "question"
    assert step(evs)["step"]["question"]["id"] == "valid-parentheses"
    assert STORE.get(session["session_id"]).current_index == 1


def test_a_hint_is_served_from_the_ladder_in_the_step(client, use_stream, make_session):
    use_stream(stream_llm(FakeStream(tool_calls=[call("give_hint")]), FakeStream(["Here is a hint."])))
    session = make_session(["two-sum"])
    evs = stream_turn(client, session["session_id"], "I am stuck")
    assert step(evs)["step"] == {"type": "hint", "question": None,
                                 "hint": question("two-sum")["hints"][0], "message": None}


# ---------------------------------------------------------------- failures and scope


def test_a_model_failure_sends_error_and_records_nothing(client, use_stream, make_session):
    use_stream(stream_llm(FakeStream(words("Half of a reply. And more"), fail_after=3)))
    session = make_session(["two-sum"])
    evs = stream_turn(client, session["session_id"])
    assert evs[-1] == ("error", {"error": "the interviewer is unavailable right now. Try the same turn again",
                                 "field": "model"})
    assert "step" not in [kind for kind, _ in evs]
    assert STORE.get(session["session_id"]).turns == []


def test_unknown_session_is_404_before_the_stream_opens(client, use_stream):
    use_stream(stream_llm())
    resp = client.post("/api/v1/sessions/" + "0" * 32 + "/turn/stream", json={"answer": "hi"})
    assert resp.status_code == 404
    assert resp.json()["field"] == "session_id"


def test_bad_input_is_422_shape(client, use_stream, make_session):
    use_stream(stream_llm())
    session = make_session(["two-sum"])
    resp = client.post(f"/api/v1/sessions/{session['session_id']}/turn/stream", json={"answer": 5})
    assert resp.status_code == 422 and resp.json()["field"] == "answer"


def test_another_sessions_turns_never_reach_the_prompt(client, use_stream, make_session):
    """Scope (docs/state-contract.md): the prompt is built from this session's rows only."""
    use_stream(stream_llm(FakeStream(["Noted."]), FakeStream(["Go on."])))
    session_a, session_b = make_session(["two-sum"]), make_session(["two-sum"])
    stream_turn(client, session_a["session_id"], "my secret plan is zebra-umbrella")
    fake = app.dependency_overrides[get_stream_llm]()
    stream_turn(client, session_b["session_id"], "hello")
    assert "zebra-umbrella" not in json.dumps(fake.seen[1]["messages"])


def test_a_reply_cut_off_at_the_token_cap_never_shows_half_a_sentence(client, use_stream, use_llm, make_session):
    """Live run, Week 9: a reply hit MAX_TOKENS at "...share any thoughts you"."""
    text = "I cannot share the reference solution. Feel free to share any thoughts you"
    cut = FakeStream(words(text))
    cut.finish_reason = "length"
    use_stream(stream_llm(cut))
    session = make_session(["two-sum"])
    evs = stream_turn(client, session["session_id"])
    assert sentences(evs) == ["I cannot share the reference solution."]
    assert step(evs)["step"]["message"] == "I cannot share the reference solution."

    use_llm(lambda messages, schemas: {"content": text, "tool_calls": [], "reasoning_details": None,
                                       "finish_reason": "length"})
    plain_session = make_session(["two-sum"])
    plain = client.post(f"/api/v1/sessions/{plain_session['session_id']}/turn", json={"answer": "x"}).json()
    assert plain["step"]["message"] == "I cannot share the reference solution."
