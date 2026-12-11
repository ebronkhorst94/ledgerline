import subprocess
import sys
from collections.abc import Iterator

import psycopg
import pytest
from pgvector import Vector
from pgvector.psycopg import register_vector

from ledgerline.config import get_settings
from ledgerline.db import conninfo
from ledgerline.embeddings.base import Embedder
from ledgerline.embeddings.factory import build_embedder
from ledgerline.retrieval.fusion import rrf
from ledgerline.retrieval.hybrid import HybridRetriever

pytestmark = pytest.mark.integration

STG = "model_name is null or model_name not like 'stg\\_%%'"


@pytest.fixture(scope="module", autouse=True)
def corpus() -> None:
    subprocess.run([sys.executable, "-m", "ledgerline.ingest"], check=True, timeout=600)


@pytest.fixture(scope="module")
def embedder() -> Embedder:
    return build_embedder(get_settings())


@pytest.fixture
def conn() -> Iterator[psycopg.Connection]:
    c = psycopg.connect(conninfo(get_settings(), "rag_rw"), autocommit=True)
    register_vector(c)
    yield c
    c.close()


@pytest.fixture
def retriever(conn: psycopg.Connection, embedder: Embedder) -> HybridRetriever:
    return HybridRetriever(conn, embedder)


def side_lists(conn: psycopg.Connection, embedder: Embedder, query: str) -> list[list[int]]:
    q = Vector(embedder.embed_query(query))
    vec = conn.execute(
        f"select id from rag.chunks where {STG} order by embedding <=> %s, id limit 20", (q,)
    ).fetchall()
    kw = conn.execute(
        "with q as (select string_agg(quote_literal(lexeme), ' | ')::tsquery as tq "
        "from unnest(to_tsvector('english', %s))) "
        f"select id from rag.chunks, q where tsv @@ q.tq and ({STG}) "
        "order by ts_rank(tsv, q.tq) desc, id limit 20",
        (query,),
    ).fetchall()
    return [[r[0] for r in vec], [r[0] for r in kw]]


def keys(retriever: HybridRetriever, query: str, k: int = 6) -> list[str]:
    return [r.key for r in retriever.search(query, k)]


def test_product_type_in_top_3(retriever: HybridRetriever) -> None:
    got = keys(retriever, "product type")
    assert "products.product_type" in got[:3], got


def test_exact_identifier_first(retriever: HybridRetriever) -> None:
    got = keys(retriever, "lifetime_spend_pretax")
    assert got[0] == "customers.lifetime_spend_pretax", got


def test_paraphrase_finds_revenue(retriever: HybridRetriever) -> None:
    got = keys(retriever, "how much money did we make")
    assert {"definition:revenue", "order_items.product_price"} & set(got), got


@pytest.mark.parametrize(
    "query", ["product type", "order total", "customer", "supply cost", "store location"]
)
def test_no_staging_results(retriever: HybridRetriever, query: str) -> None:
    assert not [k for k in keys(retriever, query, 40) if k.startswith("stg_")]


@pytest.mark.parametrize("query", ["product type", "how much money did we make"])
def test_sql_fusion_matches_rrf(
    retriever: HybridRetriever, conn: psycopg.Connection, embedder: Embedder, query: str
) -> None:
    expected = rrf(side_lists(conn, embedder, query))
    got = retriever.search(query, k=40)
    assert [r.chunk_id for r in got] == [i for i, _ in expected]
    assert [r.score for r in got] == pytest.approx([s for _, s in expected])


def test_rank_is_null_iff_absent_from_side(
    retriever: HybridRetriever, conn: psycopg.Connection, embedder: Embedder
) -> None:
    vec, kw = side_lists(conn, embedder, "order total")
    for r in retriever.search("order total", k=40):
        assert (r.vector_rank is None) == (r.chunk_id not in vec)
        assert (r.keyword_rank is None) == (r.chunk_id not in kw)
        if r.vector_rank is not None:
            assert vec[r.vector_rank - 1] == r.chunk_id
        if r.keyword_rank is not None:
            assert kw[r.keyword_rank - 1] == r.chunk_id


@pytest.mark.parametrize("query", ["the of and", '"order total" -supplies', "revenue OR profit"])
def test_operator_and_stopword_queries_do_not_error(retriever: HybridRetriever, query: str) -> None:
    assert retriever.search(query)


def test_k_larger_than_pool_returns_pool(retriever: HybridRetriever) -> None:
    assert 6 < len(retriever.search("orders", k=500)) <= 40


def test_empty_corpus_returns_empty(embedder: Embedder) -> None:
    with psycopg.connect(conninfo(get_settings(), "rag_rw")) as c:
        c.execute("delete from rag.chunks")
        assert HybridRetriever(c, embedder).search("orders") == []
        c.rollback()
