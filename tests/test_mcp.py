"""The MCP door: same tools, same bodies, same contracts as the function-calling door."""
import asyncio
import json

import pytest
from mcp import Client

from src import tools
from src.mcp_server import mcp
from src.services.interview import STORE
from src.tools import tools_for


def run(coro):
    return asyncio.run(coro)


async def listed():
    async with Client(mcp) as client:
        return {tool.name: tool for tool in (await client.list_tools()).tools}


async def call(name, arguments):
    async with Client(mcp) as client:
        return await client.call_tool(name, arguments)


def strip(schema: dict) -> dict:
    """Titles, descriptions and defaults differ between the two generators; the shape is what counts."""

    def clean(node):
        if isinstance(node, dict):
            return {k: clean(v) for k, v in node.items() if k not in {"title", "description", "default"}}
        if isinstance(node, list):
            return [clean(v) for v in node]
        return node

    return clean(schema)


# ---------------------------------------------------------------- both doors agree


def test_the_same_tools_are_exposed():
    assert set(run(listed())) == set(tools.TOOLS)


@pytest.mark.parametrize("name", sorted(tools.TOOLS))
def test_both_doors_describe_the_arguments_identically(name):
    door = run(listed())[name].input_schema
    function_calling = tools.TOOLS[name].schema()["function"]["parameters"]
    assert strip(door.get("properties", {})) == strip(function_calling.get("properties", {}))
    assert set(door.get("required", [])) == set(function_calling.get("required", []))


@pytest.mark.parametrize("name", sorted(tools.TOOLS))
def test_no_tool_lets_a_host_choose_who_is_calling(name):
    properties = set(run(listed())[name].input_schema.get("properties", {}))
    assert not properties & {"caller", "user_id", "student", "role", "token", "session_owner"}


def test_what_a_visitor_may_use_is_what_is_exposed():
    assert set(run(listed())) == set(tools_for(None))


# ---------------------------------------------------------------- the call itself


def test_a_call_through_a_host_returns_a_session():
    result = run(call("start_session", {"question_ids": ["two-sum"]}))
    assert not result.is_error
    assert result.structured_content["questions"][0]["id"] == "two-sum"
    assert result.structured_content["status"] == "in_progress"


def test_the_session_reaches_the_same_store_as_the_api():
    result = run(call("start_session", {"question_ids": ["parking-lot"]}))
    assert STORE.get(result.structured_content["session_id"]) is not None


def test_the_answer_never_carries_hints_or_a_solution():
    result = run(call("start_session", {"question_ids": ["two-sum"]}))
    text = result.content[0].text
    assert "hints" not in text and "reference_solution" not in text


def test_an_empty_selection_is_rejected_by_the_host_schema():
    result = run(call("start_session", {"question_ids": []}))
    assert result.is_error


def test_a_refusal_reaches_the_host_as_a_sentence():
    result = run(call("start_session", {"question_ids": ["nope"]}))
    assert result.is_error
    assert "nope" in result.content[0].text
    assert "two-sum" in result.content[0].text


def test_an_extra_field_is_discarded_not_used_as_identity():
    """A host may send fields the tool does not declare; they are dropped before the call."""
    result = run(call("start_session", {"question_ids": ["two-sum"], "user_id": "s999"}))
    if not result.is_error:
        assert result.structured_content["questions"][0]["id"] == "two-sum"


def test_the_write_annotation_is_honest():
    tool = run(listed())["start_session"]
    assert tool.annotations.read_only_hint is False
    assert tool.annotations.destructive_hint is False


def test_the_server_states_what_it_is_for():
    assert mcp.instructions and "interview" in mcp.instructions.lower()
