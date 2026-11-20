"""The question bank: the data the hints and the questions come from, checked for leaks.

Hints are served verbatim to candidates, so a hint that is the solution is a data bug, not a
model bug. tests/test_turns.py covers the ladder mechanics; this file covers the content.
"""
import json

import pytest

from src.ingest.bank import load_bank
from src.services.guard import shingles


def test_every_question_has_a_usable_hint_ladder():
    for question in load_bank():
        hints = question["hints"]
        assert isinstance(hints, list) and hints, question["id"]
        for hint in hints:
            assert isinstance(hint, str) and hint.strip(), question["id"]


def test_no_hint_repeats_the_reference_solution():
    """A hint may point at the idea; it may not be a line of the answer."""
    for question in load_bank():
        solution = shingles(question["reference_solution"])
        for hint in question["hints"]:
            overlap = shingles(hint) & solution
            assert not overlap, f"{question['id']} hint repeats the solution: {sorted(overlap)}"


def test_a_bank_without_hints_is_refused(tmp_path):
    bank = [{
        "id": "empty-hints",
        "kind": "oop-design",
        "title": "t",
        "difficulty": "easy",
        "statement": "s",
        "hints": [],
        "requirements": ["r"],
    }]
    path = tmp_path / "questions.json"
    path.write_text(json.dumps(bank), encoding="utf-8")
    with pytest.raises(ValueError, match="hints"):
        load_bank(str(path))
