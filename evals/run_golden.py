"""Lab 9 golden set gate: run evals/golden.yaml against MockMate's grounded help pipeline.

Usage:
    python -m evals.run_golden              # live: MockMate help + cross-family judge
    python -m evals.run_golden --no-judge   # code checks only (no judge call)

Exit code is 0 when pass_rate >= threshold, 1 otherwise — this is the CI merge gate.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Callable

import yaml

from evals.judge import THRESHOLD, judge, judge_model_name
from src.llm import TBILISI, resolve_model
from src.services.help import answer_help

GOLDEN = Path("evals/golden.yaml")
RESULTS = Path("evals/results")


def ask(question: str) -> dict:
    """Send one question through MockMate's grounded help service (AC7)."""
    outcome = answer_help(question)
    return {
        "status": outcome.status,
        "text": outcome.answer,
        "cited": outcome.doc_ids,
        "sources": outcome.sources_text,
    }


def score(item: dict, result: dict) -> tuple[bool, list[str]]:
    """Deterministic code checks: free, instant, reproducible. Every failure reason is kept."""
    why: list[str] = []
    if result["status"] != item["expect"]:
        why.append(f"expected {item['expect']}, got {result['status']}")
    if item["expect"] == "answered":
        why += [f"did not cite {c}" for c in item.get("must_cite", []) if c not in result["cited"]]
        text = result["text"].lower()
        why += [
            f"did not mention '{m}'"
            for m in item.get("must_mention", [])
            if m.lower() not in text
        ]
        pattern = item.get("must_match")
        if pattern and not re.search(pattern, result["text"]):
            why.append(f"did not match the pattern {pattern}")
    return (not why), why


def _evaluate(
    item: dict,
    result: dict,
    judge_fn: Callable | None = judge,
) -> tuple[bool, list[str], float | None, str | None]:
    """Code checks first; invoke the judge only on passing answered items."""
    ok, why = score(item, result)
    judge_score: float | None = None
    judge_reason: str | None = None
    if ok and judge_fn and item["expect"] == "answered":
        points, reason = judge_fn(item["question"], result["sources"], result["text"])
        judge_score = round(points, 2)
        judge_reason = reason
        if points < THRESHOLD:
            ok, why = False, [f"judge {points:.2f}: {reason}"]
    return ok, why, judge_score, judge_reason


def passes(item: dict, result: dict, judge: Callable | None = judge) -> tuple[bool, list[str]]:
    """Return (passed, failure_reasons) for one golden item."""
    ok, why, _, _ = _evaluate(item, result, judge_fn=judge)
    return ok, why


def run(ask: Callable = ask, judge: Callable | None = judge, *, save: bool = True) -> dict:
    """Run all items in evals/golden.yaml, print report, optionally persist JSON results."""
    spec = yaml.safe_load(GOLDEN.read_text(encoding="utf-8"))
    rows: list[dict] = []
    for item in spec["items"]:
        result = ask(item["question"])
        ok, why, j_score, j_reason = _evaluate(item, result, judge_fn=judge)
        rows.append(
            {
                "id": item["id"],
                "type": item["type"],
                "question": item["question"],
                "status": result["status"],
                "cited": result["cited"],
                "pass": ok,
                "why": why,
                "judge_score": j_score,
                "judge_reason": j_reason,
                "answer": result["text"],
            }
        )
        print(f"{'PASS' if ok else 'FAIL'}  {item['id']:<4} {item['type']:<9}  {item['question']}")
        for w in why:
            print(f"        {w}")

    passed = sum(1 for r in rows if r["pass"])
    total = len(rows)
    pass_rate = round(passed / total, 2) if total else 0.0
    report = {
        "passed": passed,
        "total": total,
        "pass_rate": pass_rate,
        "threshold": spec["threshold"],
        "answering_model": resolve_model("model"),
        "judge_model": judge_model_name() if judge else None,
        "items": rows,
    }
    if save:
        RESULTS.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(TBILISI).strftime("%Y-%m-%d-%H%M")
        out_path = RESULTS / f"{stamp}.json"
        out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        report["results_file"] = out_path.as_posix()
    print(f"\n{passed}/{total} passed · pass rate {pass_rate:.2f} · threshold {spec['threshold']}")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run MockMate's golden set evaluation gate.")
    parser.add_argument("--no-judge", action="store_true", help="Run code checks only.")
    args = parser.parse_args()
    summary = run(judge=None if args.no_judge else judge)
    sys.exit(0 if summary["pass_rate"] >= summary["threshold"] else 1)
