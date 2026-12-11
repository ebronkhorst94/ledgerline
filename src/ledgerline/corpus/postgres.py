from collections.abc import Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager
from typing import Any
from uuid import UUID

import psycopg
from pgvector import Vector
from pgvector.psycopg import register_vector
from psycopg.rows import class_row

from ledgerline.corpus.schema import (
    DatasetSummary,
    EmbeddedChunk,
    IngestPhase,
    IngestRun,
    IngestState,
)

INGEST_LOCK_KEY = 7_302_514

_RUN_COLUMNS = (
    "run_id, state, phase, processed, total, chunk_count, embed_provider, embed_model, "
    "manifest_hash, error, started_at, updated_at, finished_at, "
    "project_name, model_count, glossary_term_count"
)


class PgChunkStore:
    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn
        register_vector(conn)

    def count(self) -> int:
        row = self._conn.execute("select count(*) from rag.chunks").fetchone()
        assert row is not None
        return int(row[0])

    def embedding_dimension(self) -> int:
        row = self._conn.execute(
            "select atttypmod from pg_attribute "
            "where attrelid = 'rag.chunks'::regclass and attname = 'embedding'"
        ).fetchone()
        assert row is not None
        return int(row[0])

    def replace_all(self, chunks: Sequence[EmbeddedChunk]) -> int:
        rows = [
            (
                c.chunk.chunk_type,
                c.chunk.model_name,
                c.chunk.column_name,
                c.chunk.content,
                Vector(c.embedding),
                c.chunk.manifest_hash,
            )
            for c in chunks
        ]
        with self._conn.transaction():
            self._conn.execute("delete from rag.chunks")
            with self._conn.cursor() as cur:
                cur.executemany(
                    "insert into rag.chunks "
                    "(chunk_type, model_name, column_name, content, embedding, manifest_hash) "
                    "values (%s, %s, %s, %s, %s, %s)",
                    rows,
                )
        return len(rows)


class PgIngestRunStore:
    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    def _select(self, where: str) -> IngestRun | None:
        with self._conn.cursor(row_factory=class_row(IngestRun)) as cur:
            cur.execute(
                f"select {_RUN_COLUMNS} from rag.ingest_runs {where} "
                "order by started_at desc limit 1"
            )
            return cur.fetchone()

    def latest(self) -> IngestRun | None:
        return self._select("")

    def last_ready(self) -> IngestRun | None:
        return self._select("where state in ('succeeded', 'skipped')")

    def start(self, provider: str, model: str) -> UUID:
        row = self._conn.execute(
            "insert into rag.ingest_runs (state, embed_provider, embed_model) "
            "values ('running', %s, %s) returning run_id",
            (provider, model),
        ).fetchone()
        assert row is not None
        run_id: UUID = row[0]
        return run_id

    def update_progress(self, run_id: UUID, phase: IngestPhase, processed: int, total: int) -> None:
        self._conn.execute(
            "update rag.ingest_runs set phase = %s, processed = %s, total = %s, "
            "updated_at = now() where run_id = %s",
            (phase.value, processed, total, run_id),
        )

    def finish(
        self,
        run_id: UUID,
        state: IngestState,
        *,
        chunk_count: int | None = None,
        manifest_hash: str | None = None,
        error: str | None = None,
        dataset: DatasetSummary | None = None,
    ) -> None:
        self._conn.execute(
            "update rag.ingest_runs set state = %s, chunk_count = %s, manifest_hash = %s, "
            "error = %s, project_name = %s, model_count = %s, glossary_term_count = %s, "
            "updated_at = now(), finished_at = now() where run_id = %s",
            (
                state.value,
                chunk_count,
                manifest_hash,
                error,
                dataset.project_name if dataset else None,
                dataset.model_count if dataset else None,
                dataset.glossary_term_count if dataset else None,
                run_id,
            ),
        )

    def mark_interrupted(self) -> int:
        cur = self._conn.execute(
            "update rag.ingest_runs set state = 'failed', error = 'interrupted', "
            "updated_at = now(), finished_at = now() where state = 'running'"
        )
        return cur.rowcount


@contextmanager
def _advisory_lock(conn: psycopg.Connection[Any]) -> Iterator[None]:
    conn.execute("select pg_advisory_lock(%s)", (INGEST_LOCK_KEY,))
    try:
        yield
    finally:
        conn.execute("select pg_advisory_unlock(%s)", (INGEST_LOCK_KEY,))


def ingest_lock(conn: psycopg.Connection) -> AbstractContextManager[None]:
    return _advisory_lock(conn)
