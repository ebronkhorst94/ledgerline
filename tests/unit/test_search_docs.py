import pytest
from pydantic import ValidationError

from ledgerline.retrieval import RetrievalError, SearchResult
from ledgerline.tools.base import ToolError
from ledgerline.tools.search_docs import SearchDocsInput, SearchDocsTool


def result(
    chunk_id: int, model: str, column: str | None, content: str, ctype: str = "column"
) -> SearchResult:
    return SearchResult(
        chunk_id=chunk_id,
        chunk_type=ctype,  # type: ignore[arg-type]
        model_name=model,
        column_name=column,
        content=content,
        vector_rank=1,
        keyword_rank=None,
        score=0.5,
    )


def test_shape() -> None:
    calls: list[tuple[str, int]] = []
    rows = [
        result(1, "orders", "order_total", "Total of the order"),
        result(2, "orders", None, "Orders model", "model"),
    ]

    def fake(query: str, k: int) -> list[SearchResult]:
        calls.append((query, k))
        return rows

    out = SearchDocsTool(fake).run(SearchDocsInput(query="order total"))
    assert calls == [("order total", 6)]
    assert out.data == [
        {"key": "orders.order_total", "type": "column", "content": "Total of the order"},
        {"key": "orders", "type": "model", "content": "Orders model"},
    ]


def test_retrieval_error_becomes_tool_error() -> None:
    def fake(query: str, k: int) -> list[SearchResult]:
        raise RetrievalError("corpus not built")

    with pytest.raises(ToolError, match="corpus not built"):
        SearchDocsTool(fake).run(SearchDocsInput(query="x"))


def test_k_bounds() -> None:
    with pytest.raises(ValidationError):
        SearchDocsInput(query="x", k=11)
    with pytest.raises(ValidationError):
        SearchDocsInput(query="x", k=0)
