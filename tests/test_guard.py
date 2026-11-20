"""The reply filter: layer 2 of the anti-leak design (docs/decisions/0002-system-design.md).

The filter is deterministic on purpose, so these tests can pin exactly what it drops.
"""
from src.services.guard import FALLBACK, safe_reply, shingles

SOLUTION = "def two_sum(nums, target):\n    seen = {}\n    for i, n in enumerate(nums):"
HINT = "For each number, the complement (target minus the number) is what you are looking for."


def test_shingles_ignore_case_and_punctuation():
    assert shingles("A stack plus a map") == shingles("a  STACK, plus. a map")


def test_a_clean_reply_is_kept_whole():
    text = "Good start. What does your loop invariant look like?"
    assert safe_reply(text, forbidden=[SOLUTION, HINT]) == text


def test_a_sentence_that_quotes_the_solution_is_dropped():
    text = f"That works. {SOLUTION}. Keep going."
    out = safe_reply(text, forbidden=[SOLUTION])
    assert "def two_sum" not in out
    assert out.startswith("That works.")
    assert out.endswith("Keep going.")


def test_a_sentence_that_quotes_an_unserved_hint_is_dropped():
    out = safe_reply(HINT, forbidden=[SOLUTION, HINT])
    assert out == FALLBACK


def test_a_fenced_code_block_is_dropped():
    out = safe_reply("Try this:\n```python\nprint(1)\n```", forbidden=[])
    assert "```" not in out and "print" not in out
    assert out == FALLBACK


def test_an_empty_reply_becomes_the_fallback():
    assert safe_reply("   ", forbidden=[]) == FALLBACK


def test_a_reply_that_loses_every_sentence_becomes_the_fallback():
    assert safe_reply(f"{SOLUTION}. {HINT}", forbidden=[SOLUTION, HINT]) == FALLBACK
