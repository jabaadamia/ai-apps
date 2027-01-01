"""run_tests: the bank's own reference solutions pass, and nothing the tests know reaches the model.

The gate, schema and MCP checks that every tool gets are in tests/test_contracts.py,
tests/test_tools.py and tests/test_mcp.py, parametrised over the registry. This file holds what is
particular to this tool: the hidden tests are correct, the result carries no data, and a refused
call never starts a process.
"""
import json

import pytest
from pydantic import ValidationError

from src import act, runner, tools
from src.act import call_tool
from src.contracts import RunTests
from src.ingest.bank import load_bank
from src.schemas.run import RunOut
from src.tools import ToolFailure, tools_for

BANK = load_bank()
CODING = [q for q in BANK if q["kind"] == "coding"]
ids = [q["id"] for q in CODING]


def call(arguments: dict, caller: str | None = None) -> dict:
    """One call exactly as the model sends it, through the three gates."""
    return call_tool({"id": "t1", "name": "run_tests", "arguments": json.dumps(arguments)},
                     tools_for(caller), caller)


@pytest.fixture
def no_process(monkeypatch):
    """Fail the test if anything tries to start a process."""
    def refuse(*args, **kwargs):
        raise AssertionError("a process was started")
    monkeypatch.setattr(runner.subprocess, "Popen", refuse)


# ---------------------------------------------------------------- the hidden tests are right


@pytest.mark.parametrize("question", CODING, ids=ids)
def test_every_coding_question_has_hidden_tests_and_names_its_function(question):
    assert question["entry"].isidentifier()
    assert f"{question['entry']}(" in question["statement"]
    assert len(question["tests"]) >= 6
    assert all(set(test) == {"args", "expect"} and isinstance(test["args"], list)
               for test in question["tests"])


@pytest.mark.parametrize("question", CODING, ids=ids)
def test_the_reference_solution_passes_its_own_hidden_tests(question):
    """The strongest check in the slice: if a hidden case were wrong, the reference would fail it."""
    result = tools.run_tests(RunTests(question_id=question["id"], code=question["reference_solution"]))
    assert result.status == "passed", result.message
    assert result.passed == result.total == len(question["tests"])


@pytest.mark.parametrize("question", CODING, ids=ids)
@pytest.mark.parametrize("returns", ["None", "args"], ids=["wrong", "echo"])
def test_no_test_data_appears_in_what_the_tool_returns(question, returns):
    code = f"def {question['entry']}(*args):\n    return {returns}\n"
    out = call({"question_id": question["id"], "code": code})
    assert out["ok"] and out["result"]["status"] in {"failed", "error"}
    seen = json.dumps(out["result"])
    assert question["reference_solution"] not in seen
    for test in question["tests"]:
        # A bare integer (not bool) would match test counts like "test 1 of 6" in the summary.
        if isinstance(test["expect"], bool) or not isinstance(test["expect"], int):
            assert json.dumps(test["expect"]) not in seen
        assert json.dumps(test["args"]) not in seen
        for arg in test["args"]:
            if not isinstance(arg, int):  # a bare integer would match a test number
                assert json.dumps(arg) not in seen


# ---------------------------------------------------------------- refused before any process


@pytest.mark.parametrize("arguments, field", [
    ({"question_id": "two-sum", "code": ""}, "code"),
    ({"question_id": "two-sum", "code": "x" * 20_001}, "code"),
    ({"question_id": "two-sum", "code": "def two_sum(a, b):\n    return '\x00'\n"}, "code"),
    ({"question_id": "../../data/questions.json", "code": "pass"}, "question_id"),
    ({"question_id": "two-sum", "code": "pass", "user_id": "s999"}, "user_id"),
    ({"code": "pass"}, "question_id"),
], ids=["empty", "too-long", "nul-byte", "path", "user-id", "no-question"])
def test_bad_arguments_are_refused_before_any_process_starts(no_process, arguments, field):
    out = call(arguments)
    assert not out["ok"]
    assert out["error"].startswith("invalid arguments") and field in out["error"]


def test_the_longest_code_the_contract_allows_is_accepted():
    assert len(RunTests(question_id="two-sum", code="#" * 20_000).code) == 20_000
    with pytest.raises(ValidationError):
        RunTests(question_id="two-sum", code="#" * 20_001)


def test_an_unknown_question_is_a_failure_the_model_can_act_on(no_process):
    with pytest.raises(ToolFailure, match="there is no question called 'a1'; ask which question"):
        tools.run_tests(RunTests(question_id="a1", code="pass"))


def test_a_design_question_has_nothing_to_execute(no_process):
    out = call({"question_id": "parking-lot", "code": "class ParkingLot:\n    pass\n"})
    assert not out["ok"]
    assert "parking-lot is a design question, so there is nothing to execute" in out["error"]


# ---------------------------------------------------------------- the result and the log


def test_the_result_counts_always_add_up():
    with pytest.raises(ValidationError):
        RunOut(question_id="two-sum", status="failed", passed=2, failed=1, total=6,
               failures=[], message="m")


def test_offered_to_visitors_and_signed_in_callers_alike():
    assert "run_tests" in tools_for(None) and "run_tests" in tools_for("s123")


def test_the_log_line_never_carries_the_code(monkeypatch, tmp_path):
    log = tmp_path / "tools.jsonl"
    monkeypatch.setattr(act, "TOOL_LOG", log)
    marker = "CANDIDATE_CODE_MARKER_8231"
    call({"question_id": "two-sum", "code": f"# {marker}\ndef two_sum(nums, target):\n    return [0, 1]\n"})
    text = log.read_text(encoding="utf-8")
    line = json.loads(text)
    assert set(line) == {"ts", "tool", "ok", "latency_ms"}
    assert marker not in text and "two-sum" not in text
