"""The child side of run_tests: one process, one test case, one verdict file.

Run by src/runner.py as
    python -I -S -B <this file> case.json result.json
with the working directory set to a fresh temporary directory, an empty environment, and every
standard stream on /dev/null. It is not imported by the app, and it imports nothing from the repo:
-I means neither the current directory nor this file's directory is on sys.path, so a planted
json.py next to solution.py cannot shadow the standard library, and -S means site-packages (and
every dependency the app ships with) is not importable either.

case.json holds {"entry": "two_sum", "args": [...]} and never the expected value. The parent keeps
that and compares. The verdict file holds exactly one of:
    {"returned": <value>}                         the function returned plain JSON data
    {"raised": "ValueError"}                      the class name only: never a message or a traceback
    {"not_json": true}                            the value is not JSON, or encodes to > 4,096 chars
    {"missing": "two_sum"}                        solution.py does not define the entry function
    {"import_error": "SyntaxError", "line": 4}    solution.py did not import; a line number only
Nothing is printed. A process that ends without writing a verdict is an error to the parent, never
a pass.
"""
import importlib.util
import json
import os
import sys

MIB = 1024 * 1024
MAX_RETURN_CHARS = 4096

# (name, value). Hard limit equal to the soft one, so the candidate cannot raise it back.
LIMITS = (
    ("RLIMIT_CPU", 4),            # seconds of CPU: a loop that outlives a slow parent
    ("RLIMIT_AS", 512 * MIB),     # address space: [0] * 10**9
    ("RLIMIT_FSIZE", 1 * MIB),    # largest file it may write: a write loop filling the disk
    ("RLIMIT_NOFILE", 64),        # open descriptors: an fd bomb
    ("RLIMIT_NPROC", 32),         # processes for this uid: fork bombs. Best effort on macOS
)


def set_limits():
    """Lower every limit we can. One that cannot be set is skipped: the parent's wall clock is the
    backstop, and a CI box that already starts lower must not fail the call."""
    try:
        import resource
    except ImportError:  # Windows has no setrlimit
        return
    for name, value in LIMITS:
        which = getattr(resource, name, None)
        if which is None:
            continue
        try:
            _, hard = resource.getrlimit(which)
            if hard != resource.RLIM_INFINITY:
                value = min(value, hard)
            resource.setrlimit(which, (value, value))
        except (ValueError, OSError):
            pass


def write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def verdict(case):
    """Import solution.py, call the entry once, and describe what happened as a JSON string."""
    try:
        spec = importlib.util.spec_from_file_location(
            "solution", os.path.join(os.getcwd(), "solution.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    except SyntaxError as exc:  # also IndentationError, TabError
        line = exc.lineno if isinstance(exc.lineno, int) else None
        return json.dumps({"import_error": type(exc).__name__, "line": line})
    except BaseException as exc:  # SystemExit and KeyboardInterrupt are not Exception
        return json.dumps({"import_error": type(exc).__name__})

    entry = case["entry"]
    function = getattr(module, entry, None)
    if not callable(function):
        return json.dumps({"missing": entry})

    try:
        value = function(*case["args"])
    except BaseException as exc:
        return json.dumps({"raised": type(exc).__name__})

    try:
        encoded = json.dumps(value, allow_nan=False)
    except (TypeError, ValueError, RecursionError):  # a set, an object, NaN, a cycle, too deep
        return json.dumps({"not_json": True})
    if len(encoded) > MAX_RETURN_CHARS:
        return json.dumps({"not_json": True})
    return '{"returned": ' + encoded + "}"


def main():
    case_path, result_path = sys.argv[1], sys.argv[2]
    with open(case_path, encoding="utf-8") as f:
        case = json.load(f)
    set_limits()
    write(result_path, verdict(case))


if __name__ == "__main__":
    try:
        main()
    finally:
        # Flush any candidate print() output (captured only by run_example; DEVNULL on hidden tests)
        # before os._exit(0), which otherwise bypasses Python's stdio buffers.
        try:
            sys.stdout.flush()
        except Exception:
            pass
        os._exit(0)
