"""The three gates, the log line, and the loop. No key, no network, no real model."""
import json

import pytest
from pydantic import BaseModel

from src import act, tools
from src.act import MAX_ROUNDS, call_tool
from src.contracts import StartSession
from src.tools import Tool, ToolFailure, tools_for


class Output(BaseModel):
    ok: bool = True


class Recorder:
    """A stand-in tool body that records whether it was called."""

    def __init__(self, error: Exception | None = None):
        self.calls = []
        self.error = error

    def __call__(self, args):
        self.calls.append(args)
        if self.error is not None:
            raise self.error
        return Output()


def probe(body: Recorder) -> dict[str, Tool]:
    return {"probe": Tool("probe", StartSession, body)}


@pytest.fixture
def log_at(tmp_path, monkeypatch):
    path = tmp_path / "logs" / "tools.jsonl"
    monkeypatch.setattr(act, "TOOL_LOG", path)
    return path


def lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


# ---------------------------------------------------------------- gate 1: offered?


def test_a_tool_that_was_not_offered_is_refused(log_at):
    out = call_tool({"name": "nope", "arguments": "{}"}, tools_for(None))
    assert out["ok"] is False
    assert "no tool named 'nope' is available" in out["error"]


def test_the_allowed_set_is_what_counts_not_the_registry(log_at, monkeypatch):
    """A tool can exist in TOOLS and still be unofferable to this caller."""
    body = Recorder()
    monkeypatch.setitem(tools.TOOLS, "probe", Tool("probe", StartSession, body))
    out = call_tool({"name": "probe", "arguments": "{}"}, allowed={})
    assert out["ok"] is False and body.calls == []


# ---------------------------------------------------------------- gate 2: the contract


def test_bad_arguments_are_refused_before_the_tool_runs(log_at):
    body = Recorder()
    out = call_tool({"name": "probe", "arguments": '{"question_ids": ["Two Sum"]}'}, probe(body))
    assert out["ok"] is False
    assert out["error"].startswith("invalid arguments:")
    assert "question_ids" in out["error"]
    assert body.calls == []


def test_a_field_the_model_invented_is_refused(log_at):
    out = call_tool(
        {"name": "start_session", "arguments": '{"question_ids": ["two-sum"], "user_id": "s999"}'},
        tools_for(None),
    )
    assert out["ok"] is False
    assert "user_id" in out["error"]


@pytest.mark.parametrize(
    "arguments",
    ["not json at all", "{", '{"question_ids": [1]}', '{"question_ids": []}', "[]", '"two-sum"'],
)
def test_arguments_that_do_not_satisfy_the_contract_are_refused(log_at, arguments):
    out = call_tool({"name": "start_session", "arguments": arguments}, tools_for(None))
    assert out["ok"] is False
    assert out["error"].startswith("invalid arguments:")


def test_arguments_that_are_not_a_string_are_refused(log_at):
    out = call_tool({"name": "start_session", "arguments": {"question_ids": ["two-sum"]}},
                    tools_for(None))
    assert out["ok"] is False
    assert "JSON object string" in out["error"]


def test_missing_arguments_mean_no_arguments(log_at):
    out = call_tool({"name": "start_session"}, tools_for(None))
    assert out["ok"] is True
    assert len(out["result"]["questions"]) == 3


# ---------------------------------------------------------------- gate 3: the tool


def test_a_contract_valid_call_returns_the_result(log_at):
    out = call_tool({"name": "start_session", "arguments": '{"question_ids": ["two-sum"]}'},
                    tools_for(None))
    assert out["ok"] is True
    assert [q["id"] for q in out["result"]["questions"]] == ["two-sum"]
    assert out["result"]["session_id"]


def test_a_tool_failure_reaches_the_model_as_text(log_at):
    out = call_tool({"name": "start_session", "arguments": '{"question_ids": ["nope"]}'},
                    tools_for(None))
    assert out["ok"] is False
    assert "nope" in out["error"] and "two-sum" in out["error"]


def test_a_bug_becomes_a_sentence_and_keeps_its_details_out(log_at):
    body = Recorder(error=RuntimeError("boom at /etc/passwd line 12"))
    out = call_tool({"name": "probe", "arguments": "{}"}, probe(body))
    assert out["ok"] is False
    assert "/etc/passwd" not in out["error"] and "Traceback" not in out["error"]


@pytest.mark.parametrize(
    "call",
    [None, {}, {"name": None}, {"name": 5}, {"name": ""}, {"name": ["x"]},
     {"name": "start_session", "arguments": None}, {"name": "start_session", "arguments": 5}],
)
def test_call_tool_never_raises(log_at, call):
    assert isinstance(call_tool(call, tools_for(None)), dict)


# ---------------------------------------------------------------- the log line


def test_one_line_per_call(log_at):
    call_tool({"name": "start_session", "arguments": "{}"}, tools_for(None))
    call_tool({"name": "nope", "arguments": "{}"}, tools_for(None))
    assert len(lines(log_at)) == 2


def test_the_line_carries_the_agreed_fields(log_at):
    call_tool({"name": "start_session", "arguments": "{}"}, tools_for(None))
    assert set(lines(log_at)[0]) == {"ts", "tool", "ok", "latency_ms"}


def test_a_refusal_is_logged_with_a_kind(log_at):
    call_tool({"name": "nope", "arguments": "{}"}, tools_for(None))
    call_tool({"name": "start_session", "arguments": "{}"}, tools_for(None))
    call_tool({"name": "start_session", "arguments": "{"}, tools_for(None))
    kinds = [line.get("error_kind") for line in lines(log_at)]
    assert kinds == ["not_offered", None, "invalid_arguments"]


def test_the_line_holds_no_caller_and_no_argument_values(log_at):
    call_tool({"name": "start_session", "arguments": '{"question_ids": ["two-sum"]}'},
              tools_for(None), caller="s123")
    raw = log_at.read_text(encoding="utf-8")
    assert "s123" not in raw and "two-sum" not in raw


# ---------------------------------------------------------------- the loop


def turn(content=None, calls=None, reasoning=None):
    return {"content": content, "tool_calls": calls or [], "reasoning_details": reasoning}


def tool_call(name="start_session", arguments='{"question_ids": ["two-sum"]}', id="call_1"):
    return {"id": id, "name": name, "arguments": arguments}


def fake_llm(*turns):
    queue = list(turns)

    def _llm(messages, schemas):
        _llm.seen.append({"messages": [dict(m) for m in messages], "schemas": schemas})
        return queue.pop(0)

    _llm.seen = []
    return _llm


def test_an_answer_without_tools_comes_back_as_an_answer(log_at):
    llm = fake_llm(turn(content="What is the time complexity of two-sum?"))
    reply = act.act("Give me a question", llm=llm)
    assert reply.status == "answered"
    assert reply.text == "What is the time complexity of two-sum?"
    assert reply.calls == []


def test_a_tool_result_is_fed_back_to_the_model(log_at):
    llm = fake_llm(turn(calls=[tool_call()]), turn(content="Here is two-sum."))
    reply = act.act("Start a session on two-sum", llm=llm)
    assert reply.status == "answered"
    assert len(reply.calls) == 1 and reply.calls[0]["ok"] is True
    tool_message = llm.seen[1]["messages"][-1]
    assert tool_message["role"] == "tool"
    assert json.loads(tool_message["content"])["result"]["session_id"]


def test_a_refusal_goes_back_as_an_error_not_an_exception(log_at):
    llm = fake_llm(turn(calls=[tool_call(name="delete_everything")]), turn(content="I cannot do that."))
    reply = act.act("Delete everything", llm=llm)
    assert reply.status == "answered"
    assert reply.calls[0]["ok"] is False
    payload = json.loads(llm.seen[1]["messages"][-1]["content"])
    assert "error" in payload and "result" not in payload


def test_the_assistant_turn_echoes_tool_calls_and_reasoning(log_at):
    llm = fake_llm(turn(calls=[tool_call()], reasoning="thinking"), turn(content="done"))
    act.act("Start a session", llm=llm)
    echoed = llm.seen[1]["messages"][-2]
    assert echoed["role"] == "assistant"
    assert echoed["tool_calls"][0]["function"]["name"] == "start_session"
    assert echoed["reasoning_details"] == "thinking"


def test_the_loop_stops_after_max_rounds(log_at):
    llm = fake_llm(*[turn(calls=[tool_call()]) for _ in range(MAX_ROUNDS + 2)])
    reply = act.act("Keep going", llm=llm)
    assert reply.status == "stopped"
    assert str(MAX_ROUNDS) in reply.text
    assert len(reply.calls) == MAX_ROUNDS
    assert len(llm.seen) == MAX_ROUNDS


def test_an_empty_answer_is_not_passed_off_as_an_answer(log_at):
    reply = act.act("Say nothing", llm=fake_llm(turn(content="   ")))
    assert reply.status == "stopped"
    assert reply.text.strip()


def test_only_the_tools_this_caller_may_use_are_offered(log_at):
    llm = fake_llm(turn(content="ok"))
    act.act("hi", caller=None, llm=llm)
    offered = {schema["function"]["name"] for schema in llm.seen[0]["schemas"]}
    assert offered == set(tools_for(None))
