import os
import time
from collections.abc import Callable
from typing import Any, Literal, Protocol

import anthropic
from anthropic import transform_schema
from pydantic import BaseModel, ConfigDict

from ledgerline.config import Settings

FALLBACK_BETA = "server-side-fallback-2026-07-01"

_RETRY_STATUSES = {408, 409, 429}
_MIN_ATTEMPT_SECONDS = 1.0


class Usage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0

    @property
    def total(self) -> int:
        return (
            self.input_tokens
            + self.output_tokens
            + self.cache_creation_input_tokens
            + self.cache_read_input_tokens
        )

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
            cache_creation_input_tokens=self.cache_creation_input_tokens
            + other.cache_creation_input_tokens,
            cache_read_input_tokens=self.cache_read_input_tokens + other.cache_read_input_tokens,
        )


class ToolCall(BaseModel):
    id: str
    name: str
    input: dict[str, Any]


class LLMResponse(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    stop_reason: str
    content: list[Any]
    text: str
    tool_calls: list[ToolCall]
    usage: Usage
    model: str


class TextDelta(BaseModel):
    type: Literal["text_delta"] = "text_delta"
    text: str


class ToolUseStart(BaseModel):
    type: Literal["tool_use_start"] = "tool_use_start"
    id: str
    name: str


StreamEvent = TextDelta | ToolUseStart
StreamListener = Callable[[StreamEvent], None]


class LLMError(Exception):
    pass


def json_output_format(model: type[BaseModel]) -> dict[str, Any]:
    return {"type": "json_schema", "schema": transform_schema(model)}


class LLMClient(Protocol):
    def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        system: str,
        *,
        output_format: dict[str, Any] | None = None,
        timeout: float | None = None,
        on_event: StreamListener | None = None,
    ) -> LLMResponse: ...


class AnthropicClient:
    """Retries here, not in the SDK, so every attempt of one complete() fits its timeout."""

    def __init__(
        self,
        settings: Settings,
        client: anthropic.Anthropic | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._settings = settings
        self._client = client
        self._clock = clock
        self._sleep = sleep

    def _get_client(self) -> anthropic.Anthropic:
        if self._client is None:
            # docker compose exports an unset key as ""; drop it so the SDK credential chain runs
            if not os.environ.get("ANTHROPIC_API_KEY"):
                os.environ.pop("ANTHROPIC_API_KEY", None)
            try:
                self._client = anthropic.Anthropic(max_retries=0)
            except Exception as exc:
                raise LLMError(f"failed to construct Anthropic client: {exc}") from exc
        return self._client

    def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        system: str,
        *,
        output_format: dict[str, Any] | None = None,
        timeout: float | None = None,
        on_event: StreamListener | None = None,
    ) -> LLMResponse:
        """With on_event, streams; an attempt that already emitted events is not retried."""
        client = self._get_client()
        s = self._settings
        output_config: dict[str, Any] = {"effort": s.llm_effort}
        if output_format is not None:
            output_config["format"] = output_format
        # opus-5-5 always thinks (display only sets whether a summary comes back for traces)
        # and rejects forced tool_choice
        kwargs: dict[str, Any] = {
            "model": s.llm_model,
            "max_tokens": s.llm_max_tokens,
            "output_config": output_config,
            "thinking": {"type": "adaptive", "display": s.llm_thinking_display},
            "cache_control": {"type": "ephemeral"},
            "system": system,
            "tools": tools,
            "messages": messages,
        }
        deadline = None if timeout is None else self._clock() + timeout
        if s.llm_refusal_fallback:
            kwargs["betas"] = [FALLBACK_BETA]
            kwargs["fallbacks"] = "default"
        api = client.beta.messages if s.llm_refusal_fallback else client.messages
        attempt = 0
        while True:
            if deadline is not None:
                kwargs["timeout"] = deadline - self._clock()
            emitted = False

            def emit(event: StreamEvent) -> None:
                nonlocal emitted
                emitted = True
                assert on_event is not None
                on_event(event)

            try:
                raw = api.create(**kwargs) if on_event is None else _stream(api, kwargs, emit)
                return _to_response(raw)
            except Exception as exc:
                delay = _retry_delay(exc, attempt, s)
                if (
                    emitted
                    or delay is None
                    or attempt >= s.llm_max_retries
                    or (
                        deadline is not None
                        and deadline - self._clock() - delay < _MIN_ATTEMPT_SECONDS
                    )
                ):
                    raise _llm_error(exc) from exc
                self._sleep(delay)
                attempt += 1


def _stream(api: Any, kwargs: dict[str, Any], emit: StreamListener) -> Any:
    with api.stream(**kwargs) as stream:
        for event in stream:
            if event.type == "text" and event.text:
                emit(TextDelta(text=event.text))
            elif event.type == "content_block_start" and event.content_block.type == "tool_use":
                emit(ToolUseStart(id=event.content_block.id, name=event.content_block.name))
        return stream.get_final_message()


def _retry_delay(exc: Exception, attempt: int, s: Settings) -> float | None:
    """Seconds to wait before retrying, or None when the error is not retryable."""
    backoff = min(s.llm_backoff_max_s, s.llm_backoff_base_s * 2.0**attempt)
    if isinstance(exc, anthropic.APIConnectionError):
        return backoff
    if not isinstance(exc, anthropic.APIStatusError):
        return None
    headers = exc.response.headers
    should_retry = headers.get("x-should-retry")
    if should_retry == "false":
        return None
    if should_retry != "true" and exc.status_code not in _RETRY_STATUSES and exc.status_code < 500:
        return None
    try:
        retry_after = float(headers.get("retry-after", ""))
    except ValueError:
        return backoff
    return retry_after if 0 < retry_after <= s.llm_retry_after_max_s else backoff


def _llm_error(exc: Exception) -> LLMError:
    if isinstance(exc, anthropic.APIStatusError):
        return LLMError(f"Anthropic API error {exc.status_code}: {exc.message}")
    if isinstance(exc, anthropic.APIError):
        return LLMError(f"Anthropic API error: {exc.message}")
    # SDK raises TypeError at request time when no credentials resolve
    return LLMError(f"Anthropic request failed: {exc}")


def _to_response(raw: Any) -> LLMResponse:
    blocks = list(raw.content)
    u = raw.usage
    return LLMResponse(
        stop_reason=str(raw.stop_reason),
        content=blocks,
        text="\n".join(b.text for b in blocks if b.type == "text"),
        tool_calls=[
            ToolCall(id=b.id, name=b.name, input=dict(b.input))
            for b in blocks
            if b.type == "tool_use"
        ],
        usage=Usage(
            input_tokens=u.input_tokens or 0,
            output_tokens=u.output_tokens or 0,
            cache_creation_input_tokens=getattr(u, "cache_creation_input_tokens", None) or 0,
            cache_read_input_tokens=getattr(u, "cache_read_input_tokens", None) or 0,
        ),
        model=raw.model,
    )
