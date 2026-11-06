"""The runner's boundary: what candidate code can and cannot do to the process that runs it.

Each test sends real code through src/runner.run with a small hidden-test set, and reads only what
the model would read: status, counts, failures, message. The limits that rely on setrlimit are
proven on Linux, which is what CI runs. Windows has no setrlimit and macOS does not enforce
RLIMIT_AS; those tests say so in their skip reason instead of passing on a weaker check.
"""
import os
import sys
import time
from pathlib import Path

import pytest

from src import harness, runner
from src.ingest.bank import load_bank

DOUBLE = [{"args": [n], "expect": 2 * n} for n in (1, 2, 3, 4)]
CORRECT = "def solve(n):\n    return n * 2\n"

NO_SETRLIMIT = pytest.mark.skipif(
    sys.platform == "win32", reason="Windows has no setrlimit; there the wall clock is the only limit")
LINUX_ONLY = pytest.mark.skipif(
    sys.platform != "linux", reason="needs Linux: exact rlimit values, os.fork and /proc")


def run(code: str, tests=DOUBLE, entry: str = "solve"):
    return runner.run("probe-question", entry, tests, code)


def seen_by_model(result) -> str:
    return result.model_dump_json()


def counts_add_up(result) -> bool:
    return result.passed + result.failed == result.total


# ---------------------------------------------------------------- verdicts


def test_a_correct_solution_passes():
    result = run(CORRECT)
    assert (result.status, result.passed, result.failed, result.total) == ("passed", 4, 0, 4)
    assert result.failures == []


def test_a_wrong_answer_is_counted_and_the_data_stays_out():
    tests = [{"args": [n], "expect": 2 * n} for n in (7001, 7002, 7003, 7004)]
    result = run("def solve(n):\n    return n * 2 if n == 7001 else n + 1\n", tests)
    assert (result.status, result.passed, result.failed, result.total) == ("failed", 1, 3, 4)
    assert result.failures == [
        "test 2 of 4: wrong answer", "test 3 of 4: wrong answer", "test 4 of 4: wrong answer"]
    assert "3 of 4" in result.message
    for n in (7001, 7002, 7003, 7004, 14002, 14004, 14006, 14008):
        assert str(n) not in seen_by_model(result)


def test_no_more_than_three_reasons_reach_the_model():
    tests = [{"args": [n], "expect": 2 * n} for n in range(1, 6)]
    result = run("def solve(n):\n    return -1\n", tests)
    assert (result.failed, len(result.failures)) == (5, 3)


def test_a_solution_that_hardcodes_the_published_examples_fails():
    question = next(q for q in load_bank() if q["id"] == "two-sum")
    memorised = (
        "def two_sum(nums, target):\n"
        "    known = {(2, 7, 11, 15): [0, 1], (3, 2, 4): [1, 2]}\n"
        "    return known.get(tuple(nums), [0, 1])\n"
    )
    result = runner.run("two-sum", question["entry"], question["tests"], memorised)
    assert result.status == "failed"
    assert 0 < result.passed < result.total


def test_each_case_runs_in_a_fresh_process():
    """A global the first case mutates is gone in the second: one process per case."""
    code = "calls = []\ndef solve(n):\n    calls.append(n)\n    return n * 2 if len(calls) == 1 else -1\n"
    assert run(code).status == "passed"


def test_the_comparison_is_strict_about_types_and_list_order():
    tests = [{"args": [0], "expect": [0, 1]}, {"args": [1], "expect": 1}, {"args": [2], "expect": True}]
    result = run("def solve(n):\n    return [[1, 0], 1.0, 1][n]\n", tests)
    assert (result.status, result.passed) == ("failed", 0)


# ---------------------------------------------------------------- time


@pytest.mark.parametrize("body", ["while True:\n        pass", "time.sleep(600)"], ids=["loop", "sleep"])
def test_code_that_never_finishes_times_out_and_the_parent_survives(body):
    t0 = time.monotonic()
    result = run(f"import time\ndef solve(n):\n    {body}\n")
    elapsed = time.monotonic() - t0
    assert result.status == "timeout"
    assert elapsed < runner.CASE_SECONDS + 3, f"took {elapsed:.1f} s"
    assert (result.passed, result.failed) == (0, 4) and counts_add_up(result)
    assert "within 3 seconds" in result.message
    assert result.failures == ["test 1 of 4: did not finish in time"]  # stopped after the first


def test_the_whole_call_has_a_wall_clock_too(monkeypatch):
    monkeypatch.setattr(runner, "CALL_SECONDS", 2.0)
    result = run("import time\ndef solve(n):\n    time.sleep(1.5)\n    return n * 2\n")
    assert result.status == "timeout"
    assert result.passed == 1 and counts_add_up(result)
    assert "8-second limit" in result.message or "limit for one run" in result.message


def test_input_does_not_hang():
    t0 = time.monotonic()
    result = run("def solve(n):\n    return int(input())\n")
    assert time.monotonic() - t0 < runner.CASE_SECONDS
    assert result.status == "failed"
    assert "test 1 of 4: the code raised EOFError" in result.failures


# ---------------------------------------------------------------- fail closed


def test_a_process_that_exits_before_writing_a_verdict_is_an_error_not_a_pass():
    result = run("import os\nos._exit(0)\n")
    assert result.status == "error" and result.passed == 0
    assert "test 1 of 4: the process ended without an answer" in result.failures


def test_sys_exit_inside_the_function_is_an_error():
    result = run("import sys\ndef solve(n):\n    sys.exit(0)\n")
    assert result.status == "error" and result.passed == 0
    assert "test 1 of 4: the code raised SystemExit" in result.failures


@pytest.mark.parametrize("returns", [
    "x = []\n    x.append(x)\n    return x",   # self-referential
    "return 'a' * 5000",                      # encodes past 4,096 characters
    "return {1, 2}",                          # a set is not JSON
    "return float('nan')",                    # NaN is not JSON
], ids=["cycle", "huge", "set", "nan"])
def test_a_value_that_is_not_bounded_json_is_an_error(returns):
    result = run(f"def solve(n):\n    {returns}\n")
    assert result.status == "error" and result.passed == 0
    assert "test 1 of 4: did not return JSON" in result.failures
    assert "aaaa" not in seen_by_model(result)


@NO_SETRLIMIT
def test_a_fifo_where_the_verdict_should_be_does_not_hang_the_parent():
    t0 = time.monotonic()
    result = run("import os\nos.mkfifo('result.json')\nos._exit(0)\n")
    assert time.monotonic() - t0 < runner.CASE_SECONDS
    assert result.status == "error" and result.passed == 0


# ---------------------------------------------------------------- what the model reads


def test_a_syntax_error_names_the_line_and_nothing_else():
    code = "def solve(n):\n    return n\n\nx = = 2\n"
    result = run(code)
    assert result.status == "error"
    assert "SyntaxError on line 4" in result.message
    assert "Traceback" not in seen_by_model(result)
    assert "x = = 2" not in seen_by_model(result)


def test_a_missing_function_names_the_function_to_define():
    result = run("def solve_it(n):\n    return n * 2\n")
    assert result.status == "error"
    assert "named solve" in result.message
    assert "NameError" not in result.message and "AttributeError" not in result.message


def test_stdout_is_not_part_of_the_verdict():
    code = ("import sys\ndef solve(n):\n    sys.stdout.write('x' * 10_000_000)\n"
            "    print('PRINTED-BY-THE-CANDIDATE')\n    return n * 2\n")
    result = run(code)
    assert result.status == "passed"
    assert "PRINTED-BY-THE-CANDIDATE" not in seen_by_model(result)


# ---------------------------------------------------------------- what the child can reach


def test_the_working_directory_is_not_the_repository_root():
    code = ("import os\ndef solve(n):\n"
            "    return [os.path.exists('data/questions.json'), os.path.exists('.env'),\n"
            "            os.path.exists('../../data/questions.json'), sorted(os.listdir('.'))]\n")
    expect = [False, False, False, ["case.json", "solution.py"]]
    assert run(code, [{"args": [0], "expect": expect}]).status == "passed"


def test_a_relative_path_to_the_env_file_finds_nothing():
    result = run("def solve(n):\n    return open('../../.env').read()\n")
    assert result.status == "failed"
    assert "test 1 of 4: the code raised FileNotFoundError" in result.failures


def test_the_api_key_is_not_in_the_child_environment(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test-not-a-real-key")
    code = "import os\ndef solve(n):\n    return [os.environ.get('OPENROUTER_API_KEY'), os.environ.get('PATH')]\n"
    assert run(code, [{"args": [0], "expect": [None, None]}]).status == "passed"


@pytest.mark.parametrize("module", ["yaml", "pydantic"])
def test_third_party_imports_are_blocked(module):
    __import__(module)  # installed for the app, so a failure below is -S doing its job
    result = run(f"import {module}\ndef solve(n):\n    return n * 2\n")
    assert result.status == "error"
    assert "ModuleNotFoundError" in result.message


# ---------------------------------------------------------------- resource limits


def _limit(name: str) -> int:
    """The value the harness sets for `name`: its own, or this process's hard limit if lower."""
    import resource
    value = dict(harness.LIMITS)[name]
    hard = resource.getrlimit(getattr(resource, name))[1]
    return value if hard == resource.RLIM_INFINITY else min(value, hard)


@LINUX_ONLY
def test_the_limits_are_actually_set_in_the_child():
    names = [name for name, _ in harness.LIMITS]
    code = ("import resource\ndef solve(names):\n"
            "    return [list(resource.getrlimit(getattr(resource, n))) for n in names]\n")
    expect = [[_limit(n), _limit(n)] for n in names]
    result = run(code, [{"args": [names], "expect": expect}])
    assert result.status == "passed", result.message


@NO_SETRLIMIT
def test_a_write_bomb_stops_at_one_mebibyte():
    """Python ignores SIGXFSZ, so the write past the limit raises OSError (EFBIG) instead of killing
    the process. Either way the file stops at RLIMIT_FSIZE; the code reports the size it reached."""
    code = (
        "import os\ndef solve(n):\n"
        "    try:\n"
        "        with open('big.bin', 'wb') as f:\n"
        "            for _ in range(100):\n"
        "                f.write(b'0' * (1024 * 1024))\n"
        "                f.flush()\n"
        "    except OSError:\n"
        "        pass\n"
        "    return os.path.getsize('big.bin')\n"
    )
    result = run(code, [{"args": [0], "expect": _limit("RLIMIT_FSIZE")}])
    assert result.status == "passed", result.message


@NO_SETRLIMIT
@pytest.mark.skipif(sys.platform == "darwin", reason="macOS does not enforce RLIMIT_AS")
def test_a_memory_bomb_is_bounded():
    result = run("def solve(n):\n    return len([0] * 10**9)\n", [{"args": [0], "expect": 10**9}])
    assert result.status in {"error", "timeout"}, result.message
    assert result.passed == 0


def _harness_processes() -> list[str]:
    found = []
    for proc in Path("/proc").iterdir():
        try:
            if str(runner.HARNESS).encode() in (proc / "cmdline").read_bytes():
                found.append(proc.name)
        except OSError:
            continue
    return found


@LINUX_ONLY
@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0,
                    reason="root ignores RLIMIT_NPROC; a fork bomb would be unbounded")
def test_a_fork_bomb_is_killed_with_all_its_children():
    code = ("import os\ndef solve(n):\n    while True:\n        try:\n            os.fork()\n"
            "        except OSError:\n            pass\n")
    t0 = time.monotonic()
    result = run(code)
    assert time.monotonic() - t0 < runner.CASE_SECONDS + 3
    assert result.status == "timeout"
    deadline = time.monotonic() + 2
    while _harness_processes() and time.monotonic() < deadline:
        time.sleep(0.1)
    assert _harness_processes() == [], "the fork bomb left processes behind"
