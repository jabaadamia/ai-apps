"""Test-wide setup: keep every log line out of the repository.

The tool tests run the real call path, and the real path appends to logs/tools.jsonl. A test
run must not change files in the working tree, so both log paths point at a throwaway
directory for the whole session. A test that needs to read the lines asks for a path of its
own instead (see tests/test_act.py::log_at), and that per-test patch still wins because it is
applied later.
"""
import pytest

from src import act, llm


@pytest.fixture(scope="session", autouse=True)
def logs_in_a_temp_dir(tmp_path_factory):
    logs = tmp_path_factory.mktemp("logs")
    patch = pytest.MonkeyPatch()
    patch.setattr(act, "TOOL_LOG", logs / "tools.jsonl")
    patch.setattr(llm, "USAGE_LOG", logs / "usage.jsonl")
    yield logs
    patch.undo()
