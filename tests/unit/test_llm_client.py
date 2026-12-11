import json
from collections.abc import Callable
from typing import Any

import anthropic
import httpx
import pytest
from anthropic.types import Message, TextBlock, ToolUseBlock
from anthropic.types import Usage as SdkUsage

from ledgerline.config import Settings
from ledgerline.llm.client import AnthropicClient, LLMError, ToolCall, json_output_format
from ledgerline.response.schema import FinalAnswer


class _Stream:
    def __init__(self, events: list[Any], final: Any) -> None:
        self.events = events
        self.final = final

    def __enter__(self) -> "_Stream":
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def __iter__(self) -> Any:
        return iter(self.events)

    def get_final_message(self) -> Any:
        return self.final


class _Endpoint:
    def __init__(self, owner: "_Stub") -> None:
        self.owner = owner

    def stream(self, **kwargs: Any) -> _Stream:
        self.owner.calls.append((self, kwargs))
        if self.owner.error:
            raise self.owner.error
        return _Stream(self.owner.stream_events, self.owner.response)

    def create(self, **kwargs: Any) -> Any:
        self.owner.calls.append((self, kwargs))
        if self.owner.effect:
            return self.owner.effect(kwargs)
        if self.owner.error:
            raise self.owner.error
        return self.owner.response


class _Beta:
    def __init__(self, owner: "_Stub") -> None:
        self.messages = _Endpoint(owner)


class _Stub:
    def __init__(self, response: Any = None, error: Exception | None = None) -> None:
        self.response = response
        self.error = error
        self.effect: Callable[[dict[str, Any]], Any] | None = None
        self.stream_events: list[Any] = []
        self.calls: list[tuple[_Endpoint, dict[str, Any]]] = []
        self.messages = _Endpoint(self)
        self.beta = _Beta(self)


def _message(content: list[Any], stop_reason: str) -> Message:
    return Message(
        id="msg_1",
        type="message",
        role="assistant",
        model="claude-opus-5-5",
        content=content,
        stop_reason=stop_reason,  # type: ignore[arg-type]
        stop_sequence=None,
        usage=SdkUsage(input_tokens=11, output_tokens=7),
    )


def _client(stub: _Stub, **overrides: Any) -> AnthropicClient:
    settings = Settings(**overrides)
    return AnthropicClient(settings, client=stub)  # type: ignore[arg-type]


def _complete(client: AnthropicClient) -> Any:
    return client.complete([{"role": "user", "content": "hi"}], [{"name": "run_sql"}], "sys")


def test_maps_tool_use_response() -> None:
    blocks = [ToolUseBlock(id="tu_1", name="run_sql", input={"sql": "select 1"}, type="tool_use")]
    resp = _complete(_client(_Stub(_message(blocks, "tool_use"))))
    assert resp.stop_reason == "tool_use"
    assert resp.tool_calls == [ToolCall(id="tu_1", name="run_sql", input={"sql": "select 1"})]
    assert resp.usage.input_tokens == 11
    assert resp.usage.cache_read_input_tokens == 0
    assert resp.model == "claude-opus-5-5"
    assert resp.content == blocks


def test_maps_text_response() -> None:
    blocks = [
        TextBlock(text="a", type="text", citations=None),
        TextBlock(text="b", type="text", citations=None),
    ]
    resp = _complete(_client(_Stub(_message(blocks, "end_turn"))))
    assert resp.text == "a\nb"
    assert resp.tool_calls == []


def test_request_shape_with_fallback() -> None:
    stub = _Stub(_message([], "end_turn"))
    _complete(_client(stub))
    endpoint, kw = stub.calls[0]
    assert endpoint is stub.beta.messages
    assert kw["model"] == "claude-opus-5-5"
    assert kw["max_tokens"] == 16000
    assert kw["output_config"] == {"effort": "medium"}
    assert kw["cache_control"] == {"type": "ephemeral"}
    assert kw["system"] == "sys"
    assert kw["tools"] == [{"name": "run_sql"}]
    assert kw["messages"] == [{"role": "user", "content": "hi"}]
    assert kw["betas"] == ["server-side-fallback-2026-07-01"]
    assert kw["fallbacks"] == "default"
    assert kw["thinking"] == {"type": "adaptive", "display": "summarized"}
    assert "tool_choice" not in kw


def test_request_shape_without_fallback() -> None:
    stub = _Stub(_message([], "end_turn"))
    _complete(_client(stub, llm_refusal_fallback=False))
    endpoint, kw = stub.calls[0]
    assert endpoint is stub.messages
    assert "betas" not in kw and "fallbacks" not in kw
    assert kw["output_config"] == {"effort": "medium"}
    assert kw["thinking"] == {"type": "adaptive", "display": "summarized"}


def test_non_retryable_error_raises_llm_error() -> None:
    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    err = anthropic.BadRequestError("bad", response=httpx.Response(400, request=req), body=None)
    with pytest.raises(LLMError, match="400"):
        _complete(_client(_Stub(error=err)))


def test_missing_api_key_raises_llm_error_on_complete(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    client = AnthropicClient(Settings())
    with pytest.raises(LLMError, match="authentication"):
        _complete(client)


def test_empty_api_key_with_auth_token_reaches_sdk(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "tok")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:1")
    with pytest.raises(LLMError) as ei:
        _complete(AnthropicClient(Settings(llm_max_retries=0)))
    assert "authentication" not in str(ei.value)


_FORMAT = {"type": "json_schema", "schema": {"type": "object"}}


@pytest.mark.parametrize("fallback", [True, False])
def test_output_format_sent(fallback: bool) -> None:
    stub = _Stub(_message([], "end_turn"))
    client = _client(stub, llm_refusal_fallback=fallback)
    client.complete([], [], "sys", output_format=_FORMAT)
    endpoint, kwargs = stub.calls[0]
    assert endpoint is (stub.beta.messages if fallback else stub.messages)
    assert kwargs["output_config"] == {"effort": "medium", "format": _FORMAT}


def test_no_format_keeps_effort_only() -> None:
    stub = _Stub(_message([], "end_turn"))
    _complete(_client(stub))
    assert stub.calls[0][1]["output_config"] == {"effort": "medium"}
    assert "timeout" not in stub.calls[0][1]


def test_timeout_forwarded() -> None:
    stub = _Stub(_message([], "end_turn"))
    _client(stub).complete([], [], "sys", timeout=42.0)
    assert stub.calls[0][1]["timeout"] == pytest.approx(42.0, abs=0.5)


def test_json_output_format_strict() -> None:
    fmt = json_output_format(FinalAnswer)
    assert fmt["type"] == "json_schema"
    text = json.dumps(fmt["schema"])
    assert fmt["schema"]["additionalProperties"] is False
    for key in ("minimum", "maximum", "minLength", "maxLength"):
        assert key not in text


_REQ = httpx.Request("POST", "https://api.anthropic.com/v1/messages")


def _status_error(code: int, headers: dict[str, str] | None = None) -> anthropic.APIStatusError:
    resp = httpx.Response(code, request=_REQ, headers=headers)
    return anthropic.APIStatusError("overloaded", response=resp, body=None)


class _FakeTime:
    def __init__(self) -> None:
        self.now = 1000.0
        self.sleeps: list[float] = []

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def _timed_client(stub: _Stub, t: _FakeTime, **overrides: Any) -> AnthropicClient:
    return AnthropicClient(
        Settings(**overrides),
        client=stub,  # type: ignore[arg-type]
        clock=t.clock,
        sleep=t.sleep,
    )


def test_sdk_client_built_without_retries(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    client = AnthropicClient(Settings(llm_max_retries=5))
    assert client._get_client().max_retries == 0


def test_timeouts_stay_within_budget() -> None:
    t = _FakeTime()
    stub = _Stub()

    def time_out(kwargs: dict[str, Any]) -> Any:
        t.now += kwargs["timeout"]
        raise anthropic.APITimeoutError(request=_REQ)

    stub.effect = time_out
    with pytest.raises(LLMError):
        _timed_client(stub, t, llm_max_retries=5).complete([], [], "sys", timeout=30.0)
    assert t.now - 1000.0 <= 30.0 + 0.01


def test_retryable_errors_retry_only_while_time_remains() -> None:
    t = _FakeTime()
    stub = _Stub()

    def overloaded(kwargs: dict[str, Any]) -> Any:
        assert kwargs["timeout"] <= 12.0 - (t.now - 1000.0) + 1e-9
        t.now += 5.0
        raise _status_error(529)

    stub.effect = overloaded
    with pytest.raises(LLMError, match="529"):
        _timed_client(stub, t, llm_max_retries=10).complete([], [], "sys", timeout=12.0)
    assert len(stub.calls) == 2
    assert t.now - 1000.0 <= 12.0


def test_retry_after_beyond_deadline_not_waited() -> None:
    t = _FakeTime()
    stub = _Stub(error=_status_error(429, {"retry-after": "60"}))
    with pytest.raises(LLMError, match="429"):
        _timed_client(stub, t).complete([], [], "sys", timeout=30.0)
    assert len(stub.calls) == 1
    assert t.sleeps == []


def test_retry_after_honoured_within_deadline() -> None:
    t = _FakeTime()
    stub = _Stub()
    outcomes: list[Any] = [_status_error(429, {"retry-after": "3"}), _message([], "end_turn")]

    def script(kwargs: dict[str, Any]) -> Any:
        item = outcomes.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    stub.effect = script
    resp = _timed_client(stub, t).complete([], [], "sys", timeout=30.0)
    assert resp.stop_reason == "end_turn"
    assert t.sleeps == [3.0]
    assert stub.calls[1][1]["timeout"] == pytest.approx(27.0)


def test_retries_capped_without_timeout() -> None:
    t = _FakeTime()
    stub = _Stub(error=anthropic.APIConnectionError(request=_REQ))
    with pytest.raises(LLMError):
        _timed_client(stub, t, llm_max_retries=2).complete([], [], "sys")
    assert len(stub.calls) == 3
    assert "timeout" not in stub.calls[0][1]


def test_non_retryable_status_not_retried() -> None:
    t = _FakeTime()
    stub = _Stub(error=_status_error(400))
    with pytest.raises(LLMError, match="400"):
        _timed_client(stub, t).complete([], [], "sys", timeout=30.0)
    assert len(stub.calls) == 1


def test_streams_text_and_tool_starts_to_listener() -> None:
    from types import SimpleNamespace as NS

    from ledgerline.llm.client import StreamEvent, TextDelta, ToolUseStart

    blocks = [ToolUseBlock(id="tu_1", name="run_sql", input={"sql": "select 1"}, type="tool_use")]
    stub = _Stub(_message(blocks, "tool_use"))
    stub.stream_events = [
        NS(type="text", text="Hel"),
        NS(type="text", text="lo"),
        NS(type="content_block_start", content_block=NS(type="text")),
        NS(
            type="content_block_start", content_block=NS(type="tool_use", id="tu_1", name="run_sql")
        ),
    ]
    seen: list[StreamEvent] = []
    resp = _client(stub).complete([], [], "sys", on_event=seen.append)
    assert seen == [
        TextDelta(text="Hel"),
        TextDelta(text="lo"),
        ToolUseStart(id="tu_1", name="run_sql"),
    ]
    assert resp.tool_calls == [ToolCall(id="tu_1", name="run_sql", input={"sql": "select 1"})]
    assert stub.calls[0][0] is stub.beta.messages


def test_stream_error_after_events_is_not_retried() -> None:
    from types import SimpleNamespace as NS

    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    err = anthropic.APIStatusError(
        "overloaded", response=httpx.Response(529, request=req), body=None
    )

    class _Failing(_Stream):
        def __iter__(self) -> Any:
            yield NS(type="text", text="partial")
            raise err

    stub = _Stub(_message([], "end_turn"))
    stub.beta.messages.stream = lambda **kw: (stub.calls.append((None, kw)), _Failing([], None))[1]  # type: ignore[method-assign]
    with pytest.raises(LLMError, match="529"):
        _client(stub, llm_max_retries=3).complete([], [], "sys", on_event=lambda e: None)
    assert len(stub.calls) == 1


def test_backoff_follows_settings() -> None:
    t = _FakeTime()
    stub = _Stub(error=anthropic.APIConnectionError(request=_REQ))
    with pytest.raises(LLMError):
        _timed_client(
            stub, t, llm_max_retries=3, llm_backoff_base_s=1.0, llm_backoff_max_s=3.0
        ).complete([], [], "sys")
    assert t.sleeps == [1.0, 2.0, 3.0]


def test_retry_after_above_cap_falls_back_to_backoff() -> None:
    t = _FakeTime()
    outcomes: list[Any] = [_status_error(429, {"retry-after": "3"}), _message([], "end_turn")]

    def script(kwargs: dict[str, Any]) -> Any:
        item = outcomes.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    stub = _Stub()
    stub.effect = script
    _timed_client(stub, t, llm_retry_after_max_s=2.0).complete([], [], "sys", timeout=30.0)
    assert t.sleeps == [0.5]
