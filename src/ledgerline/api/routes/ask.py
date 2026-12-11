import logging
import queue
import threading
from collections.abc import Callable, Iterator
from typing import Annotated, Literal
from uuid import UUID, uuid4

import psycopg
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from psycopg_pool import PoolTimeout
from pydantic import BaseModel, StringConstraints

from ledgerline.agent.events import AgentEvent, ToolCalled, ToolFinished, ToolStarted
from ledgerline.agent.history import PriorTurn
from ledgerline.api.deps import AgentRunner, get_agent_runner, get_conversation_store
from ledgerline.conversations.schema import Conversation, ToolStep, title_for
from ledgerline.conversations.store import ConversationStore
from ledgerline.guardrails.injection import GUARD_UNAVAILABLE, GuardUnavailableError
from ledgerline.response.build import build_response
from ledgerline.response.schema import AskResponse

HEARTBEAT_SECONDS = 10.0

logger = logging.getLogger(__name__)


class AskRequest(BaseModel):
    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
    ]
    conversation_id: UUID | None = None
    """Continue this conversation, or start one with this id; a new id is made when omitted."""


class ConversationOpened(BaseModel):
    type: Literal["conversation"] = "conversation"
    conversation_id: UUID
    title: str


class RunDone(BaseModel):
    type: Literal["done"] = "done"
    response: AskResponse


class RunFailed(BaseModel):
    type: Literal["failed"] = "failed"
    status: int
    detail: str


StreamItem = AgentEvent | ConversationOpened | RunDone | RunFailed


router = APIRouter()


@router.post(
    "/ask",
    response_class=StreamingResponse,
    responses={
        200: {
            "content": {"text/event-stream": {}},
            "description": "Agent events, then one `done` (with the AskResponse) or `failed` event",
        },
        503: {"description": "Database or safety check (Jev) unavailable; no turn is saved"},
    },
)
def ask(
    body: AskRequest,
    runner: Annotated[AgentRunner, Depends(get_agent_runner)],
    conversations: Annotated[ConversationStore, Depends(get_conversation_store)],
) -> StreamingResponse:
    """Server-sent events. Waits for the first event so a run that can't start is a plain 503.

    Earlier turns of the conversation are sent to the model; the finished turn is saved
    before `done` is sent.
    """
    try:
        conversation = conversations.open(body.conversation_id or uuid4(), title_for(body.question))
    except (psycopg.Error, PoolTimeout) as exc:
        raise HTTPException(status_code=503, detail="database unavailable") from exc
    items: queue.Queue[StreamItem | None] = queue.Queue()
    items.put(
        ConversationOpened(conversation_id=conversation.conversation_id, title=conversation.title)
    )
    tools = _ToolRecorder(items.put)

    def work() -> None:
        try:
            result, model_names = runner(body.question, tools, prior_turns(conversation))
            response = build_response(result, model_names)
            try:
                conversations.append(
                    conversation.conversation_id, body.question, response, tools.steps()
                )
            except Exception:
                logger.exception("saving turn failed for run %s", response.run_id)
            items.put(RunDone(response=response))
        except (psycopg.Error, PoolTimeout):
            items.put(RunFailed(status=503, detail="database unavailable"))
        except GuardUnavailableError:
            items.put(RunFailed(status=503, detail=GUARD_UNAVAILABLE))
        except Exception as exc:
            items.put(RunFailed(status=500, detail=str(exc) or type(exc).__name__))
        finally:
            items.put(None)

    # agent keeps running if the client disconnects, so the run is still logged
    threading.Thread(target=work, name="ask", daemon=True).start()
    first = items.get()
    second = items.get()
    if isinstance(second, RunFailed) and second.status == 503:
        raise HTTPException(status_code=503, detail=second.detail)
    return StreamingResponse(
        _sse([first, second], items),
        media_type="text/event-stream",
        # no-transform: stops proxies (Next's gzip) buffering the stream
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


def prior_turns(conversation: Conversation) -> list[PriorTurn]:
    return [
        PriorTurn(
            question=turn.question,
            answer=turn.response.answer.text if turn.response.answer else None,
            sql=turn.response.sql,
            result=turn.response.result,
            stop_reason=turn.response.stop_reason,
        )
        for turn in conversation.turns
    ]


class _ToolRecorder:
    """Forwards agent events and keeps the tool steps to save with the turn."""

    def __init__(self, forward: Callable[[StreamItem], None]) -> None:
        self._forward = forward
        self._steps: dict[str, ToolStep] = {}

    def __call__(self, event: AgentEvent) -> None:
        if isinstance(event, ToolStarted | ToolCalled):
            step = self._steps.get(event.id) or ToolStep(id=event.id, name=event.name)
            if isinstance(event, ToolCalled):
                step = step.model_copy(update={"input": event.input})
            self._steps[event.id] = step
        elif isinstance(event, ToolFinished):
            step = self._steps.get(event.id) or ToolStep(id=event.id, name=event.name)
            self._steps[event.id] = step.model_copy(
                update={
                    "is_error": event.is_error,
                    "summary": event.summary,
                    "detail": event.detail,
                    "duration_ms": event.duration_ms,
                }
            )
        self._forward(event)

    def steps(self) -> list[ToolStep]:
        return list(self._steps.values())


def _sse(head: list[StreamItem | None], items: queue.Queue[StreamItem | None]) -> Iterator[str]:
    for item in head:
        if item is None:
            return
        yield _frame(item)
    while True:
        try:
            item = items.get(timeout=HEARTBEAT_SECONDS)
        except queue.Empty:
            yield ": keep-alive\n\n"
            continue
        if item is None:
            return
        yield _frame(item)


def _frame(item: StreamItem) -> str:
    return f"event: {item.type}\ndata: {item.model_dump_json()}\n\n"
