from collections.abc import Iterator

import psycopg
import pytest

from ledgerline.config import get_settings
from ledgerline.db import conninfo


@pytest.fixture
def clean_conversations() -> Iterator[None]:
    """Deletes conversations a test creates, so they never reach the app's sidebar."""
    with psycopg.connect(conninfo(get_settings(), "app_rw"), autocommit=True) as conn:
        before = {row[0] for row in conn.execute("select conversation_id from ops.conversations")}
        yield
        created = [
            row[0]
            for row in conn.execute("select conversation_id from ops.conversations")
            if row[0] not in before
        ]
        conn.execute("delete from ops.conversations where conversation_id = any(%s)", (created,))
