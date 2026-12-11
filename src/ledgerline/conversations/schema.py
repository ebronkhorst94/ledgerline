from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel

from ledgerline.response.schema import AskResponse

TITLE_LIMIT = 80


class ToolStep(BaseModel):
    """One tool call as the chat showed it, kept so a reloaded thread looks the same."""

    id: str
    name: str
    input: dict[str, Any] | None = None
    is_error: bool = False
    summary: str | None = None
    detail: str | None = None
    duration_ms: int | None = None


class Turn(BaseModel):
    position: int
    question: str
    response: AskResponse
    tools: list[ToolStep]
    created_at: datetime


class ConversationSummary(BaseModel):
    conversation_id: UUID
    title: str
    created_at: datetime
    updated_at: datetime


class Conversation(ConversationSummary):
    turns: list[Turn]


def title_for(question: str) -> str:
    line = question.strip().split("\n", 1)[0].strip()
    return line if len(line) <= TITLE_LIMIT else line[: TITLE_LIMIT - 1].rstrip() + "…"
