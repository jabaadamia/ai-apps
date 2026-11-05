"""The registry: every entry has a contract, a description the model reads, and a result type."""
import json
import re

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from src import tools
from src.app import app
from src.contracts import Contract, StartSession
from src.schemas.sessions import SessionOut
from src.services.interview import STORE
from src.tools import DELETES, SIGNED_IN, EVERYONE, Tool, ToolFailure, tools_for

BANK_IDS = ["two-sum", "valid-parentheses", "parking-lot"]


def run(tool_name: str, args: Contract) -> BaseModel:
    return tools.TOOLS[tool_name].run(args)


# ---------------------------------------------------------------- every entry


@pytest.mark.parametrize("name", sorted(tools.TOOLS))
def test_the_entry_is_well_formed(name):
    tool = tools.TOOLS[name]
    assert tool.name == name
    assert isinstance(tool.args, type) and issubclass(tool.args, Contract)
    assert set(tool.effect.split()) <= {"reads", "adds", "changes", "deletes"}
    assert tool.offered_to and tool.offered_to <= EVERYONE


@pytest.mark.parametrize("name", sorted(tools.TOOLS))
def test_the_model_reads_a_description_for_every_tool(name):
    tool = tools.TOOLS[name]
    assert (tool.args.__doc__ or "").strip()


@pytest.mark.parametrize("name", sorted(tools.TOOLS))
def test_tool_names_are_identifiers_the_model_can_emit(name):
    assert re.fullmatch(r"[a-z][a-z0-9]*(_[a-z0-9]+)*", name), name


@pytest.mark.parametrize("name", sorted(tools.TOOLS))
def test_the_schema_comes_from_the_contract(name):
    tool = tools.TOOLS[name]
    schema = tool.schema()["function"]
    assert schema["name"] == name
    assert schema["description"] == (tool.args.__doc__ or "").strip()
    assert schema["parameters"] == tool.args.model_json_schema()
    assert schema["parameters"]["additionalProperties"] is False


# ---------------------------------------------------------------- least privilege


def test_a_visitor_is_never_offered_a_delete(monkeypatch):
    purge = Tool("purge_everything", StartSession, lambda args: None, effect=DELETES)
    monkeypatch.setitem(tools.TOOLS, purge.name, purge)
    assert purge.name not in tools_for(None)
    assert purge.name in tools_for("s123")


def test_offered_to_decides_who_sees_a_tool(monkeypatch):
    signed_only = Tool("review_answer", StartSession, lambda args: None, offered_to=SIGNED_IN)
    monkeypatch.setitem(tools.TOOLS, signed_only.name, signed_only)
    assert signed_only.name not in tools_for(None)
    assert signed_only.name in tools_for("s123")


def test_every_visitor_tool_is_a_read_or_an_add():
    assert all(t.effect != DELETES for t in tools_for(None).values())


# ---------------------------------------------------------------- start_session


def test_the_whole_bank_in_order():
    result = run("start_session", StartSession())
    assert isinstance(result, SessionOut)
    assert [q.id for q in result.questions] == BANK_IDS
    assert result.status == "in_progress" and result.current_index == 0


def test_a_caller_can_pick_the_questions():
    result = run("start_session", StartSession(question_ids=["parking-lot"]))
    assert [q.id for q in result.questions] == ["parking-lot"]


def test_hints_and_the_solution_never_leave_the_tool():
    payload = run("start_session", StartSession()).model_dump_json()
    assert "hints" not in json.loads(payload)["questions"][0]
    assert "reference_solution" not in payload


def test_the_result_is_json_ready_for_the_log():
    dumped = run("start_session", StartSession()).model_dump(mode="json")
    assert json.loads(json.dumps(dumped))["questions"][0]["id"] == "two-sum"


def test_an_unknown_id_fails_with_the_options_listed():
    with pytest.raises(ToolFailure) as caught:
        run("start_session", StartSession(question_ids=["nope"]))
    message = str(caught.value)
    assert "nope" in message
    assert all(bank_id in message for bank_id in BANK_IDS)


def test_a_failure_leaks_no_path_and_no_traceback():
    with pytest.raises(ToolFailure) as caught:
        run("start_session", StartSession(question_ids=["nope"]))
    message = str(caught.value)
    assert "/" not in message and "Traceback" not in message
    assert "questions.json" not in message


# ---------------------------------------------------------------- one store


def test_the_tool_and_the_api_share_one_store():
    started = run("start_session", StartSession(question_ids=["two-sum"]))
    assert STORE.get(started.session_id) is not None

    response = TestClient(app).post("/api/v1/sessions", json={"question_ids": ["two-sum"]})
    assert response.status_code == 201
    assert STORE.get(response.json()["session_id"]) is not None
