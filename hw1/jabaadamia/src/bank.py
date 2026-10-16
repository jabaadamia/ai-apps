"""Fixed question bank: loads from JSON file, validates shape."""

import json
from functools import lru_cache
from pathlib import Path

REQUIRED_FIELDS = ("id", "kind", "title", "difficulty", "statement", "hints")
ALLOWED_KINDS = ("coding", "oop-design")


def default_bank_path() -> Path:
    return Path(__file__).resolve().parent / "questions.json"


@lru_cache(maxsize=1)
def load_bank(path: str | None = None) -> list[dict]:
    bank_path = Path(path) if path else default_bank_path()
    with bank_path.open(encoding="utf-8") as f:
        raw = json.load(f)
    if not isinstance(raw, list) or not raw:
        raise ValueError("question bank must be a non-empty list")
    for question in raw:
        missing = [key for key in REQUIRED_FIELDS if key not in question]
        if missing:
            raise ValueError(f"question {question.get('id', '?')!r} missing: {', '.join(missing)}")
        if question["kind"] not in ALLOWED_KINDS:
            raise ValueError(f"question {question.get('id', '?')!r} has unknown kind: {question['kind']!r}")
        if not isinstance(question["hints"], list) or not question["hints"]:
            raise ValueError(f"question {question['id']!r} needs a non-empty hints list (any length)")
        if question["kind"] == "coding" and not question.get("examples"):
            raise ValueError(f"coding question {question['id']!r} needs at least one example")
        if question["kind"] == "oop-design" and not question.get("requirements"):
            raise ValueError(f"oop-design question {question['id']!r} needs requirements")
    return raw
