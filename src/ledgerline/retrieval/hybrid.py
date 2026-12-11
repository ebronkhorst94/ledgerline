from collections.abc import Sequence

import psycopg
from pgvector import Vector
from pgvector.psycopg import register_vector

from ledgerline.embeddings.base import Embedder
from ledgerline.retrieval.fusion import RRF_K
from ledgerline.retrieval.rerank import NoopReranker, Reranker
from ledgerline.retrieval.schema import SearchResult

_NOT_EXCLUDED = "(model_name is null or not (model_name like any(%(patterns)s)))"

_SEARCH_SQL = f"""
with vec as (
    select id, row_number() over (order by embedding <=> %(q)s, id) as r
    from rag.chunks
    where {_NOT_EXCLUDED}
    order by embedding <=> %(q)s, id
    limit %(n)s
),
query as (
    select string_agg(quote_literal(lexeme), ' | ')::tsquery as tq
    from unnest(to_tsvector('english', %(text)s))
),
kw as (
    select id, row_number() over (order by ts_rank(tsv, query.tq) desc, id) as r
    from rag.chunks, query
    where tsv @@ query.tq and {_NOT_EXCLUDED}
    order by ts_rank(tsv, query.tq) desc, id
    limit %(n)s
),
fused as (
    select coalesce(vec.id, kw.id) as id,
           vec.r as vector_rank,
           kw.r as keyword_rank,
           coalesce(1.0 / (%(rrf_k)s + vec.r), 0) + coalesce(1.0 / (%(rrf_k)s + kw.r), 0) as score
    from vec full outer join kw on vec.id = kw.id
)
select c.id, c.chunk_type, c.model_name, c.column_name, c.content,
       f.vector_rank, f.keyword_rank, f.score::float8
from fused f
join rag.chunks c using (id)
order by f.score desc, c.id
"""


def staging_patterns(prefixes: Sequence[str]) -> list[str]:
    return [p.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%" for p in prefixes]


class HybridRetriever:
    def __init__(
        self,
        conn: psycopg.Connection,
        embedder: Embedder,
        *,
        reranker: Reranker | None = None,
        candidates: int = 20,
        rrf_k: int = RRF_K,
        exclude_model_prefixes: Sequence[str] = ("stg_",),
    ) -> None:
        self._conn = conn
        self._embedder = embedder
        self._reranker = reranker or NoopReranker()
        self._candidates = candidates
        self._rrf_k = rrf_k
        self._patterns = staging_patterns(exclude_model_prefixes)
        self._vector_registered = False

    def search(self, query: str, k: int = 6) -> list[SearchResult]:
        if k <= 0:
            raise ValueError("k must be positive")
        text = query.strip()
        if not text:
            return []
        if not self._vector_registered:
            register_vector(self._conn)
            self._vector_registered = True
        params = {
            "q": Vector(self._embedder.embed_query(text)),
            "text": text,
            "patterns": self._patterns,
            "n": self._candidates,
            "rrf_k": self._rrf_k,
        }
        rows = self._conn.execute(_SEARCH_SQL, params).fetchall()
        results = [
            SearchResult(
                chunk_id=row[0],
                chunk_type=row[1],
                model_name=row[2],
                column_name=row[3],
                content=row[4],
                vector_rank=row[5],
                keyword_rank=row[6],
                score=row[7],
            )
            for row in rows
        ]
        return self._reranker.rerank(text, results)[:k]
