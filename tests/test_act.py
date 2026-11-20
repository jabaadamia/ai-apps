"""The three gates, the log line, and the loop. No key, no network, no real model.

The registry is empty until the first HW2 tool lands, so every test here hands call_tool the
test-only probe from tests/support.py instead of reading src/tools.TOOLS.
"""
import json

import pytest

from src import act, tools
from src.act import MAX_ROUNDS, call_tool
from src.tools import SIGNED_IN, Tool, ToolFailure, tools_for
from support import ProbeArgs, ProbeOut, probe


class Recorder:
    """A stand-in body that records whether it was called."""

    def __init__(self, error: Exception | None = None):
        self.calls = []
        self.error = error

    def __call__(self, args):
        self.calls.append(args)
        if self.error is not None:
            raise self.error
        return ProbeOut(label=args.label)


def allowed(body=None) -> dict[str, Tool]:
    return {"probe": probe(body)}


@pytest.fixture
def log_at(tmp_path, monkeypatch):
    path = tmp_path / "logs" / "tools.jsonl"
    monkeypatch.setattr(act, "TOOL_LOG", path)
    return path


@pytest.fixture
def registered(monkeypatch):
    """The loop offers what the registry holds, so a tool has to be in it to be callable."""
    body = Recorder()
    monkeypatch.setitem(tools.TOOLS, "probe", probe(body))
    return body


def lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


# ---------------------------------------------------------------- gate 1: offered?


def test_a_tool_that_was_not_offered_is_refused(log_at):
    out = call_tool({"name": "probe", "arguments": "{}"}, tools_for(None))
    assert out["ok"] is False
    assert "no tool named 'probe' is available" in out["error"]


def test_the_allowed_set_is_what_counts_not_the_registry(log_at, monkeypatch):
    """A tool can exist in TOOLS and still be unofferable to this caller."""
    body = Recorder()
    monkeypatch.setitem(tools.TOOLS, "probe", probe(body))
    out = call_tool({"name": "probe", "arguments": "{}"}, allowed={})
    assert out["ok"] is False and body.calls == []


# ---------------------------------------------------------------- gate 2: the contract


def test_bad_arguments_are_refused_before_the_tool_runs(log_at):
    body = Recorder()
    out = call_tool({"name": "probe", "arguments": '{"label": "Two Sum"}'}, allowed(body))
    assert out["ok"] is False
    assert out["error"].startswith("invalid arguments:")
    assert "label" in out["error"]
    assert body.calls == []


def test_a_field_the_model_invented_is_refused(log_at):
    out = call_tool({"name": "probe", "arguments": '{"label": "two-sum", "user_id": "s999"}'},
                    allowed())
    assert out["ok"] is False
    assert "user_id" in out["error"]


@pytest.mark.parametrize(
    "arguments",
    ["not json at all", "{", '{"label": 1}', '{"label": ""}', "[]", '"two-sum"'],
)
def test_arguments_that_do_not_satisfy_the_contract_are_refused(log_at, arguments):
    out = call_tool({"name": "probe", "arguments": arguments}, allowed())
    assert out["ok"] is False
    assert out["error"].startswith("invalid arguments:")


def test_arguments_that_are_not_a_string_are_refused(log_at):
    out = call_tool({"name": "probe", "arguments": {"label": "two-sum"}}, allowed())
    assert out["ok"] is False
    assert "JSON object string" in out["error"]


def test_missing_arguments_mean_no_arguments(log_at):
    out = call_tool({"name": "probe"}, allowed())
    assert out == {"ok": True, "result": {"label": "probe"}}


# ---------------------------------------------------------------- gate 3: the tool


def test_a_contract_valid_call_returns_the_result(log_at):
    out = call_tool({"name": "probe", "arguments": '{"label": "two-sum"}'}, allowed())
    assert out == {"ok": True, "result": {"label": "two-sum"}}


def test_a_tool_failure_reaches_the_model_as_text(log_at):
    body = Recorder(error=ToolFailure("no probe labelled nope. Available labels: two-sum"))
    out = call_tool({"name": "probe", "arguments": "{}"}, allowed(body))
    assert out["ok"] is False
    assert "nope" in out["error"] and "two-sum" in out["error"]


def test_a_bug_becomes_a_sentence_and_keeps_its_details_out(log_at):
    body = Recorder(error=RuntimeError("boom at /etc/passwd line 12"))
    out = call_tool({"name": "probe", "arguments": "{}"}, allowed(body))
    assert out["ok"] is False
    assert "/etc/passwd" not in out["error"] and "Traceback" not in out["error"]


@pytest.mark.parametrize(
    "call",
    [None, {}, {"name": None}, {"name": 5}, {"name": ""}, {"name": ["x"]},
     {"name": "probe", "arguments": None}, {"name": "probe", "arguments": 5}],
)
def test_call_tool_never_raises(log_at, call):
    assert isinstance(call_tool(call, allowed()), dict)


# ---------------------------------------------------------------- the log line


def test_one_line_per_call(log_at):
    call_tool({"name": "probe"}, allowed())
    call_tool({"name": "nope", "arguments": "{}"}, tools_for(None))
    assert len(lines(log_at)) == 2


def test_the_line_carries_the_agreed_fields(log_at):
    call_tool({"name": "probe"}, allowed())
    assert set(lines(log_at)[0]) == {"ts", "tool", "ok", "latency_ms"}


def test_a_refusal_is_logged_with_a_kind(log_at):
    call_tool({"name": "nope", "arguments": "{}"}, tools_for(None))
    call_tool({"name": "probe"}, allowed())
    call_tool({"name": "probe", "arguments": "{"}, allowed())
    kinds = [line.get("error_kind") for line in lines(log_at)]
    assert kinds == ["not_offered", None, "invalid_arguments"]


def test_the_line_holds_no_caller_and_no_argument_values(log_at):
    call_tool({"name": "probe", "arguments": '{"label": "two-sum"}'}, allowed(), caller="s123")
    raw = log_at.read_text(encoding="utf-8")
    assert "s123" not in raw and "two-sum" not in raw


# ---------------------------------------------------------------- the loop


def turn(content=None, calls=None, reasoning=None):
    return {"content": content, "tool_calls": calls or [], "reasoning_details": reasoning}


def tool_call(name="probe", arguments='{"label": "two-sum"}', id="call_1"):
    return {"id": id, "name": name, "arguments": arguments}


def fake_llm(*turns):
    queue = list(turns)

    def _llm(messages, schemas):
        _llm.seen.append({"messages": [dict(m) for m in messages], "schemas": schemas})
        return queue.pop(0)

    _llm.seen = []
    return _llm


def test_an_answer_without_tools_comes_back_as_an_answer(log_at, registered):
    llm = fake_llm(turn(content="What is the time complexity of two-sum?"))
    reply = act.act("Give me a question", llm=llm)
    assert reply.status == "answered"
    assert reply.text == "What is the time complexity of two-sum?"
    assert reply.calls == []


def test_a_tool_result_is_fed_back_to_the_model(log_at, registered):
    llm = fake_llm(turn(calls=[tool_call()]), turn(content="Here is the label."))
    reply = act.act("Echo two-sum", llm=llm)
    assert reply.status == "answered"
    assert len(reply.calls) == 1 and reply.calls[0]["ok"] is True
    assert registered.calls
    tool_message = llm.seen[1]["messages"][-1]
    assert tool_message["role"] == "tool"
    assert json.loads(tool_message["content"])["result"] == {"label": "two-sum"}


def test_a_refusal_goes_back_as_an_error_not_an_exception(log_at):
    llm = fake_llm(turn(calls=[tool_call(name="delete_everything")]),
                   turn(content="I cannot do that."))
    reply = act.act("Delete everything", llm=llm)
    assert reply.status == "answered"
    assert reply.calls[0]["ok"] is False
    payload = json.loads(llm.seen[1]["messages"][-1]["content"])
    assert "error" in payload and "result" not in payload


def test_the_assistant_turn_echoes_tool_calls_and_reasoning(log_at, registered):
    llm = fake_llm(turn(calls=[tool_call()], reasoning="thinking"), turn(content="done"))
    act.act("Echo two-sum", llm=llm)
    echoed = llm.seen[1]["messages"][-2]
    assert echoed["role"] == "assistant"
    assert echoed["tool_calls"][0]["function"]["name"] == "probe"
    assert echoed["reasoning_details"] == "thinking"


def test_the_loop_stops_after_max_rounds(log_at, registered):
    llm = fake_llm(*[turn(calls=[tool_call()]) for _ in range(MAX_ROUNDS + 2)])
    reply = act.act("Keep going", llm=llm)
    assert reply.status == "stopped"
    assert str(MAX_ROUNDS) in reply.text
    assert len(reply.calls) == MAX_ROUNDS
    assert len(llm.seen) == MAX_ROUNDS


def test_an_empty_answer_gets_one_nudge_then_stops(log_at):
    llm = fake_llm(turn(content="   "), turn(content=""))
    reply = act.act("Say nothing", llm=llm)
    assert reply.status == "stopped"
    assert reply.text.strip()
    assert len(llm.seen) == 2
    assert "no text and no tool call" in llm.seen[1]["messages"][-1]["content"]


def test_a_nudged_model_that_answers_is_an_answer(log_at):
    llm = fake_llm(turn(content="   "), turn(content="Here is the answer."))
    reply = act.act("Say something", llm=llm)
    assert reply.status == "answered"
    assert reply.text == "Here is the answer."


def test_an_empty_registry_is_still_a_valid_model_call(log_at, monkeypatch):
    monkeypatch.setattr(tools, "TOOLS", {})
    llm = fake_llm(turn(content="ok"))
    act.act("hi", llm=llm)
    assert llm.seen[0]["schemas"] == []


def test_only_the_tools_this_caller_may_use_are_offered(log_at, monkeypatch):
    monkeypatch.setitem(tools.TOOLS, "review_answer",
                        Tool("review_answer", ProbeArgs, probe().run, offered_to=SIGNED_IN))
    llm = fake_llm(turn(content="ok"))
    act.act("hi", caller=None, llm=llm)
    offered = {schema["function"]["name"] for schema in llm.seen[0]["schemas"]}
    assert offered == set(tools_for(None))
    assert "review_answer" not in offered


def test_a_caller_can_narrow_the_tool_set(log_at):
    """The turn endpoint offers its session tools this way: built per call, not registered."""
    llm = fake_llm(turn(content="ok"))
    act.act("hi", tools={"probe": probe()}, llm=llm)
    offered = {schema["function"]["name"] for schema in llm.seen[0]["schemas"]}
    assert offered == {"probe"}


def test_a_caller_can_set_the_system_prompt(log_at):
    llm = fake_llm(turn(content="ok"))
    act.act("hi", system="You are one turn of an interview.", llm=llm)
    assert llm.seen[0]["messages"][0] == {
        "role": "system", "content": "You are one turn of an interview."
    }


# ---------------------------------------------------------------- Week 6: the streamed loop

from support import FakeStream, stream_llm  # noqa: E402


def drain(gen):
    """Run act_events to the end: (events, the Reply it returned)."""
    events = []
    while True:
        try:
            events.append(next(gen))
        except StopIteration as stop:
            return events, stop.value


def test_act_events_streams_text_and_returns_the_same_reply_as_act(log_at, registered):
    llm = stream_llm(FakeStream(["What is ", "the complexity?"]))
    events, reply = drain(act.act_events("Give me a question", llm=llm))
    assert [e for e in events if e[0] == "text"] == [("text", {"text": "What is "}),
                                                     ("text", {"text": "the complexity?"})]
    assert reply.status == "answered" and reply.text == "What is the complexity?"


def test_act_events_runs_tools_through_the_same_gates(log_at, registered):
    llm = stream_llm(
        FakeStream(tool_calls=[tool_call(), tool_call("not_offered", "{}", "call_2"),
                               tool_call(arguments='{"label": "two-sum", "extra": 1}', id="call_3")]),
        FakeStream(["Done."]),
    )
    events, reply = drain(act.act_events("Use the probe", llm=llm))
    assert [e[1] for e in events if e[0] == "tool"] == [
        {"tool": "probe", "ok": True}, {"tool": "not_offered", "ok": False}, {"tool": "probe", "ok": False}]
    assert len(registered.calls) == 1                     # only the contract-valid call ran
    assert reply.text == "Done."
    assert [line["error_kind"] for line in lines(log_at) if not line["ok"]] == \
        ["not_offered", "invalid_arguments"]


def test_act_events_reports_each_model_round(log_at, registered):
    from types import SimpleNamespace
    usage = SimpleNamespace(prompt_tokens=100, completion_tokens=10, cost=0.0001)
    llm = stream_llm(FakeStream(tool_calls=[tool_call()], usage=usage), FakeStream(["Ok."], usage=usage))
    events, _ = drain(act.act_events("go", llm=llm))
    rounds = [e[1] for e in events if e[0] == "round"]
    assert len(rounds) == 2 and rounds[1]["tokens_in"] == 100 and rounds[1]["ttft_ms"] == 7


def test_act_events_nudges_once_then_stops(log_at):
    llm = stream_llm(FakeStream([]), FakeStream([]))
    _, reply = drain(act.act_events("go", llm=llm, tools={}))
    assert reply.status == "stopped" and len(llm.seen) == 2
