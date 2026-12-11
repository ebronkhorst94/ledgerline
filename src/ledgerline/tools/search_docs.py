from collections.abc import Callable

import psycopg
from pydantic import BaseModel, ConfigDict, Field, create_model

from ledgerline.corpus.postgres import PgIngestRunStore
from ledgerline.embeddings.base import Embedder
from ledgerline.retrieval import HybridRetriever, RetrievalError, SearchResult
from ledgerline.retrieval.guard import check_corpus_model
from ledgerline.tools.base import ToolError, ToolOutput

Search = Callable[[str, int], list[SearchResult]]
DEFAULT_K = 6
MAX_K = 10
CANDIDATES = 20


class SearchDocsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str
    k: int = Field(DEFAULT_K, ge=1, le=MAX_K, description=f"Number of chunks to return, 1-{MAX_K}.")


def _input_model(default_k: int, max_k: int) -> type[SearchDocsInput]:
    if (default_k, max_k) == (DEFAULT_K, MAX_K):
        return SearchDocsInput
    about = f"Number of chunks to return, 1-{max_k}."
    k = (int, Field(default_k, ge=1, le=max_k, description=about))
    return create_model("SearchDocsInput", __base__=SearchDocsInput, k=k)


class SearchDocsTool:
    name = "search_docs"
    description = (
        "Search the dbt model, column and business-definition documentation. Returns the "
        "best-matching chunks with their keys (model.column or definition:name)."
    )

    def __init__(self, search: Search, default_k: int = DEFAULT_K, max_k: int = MAX_K) -> None:
        self._search = search
        self.input_model = _input_model(default_k, max_k)

    def run(self, args: BaseModel) -> ToolOutput:
        assert isinstance(args, SearchDocsInput)
        try:
            results = self._search(args.query, args.k)
        except RetrievalError as e:
            raise ToolError(str(e)) from e
        return ToolOutput(
            data=[{"key": r.key, "type": r.chunk_type, "content": r.content} for r in results]
        )


def pg_search(
    conn: psycopg.Connection, embedder: Embedder, embed_model: str, candidates: int = CANDIDATES
) -> Search:
    def search(query: str, k: int) -> list[SearchResult]:
        check_corpus_model(PgIngestRunStore(conn).last_ready(), embed_model)
        return HybridRetriever(conn, embedder, candidates=candidates).search(query, k)

    return search
