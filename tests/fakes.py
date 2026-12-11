import hashlib
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from ledgerline.agent.result import AgentResult
from ledgerline.conversations.schema import Conversation, ConversationSummary, ToolStep, Turn
from ledgerline.corpus.schema import (
    DatasetSummary,
    EmbeddedChunk,
    IngestPhase,
    IngestRun,
    IngestState,
)
from ledgerline.embeddings.base import EmbeddingError, Vector
from ledgerline.llm.client import (
    LLMResponse,
    StreamListener,
    TextDelta,
    ToolCall,
    ToolUseStart,
    Usage,
)
from ledgerline.response.schema import AskResponse


class FakeEmbedder:
    provider = "fake"
    model_name = "fake"

    def __init__(self, dimension: int = 8, fail_on_call: int | None = None) -> None:
        self.dimension = dimension
        self.fail_on_call = fail_on_call
        self.calls: list[list[str]] = []

    def _vector(self, text: str) -> Vector:
        digest = hashlib.sha256(text.encode()).digest()
        return [digest[i % len(digest)] / 255 for i in range(self.dimension)]

    def embed_documents(self, texts: Sequence[str]) -> list[Vector]:
        self.calls.append(list(texts))
        if self.fail_on_call is not None and len(self.calls) == self.fail_on_call:
            raise EmbeddingError("fake embedder failure")
        return [self._vector(t) for t in texts]

    def embed_query(self, text: str) -> Vector:
        return self._vector(text)


class NullLock:
    def __enter__(self) -> None:
        return None

    def __exit__(self, *exc: object) -> None:
        return None


class InMemoryChunkStore:
    def __init__(self, dimension: int) -> None:
        self.dimension = dimension
        self.rows: list[EmbeddedChunk] = []

    def count(self) -> int:
        return len(self.rows)

    def embedding_dimension(self) -> int:
        return self.dimension

    def replace_all(self, chunks: Sequence[EmbeddedChunk]) -> int:
        self.rows = list(chunks)
        return len(self.rows)


class InMemoryRunStore:
    def __init__(self) -> None:
        self.runs: dict[UUID, IngestRun] = {}
        self.order: list[UUID] = []
        self.progress_history: list[tuple[IngestPhase, int, int]] = []

    def get(self, run_id: UUID) -> IngestRun:
        return self.runs[run_id]

    def _update(self, run_id: UUID, **fields: object) -> None:
        self.runs[run_id] = self.runs[run_id].model_copy(
            update={**fields, "updated_at": datetime.now(UTC)}
        )

    def latest(self) -> IngestRun | None:
        return self.runs[self.order[-1]] if self.order else None

    def last_ready(self) -> IngestRun | None:
        ready = [
            self.runs[i]
            for i in self.order
            if self.runs[i].state in (IngestState.SUCCEEDED, IngestState.SKIPPED)
        ]
        return ready[-1] if ready else None

    def start(self, provider: str, model: str) -> UUID:
        run_id = uuid4()
        now = datetime.now(UTC)
        self.runs[run_id] = IngestRun(
            run_id=run_id,
            state=IngestState.RUNNING,
            phase=None,
            processed=0,
            total=0,
            chunk_count=None,
            embed_provider=provider,
            embed_model=model,
            manifest_hash=None,
            error=None,
            started_at=now,
            updated_at=now,
            finished_at=None,
        )
        self.order.append(run_id)
        return run_id

    def update_progress(self, run_id: UUID, phase: IngestPhase, processed: int, total: int) -> None:
        self.progress_history.append((phase, processed, total))
        self._update(run_id, phase=phase, processed=processed, total=total)

    def finish(
        self,
        run_id: UUID,
        state: IngestState,
        *,
        chunk_count: int | None = None,
        manifest_hash: str | None = None,
        error: str | None = None,
        dataset: DatasetSummary | None = None,
    ) -> None:
        self._update(
            run_id,
            state=state,
            chunk_count=chunk_count,
            manifest_hash=manifest_hash,
            error=error,
            finished_at=datetime.now(UTC),
            **(dataset.model_dump() if dataset else {}),
        )

    def mark_interrupted(self) -> int:
        stale = [i for i in self.order if self.runs[i].state is IngestState.RUNNING]
        for run_id in stale:
            self.finish(run_id, IngestState.FAILED, error="interrupted")
        return len(stale)


class FakeLLM:
    """Returns or raises scripted items in order; repeats the last one when exhausted."""

    def __init__(self, script: Sequence[LLMResponse | Exception]) -> None:
        self.script = list(script)
        self.calls: list[list[dict[str, Any]]] = []
        self.output_formats: list[dict[str, Any] | None] = []
        self.timeouts: list[float | None] = []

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
        """With on_event, streams text in 7-char chunks and announces each tool call."""
        self.calls.append(list(messages))
        self.output_formats.append(output_format)
        self.timeouts.append(timeout)
        item = self.script[min(len(self.calls), len(self.script)) - 1]
        if isinstance(item, Exception):
            raise item
        if on_event is not None:
            for i in range(0, len(item.text), 7):
                on_event(TextDelta(text=item.text[i : i + 7]))
            for call in item.tool_calls:
                on_event(ToolUseStart(id=call.id, name=call.name))
        return item


def tool_turn(
    *calls: ToolCall, usage: Usage | None = None, model: str = "claude-opus-5-5"
) -> LLMResponse:
    return LLMResponse(
        stop_reason="tool_use",
        content=[{"type": "tool_use", "id": c.id, "name": c.name, "input": c.input} for c in calls],
        text="",
        tool_calls=list(calls),
        usage=usage or Usage(input_tokens=100, output_tokens=10),
        model=model,
    )


def text_turn(
    text: str,
    usage: Usage | None = None,
    stop_reason: str = "end_turn",
    model: str = "claude-opus-5-5",
) -> LLMResponse:
    return LLMResponse(
        stop_reason=stop_reason,
        content=[{"type": "text", "text": text}] if text else [],
        text=text,
        tool_calls=[],
        usage=usage or Usage(input_tokens=100, output_tokens=10),
        model=model,
    )


class FakeRunLog:
    def __init__(self) -> None:
        self.results: list[AgentResult] = []

    def record(self, result: AgentResult) -> None:
        self.results.append(result)


class InMemoryConversationStore:
    def __init__(self, fail: Exception | None = None) -> None:
        self.conversations: dict[UUID, Conversation] = {}
        self.fail = fail

    def list(self, limit: int) -> list[ConversationSummary]:
        ordered = sorted(self.conversations.values(), key=lambda c: c.updated_at, reverse=True)
        return [ConversationSummary.model_validate(c.model_dump()) for c in ordered[:limit]]

    def get(self, conversation_id: UUID) -> Conversation | None:
        return self.conversations.get(conversation_id)

    def open(self, conversation_id: UUID, title: str) -> Conversation:
        if self.fail:
            raise self.fail
        if conversation_id not in self.conversations:
            now = datetime.now(UTC)
            self.conversations[conversation_id] = Conversation(
                conversation_id=conversation_id,
                title=title,
                created_at=now,
                updated_at=now,
                turns=[],
            )
        return self.conversations[conversation_id]

    def append(
        self,
        conversation_id: UUID,
        question: str,
        response: AskResponse,
        tools: Sequence[ToolStep],
    ) -> None:
        conversation = self.conversations[conversation_id]
        now = datetime.now(UTC)
        turn = Turn(
            position=len(conversation.turns) + 1,
            question=question,
            response=response,
            tools=list(tools),
            created_at=now,
        )
        self.conversations[conversation_id] = conversation.model_copy(
            update={"turns": [*conversation.turns, turn], "updated_at": now}
        )
