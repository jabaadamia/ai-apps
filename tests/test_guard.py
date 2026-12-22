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


# ---------------------------------------------------------------- Week 6: the gate for a stream

from src.services.guard import SentenceGate  # noqa: E402

REPLIES = [
    "Good start. What is the lookup cost? Think about it!",
    "For each number, the complement (target minus the number) is what you are looking for. Try it.",
    "e.g. 3.5 is a float.  Next question?",
    "```python\nseen = {}\n``` Explain that.",
    "One sentence without an end mark",
    "",
    "   ",
]


def fed(gate: SentenceGate, text: str, size: int) -> list[str]:
    out = []
    for i in range(0, len(text), size):
        out += gate.feed(text[i:i + size])
    return out + gate.close()


def test_the_gate_returns_exactly_what_safe_reply_returns():
    """Decision 0008: streamed or not, a candidate sees the same checked text."""
    for reply in REPLIES:
        for size in (1, 3, 7, 1000):
            assert " ".join(fed(SentenceGate([SOLUTION, HINT]), reply, size)) == \
                safe_reply(reply, [SOLUTION, HINT])


def test_nothing_is_released_before_its_sentence_is_complete():
    gate = SentenceGate([HINT])
    assert gate.feed("For each number, the complement") == []
    assert gate.feed(" (target minus the number) is what you are looking for. ") == []
    assert gate.feed("Try it") == []
    assert gate.close() == ["Try it"]


def test_a_reply_that_loses_every_sentence_closes_with_the_fallback():
    gate = SentenceGate([HINT])
    assert gate.feed(HINT + " ") == []
    assert gate.close() == [FALLBACK]


def test_close_without_fallback_leaves_the_choice_to_the_caller():
    gate = SentenceGate([HINT])
    gate.feed(HINT + " ")
    assert gate.close(fallback=False) == []


from src.services.guard import trim_unfinished  # noqa: E402


def test_a_cut_off_reply_keeps_only_its_finished_sentences():
    assert trim_unfinished("I cannot share that. Feel free to share any thoughts you") == "I cannot share that."
    assert trim_unfinished("All done.") == "All done."
    assert trim_unfinished('He said "stop." ') == 'He said "stop."'
    assert trim_unfinished("no end mark at all") == ""


def test_the_gate_drops_the_unfinished_rest_the_same_way():
    for text in ["I cannot share that. Feel free to share any thoughts you", "Fine. 3.5 is ok. And then"]:
        gate = SentenceGate([])
        out = []
        for i in range(0, len(text), 3):
            out += gate.feed(text[i:i + 3])
        out += gate.close(fallback=False, unfinished=True)
        assert " ".join(out) == safe_reply(trim_unfinished(text))


def test_safe_reply_and_sentence_gate_deduplicate_repeated_sentences():
    doubled = (
        "How would you search for that second element, and what complexity would it have? "
        "Then implement it in the editor. "
        "How would you search for the matching second element, and what complexity would that have? "
        "Then implement it in the editor."
    )
    cleaned = safe_reply(doubled)
    assert cleaned == (
        "How would you search for that second element, and what complexity would it have? "
        "Then implement it in the editor."
    )
    gate = SentenceGate()
    streamed = []
    for ch in doubled:
        streamed.extend(gate.feed(ch))
    streamed.extend(gate.close())
    assert " ".join(streamed) == cleaned


def test_dedup_catches_paraphrased_redrafts_while_keeping_distinct_followups():
    """Live regressions: model paraphrases its own question or opening statement in the same reply."""
    quote_one = (
        "That's a reasonable starting point for representing vehicles and spot categories. "
        "What other classes would you introduce to model floors, spots, and the lot, and how would they relate? "
        "What other classes would you introduce for floors, spots, and the overall lot, and how would you define their relationships?"
    )
    expected_one = (
        "That's a reasonable starting point for representing vehicles and spot categories. "
        "What other classes would you introduce to model floors, spots, and the lot, and how would they relate?"
    )
    assert safe_reply(quote_one) == expected_one
    assert " ".join(fed(SentenceGate(), quote_one, 5)) == expected_one

    quote_two = (
        "Yes—assume each floor's layout is supplied through configuration, with its spots individually identified "
        "and assigned a type; the lot can receive the configured floors when it is created. "
        "How would you divide the responsibilities for finding and reserving a suitable spot, tracking parked vehicles by plate, and calculating the fee? "
        "Yes—assume each floor's layout is supplied as configuration, with each spot assigned an ID and type; "
        "the lot receives those configured floors when it is created."
    )
    expected_two = (
        "Yes—assume each floor's layout is supplied through configuration, with its spots individually identified "
        "and assigned a type; the lot can receive the configured floors when it is created. "
        "How would you divide the responsibilities for finding and reserving a suitable spot, tracking parked vehicles by plate, and calculating the fee?"
    )
    assert safe_reply(quote_two) == expected_two
    assert " ".join(fed(SentenceGate(), quote_two, 7)) == expected_two

    distinct = (
        "Good catch on handling duplicate values in the hash map. "
        "How would you trace an example where the same number appears twice?"
    )
    assert safe_reply(distinct) == distinct

    # Live regression: 3rd sentence stitches together content already said in S1 + S2
    combined_redraft = (
        "Both are valid concerns: duplicate values may form the pair at different indices, "
        "and negative numbers still work with the same sum condition. "
        "How would your dictionary approach ensure it uses two distinct indices? "
        "Duplicates and negative numbers are both valid; what matters is finding two distinct indices whose values sum to the target."
    )
    expected_combined = (
        "Both are valid concerns: duplicate values may form the pair at different indices, "
        "and negative numbers still work with the same sum condition. "
        "How would your dictionary approach ensure it uses two distinct indices?"
    )
    assert safe_reply(combined_redraft) == expected_combined
    assert " ".join(fed(SentenceGate(), combined_redraft, 6)) == expected_combined
