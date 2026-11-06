"""The registry: every entry has a contract, a description the model reads, and a result type.

The registry is empty between the Lab 5 frame and the first HW2 tool, so the checks run over
the test-only probe from tests/support.py as well as over every registered entry. That keeps
the invariants proven instead of vacuous while there is nothing registered yet.
"""
import re

import pytest

from src import tools
from src.contracts import Contract
from src.tools import DELETES, EVERYONE, SIGNED_IN, Tool, tools_for
from support import ProbeArgs, probe

PROBE = probe()
ENTRIES = [PROBE, *tools.TOOLS.values()]


# ---------------------------------------------------------------- every entry


@pytest.mark.parametrize("tool", ENTRIES, ids=[tool.name for tool in ENTRIES])
def test_the_entry_is_well_formed(tool):
    assert is_identifier(tool.name), tool.name
    assert isinstance(tool.args, type) and issubclass(tool.args, Contract)
    assert set(tool.effect.split()) <= {"reads", "adds", "changes", "deletes"}
    assert tool.offered_to and tool.offered_to <= EVERYONE


@pytest.mark.parametrize("tool", ENTRIES, ids=[tool.name for tool in ENTRIES])
def test_the_model_reads_a_description_for_every_tool(tool):
    assert (tool.args.__doc__ or "").strip()


@pytest.mark.parametrize("tool", ENTRIES, ids=[tool.name for tool in ENTRIES])
def test_the_schema_comes_from_the_contract(tool):
    schema = tool.schema()["function"]
    assert schema["name"] == tool.name
    assert schema["description"] == (tool.args.__doc__ or "").strip()
    assert schema["parameters"] == tool.args.model_json_schema()
    assert schema["parameters"]["additionalProperties"] is False


def is_identifier(name: str) -> bool:
    """The model emits the name as a token, so keep it to characters that survive that."""
    return bool(re.fullmatch(r"[a-z][a-z0-9]*(_[a-z0-9]+)*", name))


# ---------------------------------------------------------------- least privilege


def test_a_visitor_is_never_offered_a_delete(monkeypatch):
    purge = Tool("purge_everything", ProbeArgs, PROBE.run, effect=DELETES)
    monkeypatch.setitem(tools.TOOLS, purge.name, purge)
    assert purge.name not in tools_for(None)
    assert purge.name in tools_for("s123")


def test_offered_to_decides_who_sees_a_tool(monkeypatch):
    signed_only = Tool("review_answer", ProbeArgs, PROBE.run, offered_to=SIGNED_IN)
    monkeypatch.setitem(tools.TOOLS, signed_only.name, signed_only)
    assert signed_only.name not in tools_for(None)
    assert signed_only.name in tools_for("s123")


def test_a_visitor_only_sees_the_tools_that_change_nothing_or_add_to_it(monkeypatch):
    read = Tool("read_probe", ProbeArgs, PROBE.run)
    purge = Tool("purge_everything", ProbeArgs, PROBE.run, effect=DELETES)
    monkeypatch.setitem(tools.TOOLS, read.name, read)
    monkeypatch.setitem(tools.TOOLS, purge.name, purge)
    offered = set(tools_for(None))
    assert offered == set(tools.TOOLS) - {"purge_everything"}
    assert "read_probe" in offered
