from collections.abc import Iterator

import psycopg
import pytest
from pgvector.psycopg import register_vector

from ledgerline.config import get_settings
from ledgerline.db import conninfo
from ledgerline.embeddings.factory import build_embedder
from ledgerline.tools.search_docs import SearchDocsInput, SearchDocsTool, pg_search

pytestmark = pytest.mark.integration


@pytest.fixture
def rag_rw_conn() -> Iterator[psycopg.Connection]:
    c = psycopg.connect(conninfo(get_settings(), "rag_rw"), autocommit=True)
    register_vector(c)
    yield c
    c.close()


def test_search_finds_customers(rag_rw_conn: psycopg.Connection) -> None:
    s = get_settings()
    tool = SearchDocsTool(pg_search(rag_rw_conn, build_embedder(s), s.embed_model))
    out = tool.run(SearchDocsInput(query="customers"))
    assert "customers" in [r["key"] for r in out.data]
