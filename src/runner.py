"""The parent side of run_tests: run hidden tests against candidate code in child processes.

This is process isolation, not a container and not a security boundary. It protects the host from
accidents and from unbounded work; it does not stop a determined program from reading files it can
reach. See docs/decisions/0006-code-execution-in-a-subprocess.md.

Per call: one temporary directory, holding only solution.py and the current case. Per test case:
one fresh `python -I -S -B src/harness.py` process, with an empty environment, no standard
streams, its own session (process group), a 3-second wall clock and the rlimits the harness sets.
A sys.exit, a segfault or a mutated global costs one case, not the run.

The expected value never enters the child. The parent holds it and compares, so the worst a hostile
solution can do is return the right answer, which is the definition of passing. Comparison is
json.dumps(..., sort_keys=True) on both sides: strict about true vs 1 and 1 vs 1.0, order-insensitive
inside objects, order-sensitive inside lists ([0, 1] and [1, 0] are different answers; the published
examples show the expected order).

Fail closed: a missing, unreadable, oversized or malformed verdict is an error, never a pass.
Nothing here reads the network, the model, or any file outside the temporary directory.
"""
from __future__ import annotations

import json
import os
import re
import signal
import stat
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from src.schemas.run import ExampleRunOut, RunOut

HARNESS = Path(__file__).resolve().with_name("harness.py")
CASE_SECONDS = 3.0        # wall clock per test case
CALL_SECONDS = 8.0        # wall clock for the whole call, all cases together
MAX_VERDICT_BYTES = 8192  # the harness caps a returned value at 4,096 characters
MAX_STDOUT_CHARS = 2000   # cap captured print() output on public example runs
MAX_REASONS = 3
WINDOWS = sys.platform == "win32"

# Raised from the function, these mean the code stopped the interpreter or ran out of memory, not
# that it answered wrongly: the case could not be judged.
FATAL = frozenset({"SystemExit", "KeyboardInterrupt", "GeneratorExit", "MemoryError"})
# An exception class name the candidate may have chosen. Only a plain identifier reaches the model.
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}")


@dataclass(frozen=True)
class Outcome:
    """What happened to one case. `kind` is one of the keys of REASONS, plus "pass" and "skipped"."""

    kind: str
    name: str = ""          # an exception class name, for "raised", "fatal" and "import"
    line: int | None = None  # a SyntaxError's line number, for "import"


REASONS = {
    "wrong": "wrong answer",
    "raised": "the code raised {name}",
    "fatal": "the code raised {name}",
    "not_json": "did not return JSON",
    "no_verdict": "the process ended without an answer",
    "timeout": "did not finish in time",
}


def run(question_id: str, entry: str, tests: list[dict], code: str) -> RunOut:
    """Run every hidden test for one question and summarise. The caller has already looked the
    question up; `tests` is [{"args": [...], "expect": ...}, ...]."""
    outcomes: list[Outcome] = []
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="mockmate-run-", ignore_cleanup_errors=True) as tmp:
        work = Path(tmp)
        for test in tests:
            left = CALL_SECONDS - (time.monotonic() - started)
            if left <= 0:
                outcomes.append(Outcome("timeout"))
                break
            outcome = _one_case(work, code, entry, test, min(CASE_SECONDS, left))
            outcomes.append(outcome)
            if outcome.kind in {"timeout", "import", "missing"}:
                break  # the next case would end the same way; do not spend more time on it
        call_expired = time.monotonic() - started >= CALL_SECONDS
    outcomes += [Outcome("skipped")] * (len(tests) - len(outcomes))
    return summarise(question_id, entry, outcomes, call_expired=call_expired)


def run_example(
    question_id: str,
    entry: str,
    example_test: dict,
    code: str,
    *,
    input_preview: str = "",
) -> ExampleRunOut:
    """Run candidate code against ONLY the public example case, capturing capped stdout and return value.

    Hidden tests (`run()`) still send stdout to DEVNULL and never return data.
    """
    expected_str = json.dumps(example_test["expect"], sort_keys=True)
    with tempfile.TemporaryDirectory(prefix="mockmate-ex-", ignore_cleanup_errors=True) as tmp:
        work = Path(tmp)
        (work / "solution.py").write_text(code, encoding="utf-8")
        (work / "case.json").write_text(
            json.dumps({"entry": entry, "args": example_test["args"]}),
            encoding="utf-8",
        )
        result = work / "result.json"

        proc = subprocess.Popen(
            [sys.executable, "-I", "-S", "-B", str(HARNESS), "case.json", "result.json"],
            cwd=work,
            env={},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            **_new_group(),
        )
        timed_out = False
        raw_stdout = b""
        try:
            raw_stdout, _ = proc.communicate(timeout=CASE_SECONDS)
        except subprocess.TimeoutExpired:
            timed_out = True
            _kill_tree(proc)
            try:
                raw_stdout, _ = proc.communicate(timeout=0.5)
            except Exception:
                raw_stdout = b""
        else:
            _kill_tree(proc)

        stdout_text = raw_stdout.decode("utf-8", errors="replace")[:MAX_STDOUT_CHARS]
        if timed_out:
            return ExampleRunOut(
                question_id=question_id,
                status="timeout",
                passed=False,
                input_preview=input_preview,
                returned=None,
                expected=expected_str,
                stdout=stdout_text,
                message=f"Example run timed out after {int(CASE_SECONDS)} seconds.",
            )

        verdict = _read_verdict(result)

    if verdict is None:
        return ExampleRunOut(
            question_id=question_id,
            status="error",
            passed=False,
            input_preview=input_preview,
            returned=None,
            expected=expected_str,
            stdout=stdout_text,
            message="The process ended without returning an answer.",
        )
    if "import_error" in verdict:
        name = _name(verdict.get("import_error"))
        line = verdict.get("line") if isinstance(verdict.get("line"), int) else None
        where = f" on line {line}" if line else ""
        return ExampleRunOut(
            question_id=question_id,
            status="error",
            passed=False,
            input_preview=input_preview,
            returned=None,
            expected=expected_str,
            stdout=stdout_text,
            message=f"Import failed: {name}{where}.",
        )
    if "missing" in verdict:
        return ExampleRunOut(
            question_id=question_id,
            status="error",
            passed=False,
            input_preview=input_preview,
            returned=None,
            expected=expected_str,
            stdout=stdout_text,
            message=f"Function `{entry}` is not defined.",
        )
    if "raised" in verdict:
        name = _name(verdict.get("raised"))
        return ExampleRunOut(
            question_id=question_id,
            status="failed",
            passed=False,
            input_preview=input_preview,
            returned=None,
            expected=expected_str,
            stdout=stdout_text,
            message=f"Raised {name} on the example input.",
        )
    if verdict.get("not_json"):
        return ExampleRunOut(
            question_id=question_id,
            status="error",
            passed=False,
            input_preview=input_preview,
            returned=None,
            expected=expected_str,
            stdout=stdout_text,
            message="Function did not return a JSON-serializable value.",
        )
    if "returned" in verdict:
        returned_str = json.dumps(verdict["returned"], sort_keys=True)
        ok = returned_str == expected_str
        return ExampleRunOut(
            question_id=question_id,
            status="passed" if ok else "failed",
            passed=ok,
            input_preview=input_preview,
            returned=returned_str,
            expected=expected_str,
            stdout=stdout_text,
            message="Example passed." if ok else f"Expected {expected_str}, got {returned_str}.",
        )
    return ExampleRunOut(
        question_id=question_id,
        status="error",
        passed=False,
        input_preview=input_preview,
        returned=None,
        expected=expected_str,
        stdout=stdout_text,
        message="Could not judge example output.",
    )


# ---------------------------------------------------------------- one case, one process


def _one_case(work: Path, code: str, entry: str, test: dict, seconds: float) -> Outcome:
    # Rewritten every case: a previous case may have edited or replaced them, or planted a verdict.
    (work / "solution.py").write_text(code, encoding="utf-8")
    (work / "case.json").write_text(json.dumps({"entry": entry, "args": test["args"]}), encoding="utf-8")
    result = work / "result.json"
    result.unlink(missing_ok=True)

    proc = subprocess.Popen(
        [sys.executable, "-I", "-S", "-B", str(HARNESS), "case.json", "result.json"],
        cwd=work,
        env={},                       # no OPENROUTER_API_KEY, no PATH
        stdin=subprocess.DEVNULL,     # input() raises EOFError instead of hanging
        stdout=subprocess.DEVNULL,    # a print loop cannot fill a pipe or reach the model
        stderr=subprocess.DEVNULL,
        close_fds=True,
        **_new_group(),
    )
    try:
        proc.wait(timeout=seconds)
    except subprocess.TimeoutExpired:
        _kill_tree(proc)
        return Outcome("timeout")
    _kill_tree(proc)  # the child is done; collect anything it forked and left running
    return _judge(_read_verdict(result), test["expect"])


def _new_group() -> dict:
    """Start the child as the leader of its own process group, so one kill collects the tree."""
    if WINDOWS:
        return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW}
    return {"start_new_session": True}


def _kill_tree(proc: subprocess.Popen) -> None:
    """Kill the child and everything it started. proc.kill() alone kills the parent of a fork bomb
    and leaves its children running."""
    if WINDOWS:
        if proc.poll() is None:
            taskkill = Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / "System32" / "taskkill.exe"
            subprocess.run([str(taskkill), "/F", "/T", "/PID", str(proc.pid)],
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=10, check=False)
    else:
        try:
            # start_new_session made the child a session and group leader: its group id is its pid.
            pgid = os.getpgid(proc.pid) if proc.poll() is None else proc.pid
            os.killpg(pgid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass  # the group is already gone
    if proc.poll() is None:
        proc.kill()
    proc.wait()


def _read_verdict(path: Path) -> dict | None:
    """Read the child's verdict, refusing anything that is not a small regular file. The child
    could have left a FIFO, a symlink or a huge file at this path; none of them may hang or flood
    the parent."""
    flags = (os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0)
             | getattr(os, "O_NOFOLLOW", 0))
    try:
        fd = os.open(path, flags)
    except OSError:
        return None
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return None
        raw = os.read(fd, MAX_VERDICT_BYTES + 1)
    except OSError:
        return None
    finally:
        os.close(fd)
    if len(raw) > MAX_VERDICT_BYTES:
        return None
    try:
        verdict = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
    return verdict if isinstance(verdict, dict) and len(verdict) <= 2 else None


def _judge(verdict: dict | None, expected) -> Outcome:
    if verdict is None:
        return Outcome("no_verdict")
    if "returned" in verdict:
        same = json.dumps(verdict["returned"], sort_keys=True) == json.dumps(expected, sort_keys=True)
        return Outcome("pass" if same else "wrong")
    if "raised" in verdict:
        name = _name(verdict["raised"])
        return Outcome("fatal" if name in FATAL else "raised", name=name)
    if verdict.get("not_json") is True:
        return Outcome("not_json")
    if "missing" in verdict:
        return Outcome("missing")
    if "import_error" in verdict:
        line = verdict.get("line")
        line = line if isinstance(line, int) and not isinstance(line, bool) and 0 < line < 100_000 else None
        return Outcome("import", name=_name(verdict["import_error"]), line=line)
    return Outcome("no_verdict")


def _name(value) -> str:
    return value if isinstance(value, str) and NAME.fullmatch(value) else "an exception"


# ---------------------------------------------------------------- the result the model reads


def summarise(question_id: str, entry: str, outcomes: list[Outcome], call_expired: bool = False) -> RunOut:
    total = len(outcomes)
    passed = sum(o.kind == "pass" for o in outcomes)
    kinds = {o.kind for o in outcomes}
    failures = [
        f"test {n} of {total}: {REASONS[o.kind].format(name=o.name)}"
        for n, o in enumerate(outcomes, start=1)
        if o.kind in REASONS
    ][:MAX_REASONS]

    if "timeout" in kinds:
        status = "timeout"
        limit = "within the 8-second limit for one run" if call_expired else "within 3 seconds"
        message = (f"the code did not finish {limit}; ask the candidate to look for a loop that "
                   "never ends or an approach slower than the constraints allow")
    elif "import" in kinds:
        status = "error"
        problem = next(o for o in outcomes if o.kind == "import")
        message = _import_message(problem)
    elif "missing" in kinds:
        status = "error"
        message = (f"the code does not define {entry}; ask the candidate to write a function named "
                   f"{entry} and run the tests again")
    elif kinds & {"fatal", "no_verdict", "not_json"}:
        status = "error"
        if "not_json" in kinds:
            message = ("the function returned something that is not plain data (a number, string, "
                       "list, dict, boolean or None) or is too large; ask the candidate to return "
                       "the answer itself")
        else:
            message = ("the code stopped before returning an answer: it exited, crashed or hit a "
                       "resource limit; ask the candidate to return a value instead of exiting")
    elif passed < total:
        status = "failed"
        failed = total - passed
        if kinds - {"pass"} == {"wrong"}:
            how = "on wrong answers"
        elif kinds - {"pass"} == {"raised"}:
            how = "by raising an exception"
        else:
            how = "on wrong answers or exceptions"
        message = (f"{failed} of {total} hidden tests failed {how}; ask the candidate to choose an "
                   "edge case and trace their code on it by hand")
    else:
        status = "passed"
        message = (f"all {total} hidden tests passed; tell the candidate their code passed and ask "
                   "for both time and space complexity if they have not explicitly stated both yet "
                   "— otherwise ask if they are ready to move on or wrap up (matching Session progress; "
                   "do not call advance_question yet)")

    return RunOut(question_id=question_id, status=status, passed=passed, failed=total - passed,
                  total=total, failures=failures, message=message)


def _import_message(problem: Outcome) -> str:
    if problem.name in {"SyntaxError", "IndentationError", "TabError"}:
        where = f" on line {problem.line}" if problem.line else ""
        return (f"the code did not import: {problem.name}{where}; ask the candidate to fix it and "
                "run the tests again")
    if problem.name in {"ModuleNotFoundError", "ImportError"}:
        return (f"the code did not import: {problem.name}; only the Python standard library is "
                "available, so ask the candidate to solve it without third-party packages")
    return (f"the code did not import: it raised {problem.name} while loading; ask the candidate "
            "to keep top-level code to definitions")
