from ledgerline.corpus.schema import ChunkType
from ledgerline.retrieval.rerank import NoopReranker
from ledgerline.retrieval.schema import SearchResult


def result(
    chunk_type: ChunkType,
    model_name: str | None = None,
    column_name: str | None = None,
    content: str = "",
    chunk_id: int = 1,
) -> SearchResult:
    return SearchResult(
        chunk_id=chunk_id,
        chunk_type=chunk_type,
        model_name=model_name,
        column_name=column_name,
        content=content,
        vector_rank=1,
        keyword_rank=None,
        score=1 / 61,
    )


def test_model_key() -> None:
    assert result("model", "customers").key == "customers"


def test_column_key() -> None:
    assert (
        result("column", "customers", "lifetime_spend_pretax").key
        == "customers.lifetime_spend_pretax"
    )


def test_definition_key_from_header() -> None:
    chunk = result("definition", content="[definition] revenue (Revenue)\nMoney in.")
    assert chunk.key == "definition:revenue"


def test_definition_key_falls_back_to_id() -> None:
    assert result("definition", content="no header", chunk_id=42).key == "definition:42"


def test_noop_reranker_is_identity() -> None:
    results = [result("model", "orders", chunk_id=2), result("model", "customers", chunk_id=1)]
    assert NoopReranker().rerank("q", results) == results
