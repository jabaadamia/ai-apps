"""Durable telemetry dispatcher: JSONL + optional stdout + fail-open DB sink."""
import json

from src import telemetry


def test_emit_writes_jsonl_and_mirrors_to_stdout_when_enabled(tmp_path, monkeypatch, capsys):
    path = tmp_path / "logs" / "usage.jsonl"
    monkeypatch.setenv("MOCKMATE_LOG_STDOUT", "true")
    telemetry.emit("usage", {"model": "gpt-6-luna", "tokens_in": 10}, path)

    disk_line = json.loads(path.read_text(encoding="utf-8").strip())
    stdout_line = json.loads(capsys.readouterr().out.strip())
    assert disk_line == {"model": "gpt-6-luna", "tokens_in": 10}
    assert stdout_line == {"stream": "usage", "model": "gpt-6-luna", "tokens_in": 10}


def test_emit_calls_db_sink_and_logs_error_type_when_sink_fails(tmp_path, capsys):
    path = tmp_path / "logs" / "tool.jsonl"
    seen = []

    def ok_sink(stream, line):
        seen.append((stream, line))

    telemetry.set_db_sink(ok_sink)
    try:
        telemetry.emit("tool", {"tool": "get_policy", "ok": True}, path)
        assert seen == [("tool", {"tool": "get_policy", "ok": True})]
    finally:
        telemetry.set_db_sink(None)

    def broken_sink(stream, line):
        raise ConnectionError("neon unreachable")

    telemetry.set_db_sink(broken_sink)
    try:
        telemetry.emit("tool", {"tool": "get_policy", "ok": True}, path)
    finally:
        telemetry.set_db_sink(None)

    out = json.loads(capsys.readouterr().out.strip())
    assert out["db_sink_error"] == "ConnectionError"
    assert out["stream"] == "tool"
