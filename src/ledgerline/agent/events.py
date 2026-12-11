import json
import re
from collections.abc import Callable
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

from ledgerline.tools.registry import ToolOutcome

_DETAIL_LIMIT = 4000
_ANSWER_START = re.compile(r'\s*\{\s*"answer"\s*:\s*"')
_ESCAPES = {'"': '"', "\\": "\\", "/": "/", "b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t"}


class StepStarted(BaseModel):
    type: Literal["step_started"] = "step_started"
    step: int


class ToolStarted(BaseModel):
    type: Literal["tool_started"] = "tool_started"
    id: str
    name: str


class ToolCalled(BaseModel):
    type: Literal["tool_called"] = "tool_called"
    id: str
    name: str
    input: dict[str, Any]


class ToolFinished(BaseModel):
    type: Literal["tool_finished"] = "tool_finished"
    id: str
    name: str
    is_error: bool
    summary: str
    detail: str
    duration_ms: int
    """Wall time of the tool call itself, excluding the model writing its input."""


class AnswerDelta(BaseModel):
    type: Literal["answer_delta"] = "answer_delta"
    text: str


class AnswerReset(BaseModel):
    type: Literal["answer_reset"] = "answer_reset"


AgentEvent = Annotated[
    StepStarted | ToolStarted | ToolCalled | ToolFinished | AnswerDelta | AnswerReset,
    Field(discriminator="type"),
]
EventSink = Callable[[AgentEvent], None]


def tool_finished(name: str, outcome: ToolOutcome, duration_ms: int) -> ToolFinished:
    return ToolFinished(
        id=outcome.tool_use_id,
        name=name,
        is_error=outcome.is_error,
        summary=_summary(outcome),
        detail=outcome.content[:_DETAIL_LIMIT],
        duration_ms=duration_ms,
    )


def _summary(outcome: ToolOutcome) -> str:
    try:
        data = json.loads(outcome.content)
    except ValueError:
        data = None
    if outcome.is_error:
        return str(data.get("error")) if isinstance(data, dict) else "Tool failed"
    if outcome.result is not None:
        n = outcome.result.row_count
        rows = f"{n} {'row' if n == 1 else 'rows'}"
        return f"{rows} (truncated)" if outcome.result.truncated else rows
    if isinstance(data, list):
        return f"{len(data)} {'result' if len(data) == 1 else 'results'}"
    return "Done"


class AnswerTextExtractor:
    """Decodes the "answer" string of a streamed FinalAnswer JSON object as it arrives.

    Relies on "answer" being the first property of the structured output.
    """

    def __init__(self) -> None:
        self._buffer = ""
        self._pos: int | None = None
        self._closed = False
        self.emitted = False

    def feed(self, chunk: str) -> str:
        self._buffer += chunk
        if self._closed:
            return ""
        if self._pos is None:
            match = _ANSWER_START.match(self._buffer)
            if match is None:
                return ""
            self._pos = match.end()
        out: list[str] = []
        buf, i = self._buffer, self._pos
        while i < len(buf):
            ch = buf[i]
            if ch == '"':
                self._closed = True
                i += 1
                break
            if ch != "\\":
                out.append(ch)
                i += 1
                continue
            if i + 1 >= len(buf):
                break
            esc = buf[i + 1]
            if esc == "u":
                if i + 6 > len(buf):
                    break
                code = int(buf[i + 2 : i + 6], 16)
                if 0xD800 <= code < 0xDC00:
                    if i + 12 > len(buf):
                        break
                    low = int(buf[i + 8 : i + 12], 16)
                    out.append(chr(0x10000 + ((code - 0xD800) << 10) + (low - 0xDC00)))
                    i += 12
                else:
                    out.append(chr(code))
                    i += 6
                continue
            out.append(_ESCAPES.get(esc, esc))
            i += 2
        self._pos = i
        text = "".join(out)
        if text:
            self.emitted = True
        return text
