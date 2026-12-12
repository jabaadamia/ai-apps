"""Keyless unit tests for AC6 (speech confidence policy) and AC8 (voice turns).

Covers all five required test cases from `docs/confidence-policy.md` §5 plus endpoint validation,
mode matching (typed -> text only, voice -> text + audio), guard-before-speech, and failure safety.
"""
from __future__ import annotations

import base64

import pytest

from src.api.v1.sessions import get_llm, get_stt_llm, get_voice_llm
from src.app import app
from src.ingest.bank import load_bank
from src.services.confidence import decide
from src.services.guard import FALLBACK

SAMPLE_AUDIO_B64 = base64.b64encode(b"RIFF\x24\x00\x00\x00WAVEfmt ").decode("ascii")


@pytest.fixture()
def use_stt(client):
    def _use(fake):
        app.dependency_overrides[get_stt_llm] = lambda: fake
        return fake

    yield _use
    app.dependency_overrides.pop(get_stt_llm, None)


@pytest.fixture()
def use_turn_llm(client):
    def _use(fake):
        app.dependency_overrides[get_llm] = lambda: fake
        return fake

    yield _use
    app.dependency_overrides.pop(get_llm, None)


@pytest.fixture()
def use_voice_llm(client):
    def _use(fake):
        app.dependency_overrides[get_voice_llm] = lambda: fake
        return fake

    yield _use
    app.dependency_overrides.pop(get_voice_llm, None)


# ---------------------------------------------------------------- AC6: docs/confidence-policy.md §5


def test_confidence_policy_five_required_cases():
    q_text = "Two Sum: return indices of two numbers in nums that add up to target using a hash map."

    # 1. Clean clip -> accepted, no flags
    d1 = decide("I will scan nums with a hash map to find target complements.", confidence=0.93, language="en", question_text=q_text)
    assert d1.route == "accepted"
    assert d1.hard_flags == []
    assert d1.soft_flags == []
    assert d1.transcript == "I will scan nums with a hash map to find target complements."
    assert d1.reason is None

    # 2. Noisy clip -> confirm, with low_confidence in soft
    d2 = decide("scan nums with a hash map", confidence=0.45, language="en", question_text=q_text)
    assert d2.route == "confirm"
    assert d2.hard_flags == []
    assert "low_confidence" in d2.soft_flags
    assert d2.transcript == "scan nums with a hash map"
    assert d2.reason and "Is that right?" in d2.reason

    # 3. Two passes disagree -> confirm with unstable
    d3 = decide(
        "scan nums with a hash map",
        confidence=0.92,
        language="en",
        second_transcript="scan numbers with a hashmap",
        question_text=q_text,
    )
    assert d3.route == "confirm"
    assert "unstable" in d3.soft_flags

    # 4. Silence / noise-only clip -> rejected, nothing scored, transcript hidden
    d4 = decide("   ", confidence=0.0, language="en", question_text=q_text)
    assert d4.route == "rejected"
    assert "missing" in d4.hard_flags
    assert d4.transcript is None

    # 5. Non-English clip -> review, never scored, transcript hidden
    d5 = decide("გამარჯობა ეს არის პასუხი", confidence=0.95, language="ka", question_text=q_text)
    assert d5.route == "review"
    assert "wrong_language" in d5.hard_flags
    assert d5.transcript is None
    assert d5.reason and "English" in d5.reason


def test_confidence_policy_too_short_and_off_topic_soft_flags():
    q_text = "Two Sum: return indices of two numbers in nums that add up to target."
    short = decide("hashmap", confidence=0.95, language="en", question_text=q_text)
    assert short.route == "confirm"
    assert "too_short" in short.soft_flags

    off = decide("the sunny weather outside feels wonderful today", confidence=0.95, language="en", question_text=q_text)
    assert off.route == "confirm"
    assert "off_topic" in off.soft_flags


# ---------------------------------------------------------------- AC6: POST /transcribe endpoint


def test_transcribe_endpoint_routes_and_never_mutates_session(client, make_session, use_stt):
    session = make_session(["two-sum"])
    sid = session["session_id"]

    # Clean clip -> accepted, turn_count stays 0
    use_stt(lambda audio_bytes, filename="answer.webm": {
        "text": "I would store seen numbers in a hash map to match target.",
        "confidence": 0.94,
        "language": "en",
        "duration_s": 4.2,
    })
    resp = client.post(
        f"/api/v1/sessions/{sid}/transcribe",
        json={"audio_b64": SAMPLE_AUDIO_B64, "filename": "answer.wav"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["route"] == "accepted"
    assert body["transcript"] == "I would store seen numbers in a hash map to match target."
    assert body["hard_flags"] == []
    assert body["soft_flags"] == []
    assert client.get(f"/api/v1/sessions/{sid}").json()["turn_count"] == 0

    # Low-confidence clip -> confirm, still never scored or recorded
    use_stt(lambda audio_bytes, filename="answer.webm": {
        "text": "use a hash map for nums",
        "confidence": 0.41,
        "language": "en",
        "duration_s": 2.1,
    })
    low = client.post(
        f"/api/v1/sessions/{sid}/transcribe",
        json={"audio_b64": SAMPLE_AUDIO_B64, "filename": "clip.webm"},
    )
    assert low.status_code == 200
    assert low.json()["route"] == "confirm"
    assert "low_confidence" in low.json()["soft_flags"]
    assert client.get(f"/api/v1/sessions/{sid}").json()["turn_count"] == 0


def test_transcribe_double_pass_flags_unstable(client, make_session, use_stt, monkeypatch):
    monkeypatch.setenv("MOCKMATE_STT_DOUBLE_PASS", "true")
    session = make_session(["two-sum"])
    sid = session["session_id"]

    outputs = [
        {"text": "scan nums with hash map", "confidence": 0.9, "language": "en", "duration_s": 2.0},
        {"text": "scan numbers with heap map", "confidence": 0.9, "language": "en", "duration_s": 2.0},
    ]
    use_stt(lambda audio_bytes, filename="answer.webm": outputs.pop(0))

    resp = client.post(
        f"/api/v1/sessions/{sid}/transcribe",
        json={"audio_b64": SAMPLE_AUDIO_B64, "filename": "answer.wav"},
    )
    assert resp.status_code == 200
    assert resp.json()["route"] == "confirm"
    assert "unstable" in resp.json()["soft_flags"]


def test_transcribe_validation_and_error_shapes(client, make_session, use_stt):
    session = make_session(["two-sum"])
    sid = session["session_id"]

    # Unknown session -> 404
    r404 = client.post(
        "/api/v1/sessions/unknown-id/transcribe",
        json={"audio_b64": SAMPLE_AUDIO_B64},
    )
    assert r404.status_code == 404 and r404.json()["field"] == "session_id"

    # Bad base64 -> 422
    r_b64 = client.post(
        f"/api/v1/sessions/{sid}/transcribe",
        json={"audio_b64": "not-valid-base64!!!"},
    )
    assert r_b64.status_code == 422 and r_b64.json()["field"] == "audio_b64"

    # Unsupported extension -> 422
    r_ext = client.post(
        f"/api/v1/sessions/{sid}/transcribe",
        json={"audio_b64": SAMPLE_AUDIO_B64, "filename": "answer.exe"},
    )
    assert r_ext.status_code == 422 and r_ext.json()["field"] == "filename"

    # STT provider outage -> 503
    def _boom(audio_bytes, filename="answer.webm"):
        raise RuntimeError("stt down")

    use_stt(_boom)
    r503 = client.post(
        f"/api/v1/sessions/{sid}/transcribe",
        json={"audio_b64": SAMPLE_AUDIO_B64},
    )
    assert r503.status_code == 503 and r503.json()["field"] == "model"


# ---------------------------------------------------------------- AC8: voice vs typed turns


def test_typed_turn_never_calls_voice_model_or_returns_audio(
    client, make_session, use_turn_llm, use_voice_llm
):
    session = make_session(["two-sum"])
    sid = session["session_id"]

    use_turn_llm(lambda messages, schemas: {"content": "What is the time complexity?", "tool_calls": []})
    voice_calls = []
    use_voice_llm(lambda messages, voice="alloy": voice_calls.append(messages) or {"content": "x", "audio_b64": "AA==", "audio_format": "wav"})

    resp = client.post(f"/api/v1/sessions/{sid}/turn", json={"answer": "Use a hash map."})
    assert resp.status_code == 200
    body = resp.json()
    assert body["mode"] == "typed"
    assert body["audio"] is None
    assert voice_calls == []


def test_voice_turn_returns_audio_records_voice_mode_and_guards_before_speaking(
    client, make_session, use_turn_llm, use_voice_llm
):
    session = make_session(["two-sum"])
    sid = session["session_id"]
    bank_q = next(q for q in load_bank() if q["id"] == "two-sum")

    # Even if interviewer tries to leak the reference solution, voice_llm must only receive guarded text
    use_turn_llm(lambda messages, schemas: {
        "content": f"```python\n{bank_q['reference_solution']}\n```",
        "tool_calls": [],
    })
    spoken_prompts = []

    def _fake_voice(messages, voice="alloy"):
        spoken_prompts.append((messages, voice))
        return {"content": FALLBACK, "audio_b64": SAMPLE_AUDIO_B64, "audio_format": "wav"}

    use_voice_llm(_fake_voice)

    resp = client.post(
        f"/api/v1/sessions/{sid}/turn",
        json={"answer": "I will scan nums with a hash map.", "mode": "voice", "voice": "alloy"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["mode"] == "voice"
    assert body["step"]["type"] == "reply"
    assert body["step"]["message"] == FALLBACK
    assert body["audio"] == {"data_b64": SAMPLE_AUDIO_B64, "format": "wav"}

    # Verify guarded text went to VOICE_MODEL verbatim wrapper (never the reference solution)
    assert len(spoken_prompts) == 1
    user_spoken = spoken_prompts[0][0][-1]["content"]
    assert f'"{FALLBACK}"' in user_spoken
    assert "<read_aloud>" not in user_spoken
    assert "def two_sum" not in user_spoken

    # Transcript records mode="voice"
    transcript = client.get(f"/api/v1/sessions/{sid}/transcript").json()
    assert transcript["turns"][0]["mode"] == "voice"


def test_voice_model_failure_returns_503_without_mutating_session(
    client, make_session, use_turn_llm, use_voice_llm
):
    session = make_session(["two-sum", "valid-parentheses"])
    sid = session["session_id"]

    calls = [
        {"content": None, "tool_calls": [{"id": "c1", "name": "advance_question", "arguments": "{}"}]},
        {"content": "Moving on.", "tool_calls": []},
    ]
    use_turn_llm(lambda messages, schemas: calls.pop(0))
    use_voice_llm(lambda messages, voice="alloy": (_ for _ in ()).throw(RuntimeError("voice model down")))

    resp = client.post(
        f"/api/v1/sessions/{sid}/turn",
        json={"answer": "Hash map gives O(n).", "mode": "voice"},
    )
    assert resp.status_code == 503
    assert resp.json()["field"] == "model"

    # Session was NOT advanced and no turn was recorded
    detail = client.get(f"/api/v1/sessions/{sid}").json()
    assert detail["current_index"] == 0
    assert detail["turn_count"] == 0


def test_stream_turn_rejects_voice_mode_with_422(client, make_session):
    session = make_session(["two-sum"])
    sid = session["session_id"]

    resp = client.post(
        f"/api/v1/sessions/{sid}/turn/stream",
        json={"answer": "Hash map.", "mode": "voice"},
    )
    assert resp.status_code == 422
    assert resp.json()["field"] == "mode"
