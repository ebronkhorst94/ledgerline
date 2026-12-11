from collections.abc import Sequence
from typing import Any, Protocol
from uuid import UUID

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from ledgerline.conversations.schema import Conversation, ConversationSummary, ToolStep, Turn
from ledgerline.response.schema import AskResponse


class ConversationStore(Protocol):
    def list(self, limit: int) -> list[ConversationSummary]: ...

    def get(self, conversation_id: UUID) -> Conversation | None: ...

    def open(self, conversation_id: UUID, title: str) -> Conversation:
        """Returns the conversation, creating it with `title` when it doesn't exist."""
        ...

    def append(
        self,
        conversation_id: UUID,
        question: str,
        response: AskResponse,
        tools: Sequence[ToolStep],
    ) -> None: ...


_SUMMARY_COLUMNS = "conversation_id, title, created_at, updated_at"


class PgConversationStore:
    """One pooled connection per call, so a store can be used from the /ask worker thread."""

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def list(self, limit: int) -> list[ConversationSummary]:
        with self._pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                f"select {_SUMMARY_COLUMNS} from ops.conversations "
                "order by updated_at desc limit %s",
                (limit,),
            )
            return [ConversationSummary.model_validate(row) for row in cur.fetchall()]

    def get(self, conversation_id: UUID) -> Conversation | None:
        with self._pool.connection() as conn:
            return _load(conn, conversation_id)

    def open(self, conversation_id: UUID, title: str) -> Conversation:
        with self._pool.connection() as conn:
            conn.execute(
                "insert into ops.conversations (conversation_id, title) values (%s, %s) "
                "on conflict (conversation_id) do nothing",
                (conversation_id, title),
            )
            conversation = _load(conn, conversation_id)
        assert conversation is not None
        return conversation

    def append(
        self,
        conversation_id: UUID,
        question: str,
        response: AskResponse,
        tools: Sequence[ToolStep],
    ) -> None:
        with self._pool.connection() as conn, conn.transaction():
            # row lock serialises appends to one conversation
            conn.execute(
                "select 1 from ops.conversations where conversation_id = %s for update",
                (conversation_id,),
            )
            conn.execute(
                """
                insert into ops.conversation_turns
                    (conversation_id, position, run_id, question, response, tools)
                select %s, coalesce(max(position), 0) + 1, %s, %s, %s, %s
                from ops.conversation_turns where conversation_id = %s
                """,
                (
                    conversation_id,
                    response.run_id,
                    question,
                    Jsonb(response.model_dump(mode="json")),
                    Jsonb([t.model_dump(mode="json") for t in tools]),
                    conversation_id,
                ),
            )
            conn.execute(
                "update ops.conversations set updated_at = now() where conversation_id = %s",
                (conversation_id,),
            )


def _load(conn: psycopg.Connection[Any], conversation_id: UUID) -> Conversation | None:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            f"select {_SUMMARY_COLUMNS} from ops.conversations where conversation_id = %s",
            (conversation_id,),
        )
        head = cur.fetchone()
        if head is None:
            return None
        cur.execute(
            "select position, question, response, tools, created_at "
            "from ops.conversation_turns where conversation_id = %s order by position",
            (conversation_id,),
        )
        turns = [Turn.model_validate(row) for row in cur.fetchall()]
    return Conversation.model_validate({**head, "turns": turns})
