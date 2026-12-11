from collections.abc import Sequence
from typing import Protocol

from ledgerline.retrieval.schema import SearchResult


class Reranker(Protocol):
    def rerank(self, query: str, results: Sequence[SearchResult]) -> list[SearchResult]: ...


class NoopReranker:
    def rerank(self, query: str, results: Sequence[SearchResult]) -> list[SearchResult]:
        return list(results)
