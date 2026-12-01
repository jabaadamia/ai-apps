"""Durable telemetry dispatcher for usage, tool, and grounded-help log lines.

Every log line stays strictly non-PII (no prompt text, no answers, no arguments, no user/session
ids, no keys). Locally and in tests, lines append to the configured JSONL path (`logs/*.jsonl`).
In containerized production (e.g. Azure Container Apps), setting `MOCKMATE_LOG_STDOUT=true`
mirrors each structured JSON line to stdout (collected by Azure Log Analytics), and registering a
database sink (Slice 8, Neon Postgres) persists every row across container scale-to-zero.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Callable

TelemetrySink = Callable[[str, dict], None]

_db_sink: TelemetrySink | None = None


def set_db_sink(sink: TelemetrySink | None) -> None:
    """Register (or clear) a durable database sink for telemetry rows."""
    global _db_sink
    _db_sink = sink


def _stdout_enabled() -> bool:
    return (os.environ.get("MOCKMATE_LOG_STDOUT") or "").strip().lower() in {"1", "true", "yes"}


def emit(stream: str, line: dict, path: Path) -> dict:
    """Write one structured telemetry line to JSONL, optional stdout, and optional DB sink.

    A database sink failure never breaks the request path: it logs the exception type to stdout
    alongside the payload so the outage is visible in Azure Log Analytics.
    """
    payload = json.dumps(line)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(payload + "\n")

    if _stdout_enabled():
        print(json.dumps({"stream": stream, **line}), file=sys.stdout, flush=True)

    if _db_sink is not None:
        try:
            _db_sink(stream, line)
        except Exception as exc:
            print(
                json.dumps({"stream": stream, "db_sink_error": type(exc).__name__, **line}),
                file=sys.stdout,
                flush=True,
            )

    return line
