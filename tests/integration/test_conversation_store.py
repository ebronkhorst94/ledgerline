from collections.abc import Iterator
from uuid import uuid4

import pytest
from psycopg_pool import ConnectionPool

from ledgerline.config import get_settings
from ledgerline.conversations.schema import ToolStep
from ledgerline.conversations.store import PgConversationStore
from ledgerline.db import conninfo
from ledgerline.response.export import examples

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("clean_conversations")]


@pytest.fixture
def store() -> Iterator[PgConversationStore]:
    with ConnectionPool(conninfo(get_settings(), "app_rw"), min_size=1, max_size=2) as pool:
        yield PgConversationStore(pool)


def test_open_is_idempotent_and_keeps_first_title(store: PgConversationStore) -> None:
    conversation_id = uuid4()
    first = store.open(conversation_id, "First title")
    again = store.open(conversation_id, "Other title")
    assert first.title == again.title == "First title"
    assert again.turns == []


def test_append_numbers_turns_and_round_trips(store: PgConversationStore) -> None:
    conversation_id = uuid4()
    store.open(conversation_id, "Top customers")
    answered, unanswered, _ = examples()
    tool = ToolStep(
        id="t1", name="run_sql", input={"sql": "select 1"}, summary="1 row", detail="{}"
    )
    store.append(conversation_id, "Top customers?", answered, [tool])
    store.append(conversation_id, "And by month?", unanswered, [])

    conversation = store.get(conversation_id)
    assert conversation is not None
    assert [(t.position, t.question) for t in conversation.turns] == [
        (1, "Top customers?"),
        (2, "And by month?"),
    ]
    assert conversation.turns[0].response == answered
    assert conversation.turns[0].tools == [tool]
    assert conversation.updated_at > conversation.created_at


def test_list_orders_by_latest_activity(store: PgConversationStore) -> None:
    older, newer = uuid4(), uuid4()
    store.open(older, "older")
    store.open(newer, "newer")
    store.append(older, "q", examples()[0], [])
    ids = [c.conversation_id for c in store.list(200)]
    assert ids.index(older) < ids.index(newer)


def test_get_unknown_is_none(store: PgConversationStore) -> None:
    assert store.get(uuid4()) is None
