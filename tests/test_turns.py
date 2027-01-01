"""The turn: the model chooses, the server enforces, and the reply is filtered.

No key and no network: every test replaces the model with a scripted stand-in through the
`get_llm` dependency, so what is under test is the policy in code, not the model's mood.
"""
import json

import pytest
from fastapi.testclient import TestClient

from src import tools
from src.api.v1.sessions import get_llm
from src.app import app
from src.ingest.bank import load_bank
from src.services.guard import FALLBACK
from src.services.interview import STOPPED_REPLY
from src.tools import tools_for

QUESTION_IDS = ["two-sum", "valid-parentheses"]


def turn(content=None, calls=None, reasoning=None):
    return {"content": content, "tool_calls": calls or [], "reasoning_details": reasoning}


def tool_call(name, arguments="{}", id="call_1"):
    return {"id": id, "name": name, "arguments": arguments}


def fake_llm(*turns):
    queue = list(turns)

    def _llm(messages, schemas):
        _llm.seen.append({"messages": [dict(m) for m in messages], "schemas": schemas})
        return queue.pop(0)

    _llm.seen = []
    return _llm


def broken_llm(exc: Exception | None = None):
    def _llm(messages, schemas):
        _llm.seen.append(messages)
        raise exc or RuntimeError("provider down")

    _llm.seen = []
    return _llm


@pytest.fixture()
def use_llm(client):
    """Point the turn endpoint at a stand-in model for the length of one test."""

    def _use(fake):
        app.dependency_overrides[get_llm] = lambda: fake
        return fake

    yield _use
    app.dependency_overrides.pop(get_llm, None)


def post(client: TestClient, session_id: str, payload: dict):
    return client.post(f"/api/v1/sessions/{session_id}/turn", json=payload)


def answer(client, session_id, text="hash map of complements", **extra):
    body = {"answer": text, **extra}
    resp = post(client, session_id, body)
    assert resp.status_code == 200, resp.text
    return resp.json()


def question(question_id: str) -> dict:
    return next(q for q in load_bank() if q["id"] == question_id)


def last_tool_payload(fake) -> dict:
    """What the model read back after its tool call, in the second round."""
    return json.loads(fake.seen[1]["messages"][-1]["content"])


# ---------------------------------------------------------------- the four moves


def test_an_answer_advances_to_the_next_question(client, use_llm, make_session):
    use_llm(fake_llm(turn(calls=[tool_call("advance_question")]), turn(content="Good. Next one.")))
    session = make_session(QUESTION_IDS)
    body = answer(client, session["session_id"])
    assert body["turn_index"] == 0
    assert body["current_index"] == 1
    assert body["status"] == "in_progress"
    assert body["step"]["type"] == "question"
    assert body["step"]["question"]["id"] == "valid-parentheses"


def test_an_approval_seeking_reply_stays_on_the_question(client, use_llm, make_session):
    use_llm(fake_llm(turn(content="Yes, a dictionary is a reasonable start. What would you store?")))
    session = make_session(QUESTION_IDS)
    body = answer(client, session["session_id"], "Should I implement this with a dict?")
    assert body["step"]["type"] == "reply"
    assert "dictionary" in body["step"]["message"]
    assert body["current_index"] == 0


def test_silence_never_advances_even_when_the_model_asks(client, use_llm, make_session):
    session = make_session(QUESTION_IDS)
    for blank in ("", "   "):
        fake = use_llm(fake_llm(turn(calls=[tool_call("advance_question")]),
                                turn(content="Take your time. What is your first step?")))
        body = answer(client, session["session_id"], blank)
        assert body["step"]["type"] == "reply"
        assert body["current_index"] == 0
        assert "has not answered" in last_tool_payload(fake)["error"]


def test_greeting_never_advances_even_when_the_model_asks(client, use_llm, make_session):
    session = make_session(QUESTION_IDS)
    for greeting in ("hello", "Hi!", "I am ready"):
        fake = use_llm(fake_llm(turn(calls=[tool_call("advance_question")]),
                                turn(content="Hi! Walk me through how you'd approach Two Sum.")))
        body = answer(client, session["session_id"], greeting)
        assert body["step"]["type"] == "reply"
        assert body["current_index"] == 0
        assert "has not answered" in last_tool_payload(fake)["error"]


def test_coding_question_with_empty_editor_cannot_advance_without_skip(client, use_llm, make_session):
    session = make_session(["two-sum", "valid-parentheses"])
    starter_comments = "def two_sum(nums, target):\n    # Write your solution here\n    pass\n"

    # Verbal approach only with comment-only editor -> refused in code
    fake = use_llm(fake_llm(
        turn(calls=[tool_call("advance_question")]),
        turn(content="Good hash map idea! Go ahead and implement two_sum in the editor."),
    ))
    body = answer(
        client,
        session["session_id"],
        "We could use a hash map to look up complements in O(1).",
        code_snapshot=starter_comments,
    )
    assert body["step"]["type"] == "reply"
    assert body["current_index"] == 0
    assert "not written any code" in last_tool_payload(fake)["error"]

    # Once real code is written in the editor, advance_question succeeds
    use_llm(fake_llm(turn(calls=[tool_call("advance_question")]), turn(content="Great, next question.")))
    body2 = answer(
        client,
        session["session_id"],
        "Here is my implementation.",
        code_snapshot="def two_sum(nums, target):\n    seen = {}\n    for i, n in enumerate(nums):\n        if target - n in seen:\n            return [seen[target - n], i]\n        seen[n] = i\n",
    )
    assert body2["step"]["type"] == "question"
    assert body2["current_index"] == 1


def test_turn_prompt_includes_prior_interviewer_reply_so_followups_keep_context(
    client, use_llm, make_session
):
    session = make_session(["two-sum", "valid-parentheses"])
    use_llm(fake_llm(turn(content="All 6 tests pass. Would you like to move on to the next question?")))
    answer(
        client,
        session["session_id"],
        "Complexity is O(n) time and space.",
        code_snapshot="def two_sum(nums, target):\n    return [0, 1]\n",
    )

    fake2 = use_llm(fake_llm(turn(calls=[tool_call("advance_question")]), turn(content="Moving on.")))
    body = answer(
        client,
        session["session_id"],
        "yes",
        code_snapshot="def two_sum(nums, target):\n    return [0, 1]\n",
    )
    assert body["step"]["type"] == "question"
    assert body["current_index"] == 1
    user_prompt = fake2.seen[0]["messages"][-1]["content"]
    assert "Would you like to move on to the next question?" in user_prompt


def test_the_last_answer_completes_the_session(client, use_llm, make_session):
    use_llm(fake_llm(turn(calls=[tool_call("advance_question")]), turn(content="Thanks.")))
    session = make_session(["two-sum"])
    body = answer(client, session["session_id"])
    assert body["step"]["type"] == "complete"
    assert body["current_index"] == 1
    assert body["status"] == "in_progress"


def test_a_turn_after_completion_is_complete_without_a_model_call(client, use_llm, make_session):
    use_llm(fake_llm(turn(calls=[tool_call("advance_question")]), turn(content="Thanks.")))
    session = make_session(["two-sum"])
    answer(client, session["session_id"])
    late = use_llm(fake_llm(turn(content="should not be called")))
    body = answer(client, session["session_id"])
    assert late.seen == []
    assert body["step"]["type"] == "complete"
    assert body["turn_index"] == 1


def test_a_silent_model_gets_one_nudge_then_a_safe_reply(client, use_llm, make_session):
    fake = use_llm(fake_llm(turn(content="  "), turn(content="")))
    session = make_session(["two-sum"])
    body = answer(client, session["session_id"])
    assert body["step"]["type"] == "reply"
    assert body["step"]["message"] == STOPPED_REPLY
    assert body["current_index"] == 0
    assert len(fake.seen) == 2


# ---------------------------------------------------------------- the hint ladder


def test_hint_is_refused_when_candidate_did_not_ask_for_one(client, use_llm, make_session):
    session = make_session(["two-sum"])
    fake = use_llm(fake_llm(
        turn(calls=[tool_call("give_hint")]),
        turn(content="That brute-force approach is O(n^2). Can we improve the lookup time?"),
    ))
    body = answer(client, session["session_id"], "One approach is to check every pair of elements.")
    assert body["step"]["type"] == "reply"
    assert "O(n^2)" in body["step"]["message"]
    assert "did not ask for a hint" in last_tool_payload(fake)["error"]


def test_the_ladder_is_served_in_order_from_the_bank(client, use_llm, make_session):
    ladder = question("two-sum")["hints"]
    session = make_session(["two-sum"])
    served = []
    for _ in ladder:
        fake = use_llm(fake_llm(turn(calls=[tool_call("give_hint")]),
                                turn(content="Here is a hint you should not see.")))
        body = answer(client, session["session_id"], "I'm stuck")
        assert body["step"]["type"] == "hint"
        assert body["step"]["message"] is None
        assert body["current_index"] == 0
        served.append(body["step"]["hint"])
        payload = last_tool_payload(fake)
        assert payload["result"]["hint"] == body["step"]["hint"]
    assert served == ladder
    assert len(set(served)) == len(served)


def test_an_exhausted_ladder_is_refused_and_the_model_replies(client, use_llm, make_session):
    ladder = question("two-sum")["hints"]
    session = make_session(["two-sum"])
    for _ in ladder:
        use_llm(fake_llm(turn(calls=[tool_call("give_hint")]), turn(content="Hint.")))
        answer(client, session["session_id"], "I'm stuck")
    fake = use_llm(fake_llm(turn(calls=[tool_call("give_hint")]),
                            turn(content="What have you tried so far?")))
    body = answer(client, session["session_id"], "I'm still stuck")
    assert body["step"]["type"] == "reply"
    assert "What have you tried" in body["step"]["message"]
    assert "no hints are left" in last_tool_payload(fake)["error"]
    assert body["current_index"] == 0


def test_one_step_per_turn(client, use_llm, make_session):
    fake = use_llm(fake_llm(turn(calls=[tool_call("give_hint", id="call_1"),
                                        tool_call("advance_question", id="call_2")]),
                            turn(content="Here is the hint.")))
    session = make_session(QUESTION_IDS)
    body = answer(client, session["session_id"], "I'm stuck")
    assert body["step"]["type"] == "hint"
    assert body["current_index"] == 0
    assert "one step per turn" in fake.seen[1]["messages"][-1]["content"]


# ---------------------------------------------------------------- what the model sees


def test_the_turn_offers_the_read_tools_and_the_two_session_tools(client, use_llm, make_session):
    fake = use_llm(fake_llm(turn(content="Let's begin.")))
    session = make_session(QUESTION_IDS)
    answer(client, session["session_id"])
    offered = {schema["function"]["name"] for schema in fake.seen[0]["schemas"]}
    assert offered == set(tools_for(None)) | {"give_hint", "advance_question"}
    assert {"get_policy", "give_hint", "advance_question"} <= offered


def test_the_prompt_carries_the_question_never_a_hint_or_the_solution(client, use_llm, make_session):
    fake = use_llm(fake_llm(turn(content="Let's begin.")))
    session = make_session(["two-sum"])
    answer(client, session["session_id"], "I would scan once.", code_snapshot="def two_sum(): pass")
    brief = fake.seen[0]["messages"][1]["content"]
    two_sum = question("two-sum")
    assert two_sum["statement"] in brief
    assert "def two_sum(): pass" in brief
    for hint in two_sum["hints"]:
        assert hint not in brief
    assert two_sum["reference_solution"] not in brief


def test_brief_labels_starter_only_coding_and_oop_workspaces_distinctly(client, use_llm, make_session):
    fake = use_llm(fake_llm(turn(content="Walk me through your idea.")))
    coding_sess = make_session(["two-sum"])
    starter = "def two_sum(nums, target):\n    # Write your solution here\n    pass\n"
    answer(client, coding_sess["session_id"], "Thinking about sorting vs a hash map.", code_snapshot=starter)
    coding_brief = fake.seen[0]["messages"][1]["content"]
    assert "Question 1 of 1 (FINAL question" in coding_brief
    assert "starter template only" in coding_brief
    assert "call run_tests now" not in coding_brief

    fake_coded = use_llm(fake_llm(turn(content="Let me run the hidden tests.")))
    code_v1 = "def two_sum(nums, target):\n    return [0, 1]\n"
    answer(client, coding_sess["session_id"], "Done coding.", code_snapshot=code_v1)
    coded_brief = fake_coded.seen[0]["messages"][1]["content"]
    assert "NEW or UPDATED code — call run_tests now" in coded_brief

    fake_same = use_llm(fake_llm(turn(content="Got it, O(n) time and space.")))
    answer(client, coding_sess["session_id"], "Time and space are both O(n).", code_snapshot=code_v1)
    same_brief = fake_same.seen[0]["messages"][1]["content"]
    assert "unchanged from the previous turn" in same_brief

    fake_oop = use_llm(fake_llm(turn(content="How would spots be allocated?")))
    oop_sess = make_session(["parking-lot"])
    oop_snap = "## Code (Java)\npublic class ParkingLot {}\n\n## Design Notes\nPer-floor locks"
    answer(client, oop_sess["session_id"], "Here is my initial class layout.", code_snapshot=oop_snap)
    oop_brief = fake_oop.seen[0]["messages"][1]["content"]
    assert "OOP design workspace" in oop_brief
    assert "never call run_tests" in oop_brief
    assert "public class ParkingLot {}" in oop_brief


def test_brief_treats_incomplete_wip_drafts_as_discussion_not_runnable(client, use_llm, make_session):
    coding_sess = make_session(["two-sum"])

    for wip in (
        "def two_sum(nums, target):\n    d ",
        "def two_sum(nums, target):\n    d = {}\n",
        "def two_sum(nums, target):\n    d = ",
    ):
        fake = use_llm(fake_llm(turn(content="Sounds good — go ahead and finish coding it.")))
        answer(
            client,
            coding_sess["session_id"],
            "I am going to use a dictionary mapping value to index.",
            code_snapshot=wip,
        )
        brief = fake.seen[0]["messages"][1]["content"]
        assert "partial/work-in-progress draft" in brief
        assert "do NOT call run_tests" in brief
        assert "call run_tests now" not in brief

    # Multi-line attempt with a syntax typo IS treated as runnable so run_tests reports the syntax error
    broken_full = (
        "def two_sum(nums, target):\n"
        "    d = {}\n"
        "    for i, n in enumerate(nums)\n"
        "        return [0, 1]\n"
    )
    fake_typo = use_llm(fake_llm(turn(content="There's a syntax error on the for-loop line.")))
    answer(client, coding_sess["session_id"], "I finished implementing it.", code_snapshot=broken_full)
    typo_brief = fake_typo.seen[0]["messages"][1]["content"]
    assert "NEW or UPDATED code — call run_tests now" in typo_brief


def test_oop_verbal_confirmation_yes_can_advance_after_prior_substantive_turn(client, use_llm, make_session):
    oop_sess = make_session(["parking-lot"])
    # Turn 0: bare "yes" with no prior discussion is still blocked
    fake0 = use_llm(fake_llm(
        turn(calls=[tool_call("advance_question")]),
        turn(content="Walk me through your core classes first."),
    ))
    b0 = answer(client, oop_sess["session_id"], "yes")
    assert b0["step"]["type"] == "reply"
    assert "has not answered" in last_tool_payload(fake0)["error"]

    # Turn 1: substantive verbal OOP answer (no editor snapshot)
    use_llm(fake_llm(turn(content="Nice breakdown. Ready to wrap up and view your report?")))
    answer(client, oop_sess["session_id"], "I'd model ParkingLot, Floor, Spot, Vehicle, and PricingStrategy.")

    # Turn 2: candidate confirms "yes" verbally with empty editor -> advance succeeds
    use_llm(fake_llm(turn(calls=[tool_call("advance_question")]), turn(content="Wrapping up.")))
    b2 = answer(client, oop_sess["session_id"], "yes")
    assert b2["step"]["type"] == "complete"
    assert b2["current_index"] == 1


def test_advance_question_is_refused_right_after_technical_followup_until_candidate_confirms(
    client, use_llm, make_session
):
    sess = make_session(["two-sum"])
    code = "def two_sum(nums, target):\n    return [0, 1]\n"

    # Turn 0: interviewer asks complexity
    use_llm(fake_llm(turn(content="All 6 hidden tests passed. What are the time and space complexities?")))
    answer(client, sess["session_id"], "I finished implementing it.", code_snapshot=code)

    # Turn 1: candidate answers complexity; model prematurely calls advance_question -> server refuses
    fake_premature = use_llm(fake_llm(
        turn(calls=[tool_call("advance_question")]),
        turn(content="That O(n) analysis is accurate. Ready to wrap up and view your report?"),
    ))
    b1 = answer(client, sess["session_id"], "Both time and space are O(n).", code_snapshot=code)
    assert b1["step"]["type"] == "reply"
    assert b1["current_index"] == 0
    assert "has not confirmed moving on or wrapping up" in last_tool_payload(fake_premature)["error"]

    # Turn 2: candidate confirms after wrap-up prompt -> advance succeeds
    use_llm(fake_llm(turn(calls=[tool_call("advance_question")]), turn(content="Great, wrapping up.")))
    b2 = answer(client, sess["session_id"], "Yes, let's wrap up.", code_snapshot=code)
    assert b2["step"]["type"] == "complete"
    assert b2["current_index"] == 1


def test_a_grounded_help_turn_reads_the_policy_document(client, use_llm, make_session):
    fake = use_llm(fake_llm(turn(calls=[tool_call("get_policy", '{"topic": "rubric"}')]),
                            turn(content="Scoring covers correctness and communication; see "
                                         "data/corpus/rubric/rubric.md.")))
    session = make_session(QUESTION_IDS)
    body = answer(client, session["session_id"], "How is my answer scored?")
    assert body["step"]["type"] == "reply"
    assert "data/corpus/rubric/rubric.md" in body["step"]["message"]
    payload = last_tool_payload(fake)
    assert payload["result"]["source"] == "data/corpus/rubric/rubric.md"


# ---------------------------------------------------------------- the reply filter


def test_a_reply_that_quotes_the_solution_is_replaced(client, use_llm, make_session):
    solution = question("two-sum")["reference_solution"]
    use_llm(fake_llm(turn(content=solution)))
    session = make_session(["two-sum"])
    body = answer(client, session["session_id"])
    assert body["step"]["type"] == "reply"
    assert body["step"]["message"] == FALLBACK
    assert "def two_sum" not in body["step"]["message"]


def test_a_reply_that_quotes_an_unserved_hint_is_replaced(client, use_llm, make_session):
    hint = question("two-sum")["hints"][0]
    use_llm(fake_llm(turn(content=hint)))
    session = make_session(["two-sum"])
    body = answer(client, session["session_id"])
    assert body["step"]["message"] == FALLBACK


def test_a_served_hint_may_be_repeated_back(client, use_llm, make_session):
    hint = question("two-sum")["hints"][0]
    session = make_session(["two-sum"])
    use_llm(fake_llm(turn(calls=[tool_call("give_hint")]), turn(content="Here it is.")))
    answer(client, session["session_id"], "I'm stuck")
    use_llm(fake_llm(turn(content=f"You already have it: {hint}")))
    body = answer(client, session["session_id"], "What was the hint again?")
    assert body["step"]["type"] == "reply"
    assert hint in body["step"]["message"]


# ---------------------------------------------------------------- failures and shape


def test_unknown_session_is_404_shape(client, use_llm):
    use_llm(fake_llm(turn(content="unused")))
    resp = post(client, "deadbeef", {"answer": "x"})
    assert resp.status_code == 404
    body = resp.json()
    assert body["error"]
    assert body["field"] == "session_id"


def test_wrong_type_is_422_shape(client, use_llm, make_session):
    use_llm(fake_llm(turn(content="unused")))
    session = make_session(["two-sum"])
    resp = post(client, session["session_id"], {"answer": 42})
    assert resp.status_code == 422
    body = resp.json()
    assert body["error"]
    assert "field" in body


def test_an_answer_over_the_cap_is_422_shape(client, use_llm, make_session):
    use_llm(fake_llm(turn(content="unused")))
    session = make_session(["two-sum"])
    resp = post(client, session["session_id"], {"answer": "x" * 9000})
    assert resp.status_code == 422
    assert resp.json()["field"] == "answer"


def test_a_model_outage_is_503_and_the_turn_is_not_recorded(client, use_llm, make_session):
    use_llm(broken_llm())
    session = make_session(["two-sum"])
    resp = post(client, session["session_id"], {"answer": "hash map"})
    assert resp.status_code == 503
    body = resp.json()
    assert body["error"] and body["field"] == "model"

    use_llm(fake_llm(turn(content="Let's continue.")))
    retried = answer(client, session["session_id"])
    assert retried["turn_index"] == 0
    assert retried["current_index"] == 0


# ---------------------------------------------------------------- the two doors


def test_session_tools_are_not_exposed_to_other_doors():
    """They need a live session, so they are built per turn and never registered for MCP."""
    assert not {"give_hint", "advance_question"} & set(tools.TOOLS)
