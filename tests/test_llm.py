"""The usage log: one line per model call, and the numbers in it are the provider's own.

No key, no network. The client is replaced with a fake that returns the same shape the
OpenAI SDK returns for an OpenRouter response, including `usage.cost`.
"""
import json
from datetime import datetime
from types import SimpleNamespace

import pytest

from src import llm


class FakeCompletions:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return self.response


def fake_client(response) -> SimpleNamespace:
    completions = FakeCompletions(response)
    return SimpleNamespace(chat=SimpleNamespace(completions=completions),
                           completions=completions)


def response(*, content=None, tool_calls=None, cost=0.000123, model="google/gemini-3.8-flash",
             tokens=(120, 40), usage=True, reasoning=None):
    if usage:
        usage_obj = SimpleNamespace(prompt_tokens=tokens[0], completion_tokens=tokens[1])
        if cost is not None:
            usage_obj.cost = cost
    else:
        usage_obj = None
    message = SimpleNamespace(
        content=content,
        tool_calls=tool_calls,
        model_extra={"reasoning_details": reasoning} if reasoning is not None else {},
    )
    return SimpleNamespace(model=model, usage=usage_obj,
                           choices=[SimpleNamespace(message=message)])


def tool_call(name="get_question", arguments='{"question_id":"two-sum"}', call_id="call_1"):
    return SimpleNamespace(id=call_id, function=SimpleNamespace(name=name, arguments=arguments))


@pytest.fixture
def log_at(tmp_path, monkeypatch):
    path = tmp_path / "logs" / "usage.jsonl"
    monkeypatch.setattr(llm, "USAGE_LOG", path)
    return path


@pytest.fixture
def wire(monkeypatch, log_at):
    def _wire(resp):
        client = fake_client(resp)
        monkeypatch.setattr(llm, "_client", client)
        return client
    return _wire


def lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


# ---------------------------------------------------------------- the log line itself


def test_one_call_writes_exactly_one_line(wire, log_at):
    wire(response(content="hello"))
    llm.complete([{"role": "user", "content": "hi"}])
    assert len(lines(log_at)) == 1


def test_the_line_carries_the_agreed_fields_and_nothing_else(wire, log_at):
    wire(response(content="hello"))
    llm.complete([{"role": "user", "content": "hi"}])
    assert set(lines(log_at)[0]) == {
        "ts", "kind", "model", "tokens_in", "tokens_out", "cost_usd", "cost_source", "latency_ms",
    }


def test_tokens_are_the_providers_counts(wire, log_at):
    wire(response(content="hello", tokens=(1234, 56)))
    llm.complete([{"role": "user", "content": "hi"}])
    line = lines(log_at)[0]
    assert (line["tokens_in"], line["tokens_out"]) == (1234, 56)


def test_the_logged_cost_is_the_one_the_provider_reported(wire, log_at):
    wire(response(content="hello", cost=0.004321, tokens=(10, 2)))
    llm.complete([{"role": "user", "content": "hi"}])
    line = lines(log_at)[0]
    assert line["cost_usd"] == 0.004321
    assert line["cost_source"] == "provider"


def test_the_logged_cost_is_never_adjusted(wire, log_at):
    """Even a cost that looks wrong is the provider's number, and it is the one in the log."""
    wire(response(content="hello", cost=9.99, tokens=(1, 1)))
    llm.complete([{"role": "user", "content": "hi"}])
    assert lines(log_at)[0]["cost_usd"] == 9.99


def test_a_response_without_cost_logs_null(wire, log_at):
    wire(response(content="hello", cost=None))
    llm.complete([{"role": "user", "content": "hi"}])
    line = lines(log_at)[0]
    assert line["cost_usd"] is None
    assert line["cost_source"] == "unknown"


def test_a_response_without_usage_does_not_crash(wire, log_at):
    wire(response(content="hello", usage=False))
    llm.complete([{"role": "user", "content": "hi"}])
    line = lines(log_at)[0]
    assert (line["tokens_in"], line["tokens_out"]) == (0, 0)
    assert line["cost_usd"] is None


def test_the_model_logged_is_the_one_that_answered(wire, log_at):
    wire(response(content="hello", model="google/gemini-3.8-flash:free"))
    llm.complete([{"role": "user", "content": "hi"}])
    assert lines(log_at)[0]["model"] == "google/gemini-3.8-flash:free"


def test_the_timestamp_is_tbilisi_time(wire, log_at):
    wire(response(content="hello"))
    llm.complete([{"role": "user", "content": "hi"}])
    ts = lines(log_at)[0]["ts"]
    assert ts.endswith("+04:00"), ts
    assert datetime.fromisoformat(ts).utcoffset().total_seconds() == 4 * 3600


def test_latency_is_a_measurement(wire, log_at):
    wire(response(content="hello"))
    llm.complete([{"role": "user", "content": "hi"}])
    assert isinstance(lines(log_at)[0]["latency_ms"], int)
    assert lines(log_at)[0]["latency_ms"] >= 0


def test_the_log_never_contains_a_key_or_the_prompt(wire, log_at):
    wire(response(content="hello"))
    llm.complete([{"role": "user", "content": "my private answer about arrays"}])
    raw = log_at.read_text(encoding="utf-8")
    assert "private answer" not in raw
    assert "sk-or" not in raw


def test_the_log_directory_is_created_on_demand(wire, log_at):
    assert not log_at.parent.exists()
    wire(response(content="hello"))
    llm.complete([{"role": "user", "content": "hi"}])
    assert log_at.parent.is_dir()


# ---------------------------------------------------------------- the call shapes


def test_tool_calls_are_flattened_into_plain_dicts(wire):
    wire(response(tool_calls=[tool_call()]))
    out = llm.complete_tools([{"role": "user", "content": "q"}], [{"type": "function"}])
    assert out["tool_calls"] == [
        {"id": "call_1", "name": "get_question", "arguments": '{"question_id":"two-sum"}'}
    ]


def test_missing_arguments_become_an_empty_object(wire):
    """act.call_tool parses this string, so it must always be valid JSON."""
    wire(response(tool_calls=[tool_call(arguments=None)]))
    out = llm.complete_tools([{"role": "user", "content": "q"}], [{"type": "function"}])
    assert out["tool_calls"][0]["arguments"] == "{}"


def test_reasoning_details_survive_so_gemini_3_can_be_echoed_back(wire):
    wire(response(tool_calls=[tool_call()], reasoning="thinking..."))
    out = llm.complete_tools([{"role": "user", "content": "q"}], [{"type": "function"}])
    assert out["reasoning_details"] == "thinking..."


def test_no_tools_means_no_tools_in_the_request(wire):
    client = wire(response(content="hello"))
    llm.complete_tools([{"role": "user", "content": "q"}], [])
    sent = client.completions.calls[0]
    assert "tools" not in sent and "tool_choice" not in sent


def test_tools_are_offered_with_auto_choice(wire):
    client = wire(response(content="hello"))
    llm.complete_tools([{"role": "user", "content": "q"}], [{"type": "function"}])
    sent = client.completions.calls[0]
    assert sent["tool_choice"] == "auto" and sent["tools"] == [{"type": "function"}]


def test_a_schema_turn_parses_the_json_it_asked_for(wire):
    wire(response(content='{"verdict": "meets"}'))
    out = llm.complete([{"role": "user", "content": "q"}], schema={"type": "object"})
    assert out["data"] == {"verdict": "meets"}


def test_a_text_turn_returns_no_parsed_data(wire):
    wire(response(content="plain answer"))
    out = llm.complete([{"role": "user", "content": "q"}])
    assert out == {"content": "plain answer", "data": None}


# ---------------------------------------------------------------- the key


def test_a_missing_key_says_what_to_do(monkeypatch):
    monkeypatch.setattr(llm, "_client", None)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="OPENROUTER_API_KEY"):
        llm.get_client()


def test_the_client_is_built_once(monkeypatch):
    monkeypatch.setattr(llm, "_client", None)
    monkeypatch.setenv("LLM_PROVIDER", "openrouter")
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-not-a-real-key")
    first = llm.get_client()
    assert llm.get_client() is first
    monkeypatch.setattr(llm, "_client", None)


# ---------------------------------------------------------------- Week 6: the streamed call


def chunk(content=None, tool_calls=None, usage=None, model="google/gemini-3.8-flash", reasoning=None):
    delta = SimpleNamespace(content=content, tool_calls=tool_calls,
                            model_extra={"reasoning_details": reasoning} if reasoning else {})
    return SimpleNamespace(model=model, usage=usage, choices=[SimpleNamespace(delta=delta)])


def usage_chunk(tokens=(300, 25), cost=0.00042):
    usage = SimpleNamespace(prompt_tokens=tokens[0], completion_tokens=tokens[1], cost=cost)
    return SimpleNamespace(model="google/gemini-3.8-flash", usage=usage, choices=[])


def fragment(index, id=None, name=None, arguments=None):
    return SimpleNamespace(index=index, id=id,
                           function=SimpleNamespace(name=name, arguments=arguments))


def test_stream_yields_pieces_and_logs_time_to_first_token(wire, log_at):
    """Template test 1 (Lab-6/templates/test_state.py): the pieces join into the answer and
    exactly one usage line is written, after the last chunk, with ttft_ms."""
    client = wire([chunk("What is "), chunk("the complexity"), chunk("?"), usage_chunk()])
    s = llm.stream([{"role": "user", "content": "two-sum"}])
    pieces = list(s)
    assert len(pieces) > 1 and "".join(pieces) == s.text == "What is the complexity?"
    [line] = lines(log_at)
    assert line["kind"] == "stream" and isinstance(line["ttft_ms"], int)
    assert (line["tokens_in"], line["tokens_out"], line["cost_usd"]) == (300, 25, 0.00042)
    sent = client.chat.completions.calls[0]
    assert sent["stream"] is True and sent["stream_options"] == {"include_usage": True}
    assert sent["max_tokens"] == llm.MAX_TOKENS


def test_stream_stitches_tool_call_fragments_and_still_logs_once(wire, log_at):
    wire([
        chunk(tool_calls=[fragment(0, id="call_1", name="run_tests", arguments='{"question_')]),
        chunk(tool_calls=[fragment(0, arguments='id":"two-sum",')]),
        chunk(tool_calls=[fragment(0, arguments='"code":"x"}')]),
        usage_chunk(),
    ])
    s = llm.stream([{"role": "user", "content": "run it"}], tools=[{"type": "function"}])
    assert list(s) == []
    assert s.tool_calls == [{"id": "call_1", "name": "run_tests",
                             "arguments": '{"question_id":"two-sum","code":"x"}'}]
    [line] = lines(log_at)
    assert line["kind"] == "stream" and line["ttft_ms"] is None   # written even with no text


def test_stream_keeps_gemini_reasoning_for_the_next_round(wire, log_at):
    wire([chunk("Hi", reasoning=[{"type": "reasoning.text", "text": "a"}]),
          chunk(".", reasoning=[{"type": "reasoning.text", "text": "b"}]), usage_chunk()])
    s = llm.stream([{"role": "user", "content": "hi"}])
    list(s)
    assert [d["text"] for d in s.reasoning_details] == ["a", "b"]


def test_a_stream_that_fails_midway_still_writes_its_line(wire, log_at, monkeypatch):
    def broken():
        yield chunk("Half a ")
        raise RuntimeError("connection reset")

    wire([])
    s = llm.stream([{"role": "user", "content": "hi"}])
    monkeypatch.setattr(s, "_chunks", broken)
    with pytest.raises(RuntimeError):
        list(s)
    assert len(lines(log_at)) == 1


# ---------------------------------------------------------------- Week 6: live-run fixes


def test_an_empty_setting_falls_back_to_the_default(monkeypatch):
    """`MODEL_ID=` in .env once sent no model at all ("No models provided")."""
    monkeypatch.setenv("MODEL_ID", "")
    assert llm.env("MODEL_ID", "google/gemini-3.8-flash") == "google/gemini-3.8-flash"
    monkeypatch.setenv("MODEL_ID", "some/model")
    assert llm.env("MODEL_ID", "google/gemini-3.8-flash") == "some/model"


def test_interviewer_calls_cap_the_thinking_effort(wire, monkeypatch):
    """A stream sends the same thinking cap as complete_tools (the cap is now a provider
    parameter, MOCKMATE_REASONING_EFFORT; its default is "none" since ADR 0011)."""
    monkeypatch.setenv("MOCKMATE_REASONING_EFFORT", "low")
    client = wire(response(content="hello"))
    llm.complete_tools([{"role": "user", "content": "q"}], [])
    assert client.completions.calls[0]["extra_body"] == {"reasoning": {"effort": "low"}}
    client = wire([chunk("Hi."), usage_chunk()])
    list(llm.stream([{"role": "user", "content": "q"}]))
    assert client.completions.calls[0]["extra_body"] == {"reasoning": {"effort": "low"}}


def test_the_effort_cap_can_be_turned_off(wire, monkeypatch):
    monkeypatch.setenv("MOCKMATE_REASONING_EFFORT", "none")
    client = wire(response(content="hello"))
    llm.complete_tools([{"role": "user", "content": "q"}], [])
    assert "extra_body" not in client.completions.calls[0]
    client = wire([chunk("Hi."), usage_chunk()])
    list(llm.stream([{"role": "user", "content": "q"}]))
    assert "extra_body" not in client.completions.calls[0]


def test_a_cut_off_reply_is_reported_by_both_calls(wire):
    cut = response(content="Feel free to share any thoughts you")
    cut.choices[0].finish_reason = "length"
    wire(cut)
    assert llm.complete_tools([{"role": "user", "content": "q"}], [])["finish_reason"] == "length"
    last = chunk("you")
    last.choices[0].finish_reason = "length"
    wire([chunk("Feel free to share "), last, usage_chunk()])
    s = llm.stream([{"role": "user", "content": "q"}])
    list(s)
    assert s.finish_reason == "length"

# ---------------------------------------------------------------- multi-provider & Azure AI Foundry


def test_model_resolution_precedence_and_azure_defaults(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "azure")
    monkeypatch.setenv("MODEL_ID", "")  # empty counts as unset
    assert llm.resolve_model("model") == "gpt-6-luna"
    assert llm.resolve_model("voice") == "gpt-audio-mini"
    assert llm.resolve_model("stt") == "gpt-4o-mini-transcribe"

    monkeypatch.setenv("MODEL_ID", "my-custom-deployment")
    assert llm.resolve_model("model") == "my-custom-deployment"
    assert llm.resolve_model("model", explicit="override-deployment") == "override-deployment"


def test_unsupported_provider_and_missing_azure_creds_fail_loudly(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "mystery-cloud")
    with pytest.raises(RuntimeError, match="Unsupported LLM_PROVIDER"):
        llm.get_provider()

    llm.reset_clients()
    monkeypatch.setenv("LLM_PROVIDER", "azure")
    monkeypatch.delenv("AZURE_OPENAI_ENDPOINT", raising=False)
    monkeypatch.delenv("AZURE_OPENAI_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="AZURE_OPENAI_ENDPOINT"):
        llm.get_client()


def test_azure_client_uses_openai_v1_base_url(monkeypatch):
    llm.reset_clients()
    monkeypatch.setenv("LLM_PROVIDER", "azure")
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://demo.openai.azure.com")
    monkeypatch.setenv("AZURE_OPENAI_API_KEY", "azure-fake-key")
    client = llm.get_client()
    assert str(client.base_url).rstrip("/") == "https://demo.openai.azure.com/openai/v1"
    llm.reset_clients()


def test_azure_cost_estimates_dated_snapshot_and_rejects_bad_rate_json(wire, log_at, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "azure")
    wire(response(content="hello", cost=None, model="gpt-6-luna-2026-09-22", tokens=(3000, 250)))
    llm.complete([{"role": "user", "content": "hi"}], model="gpt-6-luna")
    line = lines(log_at)[0]
    assert line["cost_source"] == "estimated"
    # 3000 * 0.10/1M + 250 * 0.50/1M = 0.0003 + 0.000125 = 0.000425
    assert line["cost_usd"] == 0.000425

    monkeypatch.setenv("MOCKMATE_COST_RATES_JSON", "{not valid json")
    with pytest.raises(ValueError, match="MOCKMATE_COST_RATES_JSON"):
        llm.complete([{"role": "user", "content": "hi"}], model="gpt-6-luna")


def test_completion_params_adapt_per_provider_and_tool_mode(wire, monkeypatch):
    monkeypatch.setenv("MOCKMATE_REASONING_EFFORT", "low")
    monkeypatch.setenv("LLM_PROVIDER", "openrouter")
    c_or = wire(response(content="hi"))
    llm.complete_tools([{"role": "user", "content": "q"}], model="google/gemini-3.8-flash")
    assert c_or.completions.calls[0]["extra_body"] == {"reasoning": {"effort": "low"}}

    monkeypatch.setenv("LLM_PROVIDER", "azure")
    c_az = wire(response(content="hi", cost=None, model="gpt-6-luna"))
    llm.complete_tools([{"role": "user", "content": "q"}], model="gpt-6-luna")
    sent_az = c_az.completions.calls[0]
    assert sent_az["reasoning_effort"] == "low"
    assert sent_az["max_completion_tokens"] == llm.MAX_TOKENS
    assert "max_tokens" not in sent_az and "extra_body" not in sent_az

    # Azure GPT-6/reasoning models require reasoning_effort="none" with function tools
    c_az_tools = wire(response(content="hi", cost=None, model="gpt-6-luna"))
    llm.complete_tools([{"role": "user", "content": "q"}], tools=[{"type": "function"}], model="gpt-6-luna")
    assert c_az_tools.completions.calls[0]["reasoning_effort"] == "none"
    assert c_az_tools.completions.calls[0]["max_completion_tokens"] == llm.MAX_TOKENS

    # Non-reasoning Azure model uses standard max_tokens without reasoning_effort
    c_nr = wire(response(content="hi", cost=None, model="gpt-4.1-mini"))
    llm.complete_tools([{"role": "user", "content": "q"}], model="gpt-4.1-mini")
    assert "reasoning_effort" not in c_nr.completions.calls[0]
    assert c_nr.completions.calls[0]["max_tokens"] == llm.MAX_TOKENS

    # Default MOCKMATE_REASONING_EFFORT=none forwards reasoning_effort="none" on Azure gpt-6
    # and respects explicit max_tokens override (used by structured JSON report grading).
    monkeypatch.setenv("MOCKMATE_REASONING_EFFORT", "none")
    c_rep = wire(response(content='{"ok": true}', cost=None, model="gpt-6-luna"))
    llm.complete([{"role": "user", "content": "grade"}], model="gpt-6-luna", max_tokens=2048)
    assert c_rep.completions.calls[0]["reasoning_effort"] == "none"
    assert c_rep.completions.calls[0]["max_completion_tokens"] == 2048


def test_complete_voice_returns_audio_and_fails_loudly_when_audio_missing(monkeypatch, log_at):
    monkeypatch.setenv("LLM_PROVIDER", "azure")
    audio_obj = SimpleNamespace(data="UklGRg==", transcript="Sounds good, keep going.")
    usage_obj = SimpleNamespace(
        prompt_tokens=200,
        completion_tokens=300,
        completion_tokens_details=SimpleNamespace(audio_tokens=250),
    )
    msg = SimpleNamespace(content=None, audio=audio_obj)
    resp = SimpleNamespace(model="gpt-audio-mini", usage=usage_obj,
                           choices=[SimpleNamespace(message=msg)])
    monkeypatch.setattr(llm, "_client", fake_client(resp))

    out = llm.complete_voice([{"role": "user", "content": "Speak this"}], model="gpt-audio-mini")
    assert out == {"content": "Sounds good, keep going.", "audio_b64": "UklGRg==", "audio_format": "wav"}
    line = lines(log_at)[0]
    assert line["kind"] == "voice"
    assert line["audio_tokens_out"] == 250
    assert line["cost_source"] == "estimated" and line["cost_usd"] > 0

    # Missing audio payload must fail loudly instead of returning empty bytes
    empty_resp = SimpleNamespace(
        model="gpt-audio-mini",
        usage=usage_obj,
        choices=[SimpleNamespace(message=SimpleNamespace(content="text only", audio=None))],
    )
    monkeypatch.setattr(llm, "_client", fake_client(empty_resp))
    with pytest.raises(RuntimeError, match="no audio payload"):
        llm.complete_voice([{"role": "user", "content": "Speak this"}], model="gpt-audio-mini")


def test_transcribe_supports_logprobs_whisper_and_honest_missing_duration(monkeypatch, log_at):
    monkeypatch.setenv("LLM_PROVIDER", "azure")
    calls = []

    class FakeTranscriptions:
        def __init__(self, responses):
            self._responses = list(responses)

        def create(self, **kwargs):
            calls.append(kwargs)
            return self._responses.pop(0)

    fake = FakeTranscriptions([
        SimpleNamespace(
            text="I would use a hash map",
            logprobs=[{"logprob": -0.05}, {"logprob": -0.1}],
            languages=[{"language": "en"}],
            duration=12.0,
        ),
        SimpleNamespace(
            text="Use a stack",
            language="english",
            segments=[{"avg_logprob": -0.2}],
            duration=None,  # provider omitted duration -> must stay None / unknown cost
        ),
    ])
    monkeypatch.setattr(llm, "_audio_client", SimpleNamespace(audio=SimpleNamespace(transcriptions=fake)))

    out1 = llm.transcribe(b"RIFFfakewavbytes", filename="clip.wav", model="gpt-4o-mini-transcribe")
    assert out1["text"] == "I would use a hash map"
    assert out1["language"] == "en"
    assert out1["confidence"] is not None and 0.85 < out1["confidence"] <= 1.0
    assert calls[0]["include"] == ["logprobs"]

    out2 = llm.transcribe(b"RIFFfake", filename="clip.wav", model="whisper-1")
    assert out2["text"] == "Use a stack"
    assert out2["language"] == "english"
    assert out2["duration_s"] is None
    assert calls[1]["response_format"] == "verbose_json"

    logged = lines(log_at)
    assert logged[0]["kind"] == "stt" and logged[0]["cost_source"] == "estimated"
    assert logged[1]["kind"] == "stt" and logged[1]["cost_usd"] is None and logged[1]["cost_source"] == "unknown"


def test_a_stream_on_azure_uses_the_provider_parameters_and_estimates_cost(wire, log_at, monkeypatch):
    """gpt-6-luna takes max_completion_tokens, and reasoning_effort="none" when tools are offered;
    Azure reports no usage.cost, so the stream's line and its done-event numbers are estimates."""
    monkeypatch.setenv("LLM_PROVIDER", "azure")
    usage = SimpleNamespace(prompt_tokens=3000, completion_tokens=250, cost=None)
    client = wire([chunk("Hi.", model="gpt-6-luna-2026-09-22"),
                   SimpleNamespace(model="gpt-6-luna-2026-09-22", usage=usage, choices=[])])
    s = llm.stream([{"role": "user", "content": "q"}], tools=[{"type": "function"}],
                   model="gpt-6-luna")
    assert "".join(s) == "Hi."
    sent = client.chat.completions.calls[0]
    assert sent["stream"] is True and sent["max_completion_tokens"] == llm.MAX_TOKENS
    assert sent["reasoning_effort"] == "none" and "max_tokens" not in sent
    assert "temperature" not in sent and "extra_body" not in sent
    [line] = lines(log_at)
    assert line["kind"] == "stream" and isinstance(line["ttft_ms"], int)
    assert (line["cost_source"], line["cost_usd"]) == ("estimated", 0.000425)
    assert s.usage_numbers() == (3000, 250, 0.000425)


def test_a_stream_resolves_its_model_from_the_provider(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "azure")
    assert llm.stream([]).model == "gpt-6-luna"
    monkeypatch.setenv("MODEL_ID", "my-deployment")
    assert llm.stream([]).model == "my-deployment"
    assert llm.stream([], model="explicit").model == "explicit"
