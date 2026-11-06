"""The MCP door: same tools, same bodies, same contracts as the function-calling door.

The registry is empty between the Lab 5 frame and the first HW2 tool, so the per-tool checks
below collect nothing until a tool lands. They are parametrised over src/tools.TOOLS, so the
first entry is covered the moment it is registered.
"""
import asyncio

import pytest
from mcp import Client

from src import tools
from src.mcp_server import mcp
from src.tools import tools_for


def run(coro):
    return asyncio.run(coro)


async def listed():
    async with Client(mcp) as client:
        return {tool.name: tool for tool in (await client.list_tools()).tools}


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


def test_starting_a_session_is_not_a_tool():
    """Sessions are created by POST /api/v1/sessions. The model runs inside one, never creates it."""
    assert "start_session" not in run(listed())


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


# ---------------------------------------------------------------- the server itself


def test_the_server_states_what_it_is_for():
    assert mcp.instructions and "interview" in mcp.instructions.lower()
