import os
from collections.abc import Iterator

import psycopg
import pytest

from ledgerline.config import Settings
from ledgerline.corpus.postgres import PgChunkStore, PgIngestRunStore
from ledgerline.corpus.schema import Chunk, DatasetSummary, EmbeddedChunk, IngestPhase, IngestState
from ledgerline.db import conninfo

pytestmark = pytest.mark.integration

DIM = int(os.environ.get("EMBED_DIM", "384"))


def embedded(name: str, dim: int = DIM) -> EmbeddedChunk:
    chunk = Chunk(
        chunk_type="model",
        model_name=name,
        column_name=None,
        content=f"content {name}",
        manifest_hash="h",
    )
    return EmbeddedChunk(chunk=chunk, embedding=[0.1] * dim)


@pytest.fixture
def conn() -> Iterator[psycopg.Connection]:
    settings = Settings(
        postgres_host=os.environ.get("POSTGRES_HOST", "localhost"),
        postgres_port=int(os.environ.get("POSTGRES_PORT", "5432")),
        postgres_db=os.environ.get("POSTGRES_DB", "ledgerline"),
    )
    c = psycopg.connect(conninfo(settings, "rag_rw"), autocommit=True)
    c.execute("delete from rag.chunks")
    c.execute("delete from rag.ingest_runs")
    yield c
    c.execute("delete from rag.chunks")
    c.execute("delete from rag.ingest_runs")
    c.close()


@pytest.fixture
def chunks(conn: psycopg.Connection) -> PgChunkStore:
    return PgChunkStore(conn)


@pytest.fixture
def runs(conn: psycopg.Connection) -> PgIngestRunStore:
    return PgIngestRunStore(conn)


def test_replace_all_swaps_atomically(chunks: PgChunkStore) -> None:
    chunks.replace_all([embedded("a"), embedded("b")])
    assert chunks.count() == 2
    with pytest.raises(psycopg.Error):
        chunks.replace_all([embedded("c"), embedded("d", dim=DIM + 1)])
    assert chunks.count() == 2


def test_embedding_dimension_reads_column_typmod(chunks: PgChunkStore) -> None:
    assert chunks.embedding_dimension() == DIM


def test_run_lifecycle(runs: PgIngestRunStore) -> None:
    run_id = runs.start("fake", "fake")
    runs.update_progress(run_id, IngestPhase.EMBEDDING, 3, 10)
    latest = runs.latest()
    assert latest and latest.state is IngestState.RUNNING and latest.processed == 3
    assert runs.last_ready() is None
    dataset = DatasetSummary(project_name="shop", model_count=3, glossary_term_count=2)
    runs.finish(run_id, IngestState.SUCCEEDED, chunk_count=10, manifest_hash="h", dataset=dataset)
    ready = runs.last_ready()
    assert ready and ready.run_id == run_id and ready.finished_at is not None
    assert (ready.project_name, ready.model_count, ready.glossary_term_count) == ("shop", 3, 2)


def test_mark_interrupted_fails_running_rows(runs: PgIngestRunStore) -> None:
    runs.start("fake", "fake")
    assert runs.mark_interrupted() == 1
    latest = runs.latest()
    assert latest and latest.state is IngestState.FAILED and latest.error == "interrupted"
