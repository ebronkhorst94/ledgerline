import pytest

from ledgerline.retrieval.hybrid import HybridRetriever, staging_patterns
from tests.fakes import FakeEmbedder


class UnusedConnection:
    def __getattr__(self, name: str) -> object:
        raise AssertionError(f"connection used: {name}")


def retriever(embedder: FakeEmbedder) -> HybridRetriever:
    return HybridRetriever(UnusedConnection(), embedder)  # type: ignore[arg-type]


def test_blank_query_skips_embedding_and_db() -> None:
    embedder = FakeEmbedder()
    assert retriever(embedder).search("   ") == []
    assert embedder.calls == []


@pytest.mark.parametrize("k", [0, -1])
def test_non_positive_k_raises(k: int) -> None:
    with pytest.raises(ValueError, match="k must be positive"):
        retriever(FakeEmbedder()).search("orders", k=k)


def test_staging_patterns_escape_like_wildcards() -> None:
    assert staging_patterns(["stg_"]) == ["stg\\_%"]
    assert staging_patterns(["a%b"]) == ["a\\%b%"]
