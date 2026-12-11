import psycopg

from ledgerline.config import get_settings
from ledgerline.corpus.postgres import PgIngestRunStore
from ledgerline.db import conninfo
from ledgerline.embeddings.factory import build_embedder
from ledgerline.retrieval.guard import RetrievalError, check_corpus_model
from ledgerline.retrieval.hybrid import HybridRetriever
from ledgerline.retrieval.schema import SearchResult

__all__ = ["HybridRetriever", "RetrievalError", "SearchResult", "search"]


def search(query: str, k: int = 6) -> list[SearchResult]:
    settings = get_settings()
    with psycopg.connect(conninfo(settings, "rag_rw"), autocommit=True) as conn:
        check_corpus_model(PgIngestRunStore(conn).last_ready(), settings.embed_model)
        return HybridRetriever(
            conn, build_embedder(settings), candidates=settings.retrieval_candidates
        ).search(query, k)
