from collections.abc import Sequence
from pathlib import Path

import pytest

from ledgerline.corpus.schema import Chunk, EmbeddedChunk, IngestPhase, IngestState
from ledgerline.dbt_metadata.glossary import load_glossary
from ledgerline.dbt_metadata.loader import load_project
from ledgerline.embeddings.base import Vector
from ledgerline.ingest.pipeline import IngestSources, run_ingest
from tests.fakes import FakeEmbedder, InMemoryChunkStore, InMemoryRunStore, NullLock
from tests.unit.conftest import DEFINITIONS_DIR, FIXTURE_DIR


class ShortEmbedder(FakeEmbedder):
    def embed_documents(self, texts: Sequence[str]) -> list[Vector]:
        return super().embed_documents(texts)[:-1]


@pytest.fixture
def sources() -> IngestSources:
    return IngestSources(FIXTURE_DIR, DEFINITIONS_DIR)


@pytest.fixture
def chunks() -> InMemoryChunkStore:
    return InMemoryChunkStore(dimension=8)


@pytest.fixture
def runs() -> InMemoryRunStore:
    return InMemoryRunStore()


def _existing() -> EmbeddedChunk:
    chunk = Chunk(
        chunk_type="definition",
        model_name=None,
        column_name=None,
        content="old",
        manifest_hash="old",
    )
    return EmbeddedChunk(chunk=chunk, embedding=[0.0] * 8)


def _run(
    sources: IngestSources,
    chunks: InMemoryChunkStore,
    runs: InMemoryRunStore,
    embedder: FakeEmbedder | None = None,
    **kwargs: object,
) -> IngestState:
    built = embedder or FakeEmbedder(dimension=8)
    return run_ingest(
        sources=sources,
        embedder_factory=lambda: built,
        provider=built.provider,
        model=built.model_name,
        chunks=chunks,
        runs=runs,
        lock=NullLock(),
        **kwargs,  # type: ignore[arg-type]
    )


def test_populates_empty_corpus(
    sources: IngestSources, chunks: InMemoryChunkStore, runs: InMemoryRunStore
) -> None:
    assert _run(sources, chunks, runs) is IngestState.SUCCEEDED
    run = runs.latest()
    assert run is not None
    assert chunks.count() > 0
    assert run.chunk_count == chunks.count()
    assert run.manifest_hash and run.processed == run.total


def test_skips_when_corpus_populated(
    sources: IngestSources, chunks: InMemoryChunkStore, runs: InMemoryRunStore
) -> None:
    chunks.replace_all([_existing()])
    embedder = FakeEmbedder()
    assert _run(sources, chunks, runs, embedder) is IngestState.SKIPPED
    assert embedder.calls == [] and chunks.count() == 1


def test_force_replaces_populated_corpus(
    sources: IngestSources, chunks: InMemoryChunkStore, runs: InMemoryRunStore
) -> None:
    chunks.replace_all([_existing()])
    assert _run(sources, chunks, runs, force=True) is IngestState.SUCCEEDED
    assert chunks.count() > 1


def test_dimension_mismatch_fails_before_skip_check(
    sources: IngestSources, runs: InMemoryRunStore
) -> None:
    chunks = InMemoryChunkStore(dimension=384)
    chunks.rows = [_existing()]
    assert _run(sources, chunks, runs) is IngestState.FAILED
    run = runs.latest()
    assert run is not None
    assert run.error == "EMBED_DIM is 384 but the model returns 8: run `make reset`"


def test_missing_artifacts_fails_with_hint(
    tmp_path: Path, chunks: InMemoryChunkStore, runs: InMemoryRunStore
) -> None:
    missing = IngestSources(tmp_path, DEFINITIONS_DIR)
    assert _run(missing, chunks, runs) is IngestState.FAILED
    run = runs.latest()
    assert run is not None
    assert run.error == "dbt artifacts not found: run `make seed`"


def test_embedder_failure_keeps_old_corpus(
    sources: IngestSources, chunks: InMemoryChunkStore, runs: InMemoryRunStore
) -> None:
    chunks.replace_all([_existing()])
    embedder = FakeEmbedder(fail_on_call=2)
    assert _run(sources, chunks, runs, embedder, force=True, batch_size=2) is IngestState.FAILED
    assert chunks.count() == 1
    run = runs.latest()
    assert run is not None
    assert run.error == "EmbeddingError: fake embedder failure"


def test_vector_count_mismatch_fails(
    sources: IngestSources, chunks: InMemoryChunkStore, runs: InMemoryRunStore
) -> None:
    assert _run(sources, chunks, runs, ShortEmbedder()) is IngestState.FAILED
    assert chunks.count() == 0


def test_marks_leftover_running_rows_interrupted(
    sources: IngestSources, chunks: InMemoryChunkStore, runs: InMemoryRunStore
) -> None:
    stale = runs.start("fake", "fake")
    _run(sources, chunks, runs)
    assert runs.get(stale).error == "interrupted"


def test_progress_reaches_total_in_batches(
    sources: IngestSources, chunks: InMemoryChunkStore, runs: InMemoryRunStore
) -> None:
    _run(sources, chunks, runs, batch_size=5)
    total = chunks.count()
    assert runs.progress_history[-1] == (IngestPhase.WRITING, total, total)
    embedding = [p for ph, p, _ in runs.progress_history if ph is IngestPhase.EMBEDDING]
    assert embedding == [0, *range(5, total, 5), total]


def test_embedder_construction_failure_records_failed_run(
    sources: IngestSources, chunks: InMemoryChunkStore, runs: InMemoryRunStore
) -> None:
    def factory() -> FakeEmbedder:
        raise RuntimeError("OPENAI_API_KEY is not set")

    state = run_ingest(
        sources=sources,
        embedder_factory=factory,
        provider="openai",
        model="text-embedding-3-small",
        chunks=chunks,
        runs=runs,
        lock=NullLock(),
    )
    run = runs.latest()
    assert state is IngestState.FAILED and run is not None
    assert run.error == "RuntimeError: OPENAI_API_KEY is not set"
    assert run.embed_provider == "openai"


def test_missing_definitions_dir_fails_and_keeps_corpus(
    tmp_path: Path, chunks: InMemoryChunkStore, runs: InMemoryRunStore
) -> None:
    chunks.replace_all([_existing()])
    bad = IngestSources(FIXTURE_DIR, tmp_path / "nope")
    assert _run(bad, chunks, runs, force=True) is IngestState.FAILED
    assert chunks.count() == 1
    run = runs.latest()
    assert run is not None and run.error is not None and "nope" in run.error


def test_zero_chunks_fails_before_replace(
    monkeypatch: pytest.MonkeyPatch,
    sources: IngestSources,
    chunks: InMemoryChunkStore,
    runs: InMemoryRunStore,
) -> None:
    monkeypatch.setattr("ledgerline.ingest.pipeline.chunk_project", lambda *a, **k: [])
    chunks.replace_all([_existing()])
    assert _run(sources, chunks, runs, force=True) is IngestState.FAILED
    assert chunks.count() == 1
    run = runs.latest()
    assert run is not None and run.error == "no chunks produced"


def test_skip_fails_when_model_differs_from_last_ready(
    sources: IngestSources, chunks: InMemoryChunkStore, runs: InMemoryRunStore
) -> None:
    chunks.replace_all([_existing()])
    old = runs.start("fake", "old-model")
    runs.finish(old, IngestState.SUCCEEDED, chunk_count=1)
    assert _run(sources, chunks, runs) is IngestState.FAILED
    run = runs.latest()
    assert run is not None
    assert (
        run.error
        == "corpus was embedded with old-model but EMBED_MODEL is fake: run `make reindex`"
    )


def test_skip_allowed_when_model_matches_last_ready(
    sources: IngestSources, chunks: InMemoryChunkStore, runs: InMemoryRunStore
) -> None:
    chunks.replace_all([_existing()])
    old = runs.start("fake", "fake")
    runs.finish(old, IngestState.SUCCEEDED, chunk_count=1)
    assert _run(sources, chunks, runs) is IngestState.SKIPPED


def test_stored_error_is_first_line_truncated_with_type(
    sources: IngestSources, chunks: InMemoryChunkStore, runs: InMemoryRunStore
) -> None:
    class Noisy(FakeEmbedder):
        def embed_documents(self, texts: Sequence[str]) -> list[Vector]:
            raise RuntimeError("x" * 900 + "\nsecret second line")

    assert _run(sources, chunks, runs, Noisy()) is IngestState.FAILED
    run = runs.latest()
    assert run is not None and run.error is not None
    assert len(run.error) == 500
    assert run.error.startswith("RuntimeError: xxx") and "secret" not in run.error


def test_success_records_dataset_summary(
    sources: IngestSources, chunks: InMemoryChunkStore, runs: InMemoryRunStore
) -> None:
    _run(sources, chunks, runs)
    run = runs.latest()
    assert run is not None
    assert run.project_name == "shop"
    assert run.model_count == len(load_project(FIXTURE_DIR).models)
    assert run.glossary_term_count == len(load_glossary(DEFINITIONS_DIR))


def test_skip_carries_dataset_summary_and_hash_forward(
    sources: IngestSources, chunks: InMemoryChunkStore, runs: InMemoryRunStore
) -> None:
    _run(sources, chunks, runs)
    first = runs.latest()
    assert _run(sources, chunks, runs) is IngestState.SKIPPED
    skipped = runs.latest()
    assert first is not None and skipped is not None and skipped.run_id != first.run_id
    assert skipped.manifest_hash == first.manifest_hash
    assert (skipped.project_name, skipped.model_count, skipped.glossary_term_count) == (
        first.project_name,
        first.model_count,
        first.glossary_term_count,
    )


def test_skip_without_recorded_summary_leaves_it_empty(
    sources: IngestSources, chunks: InMemoryChunkStore, runs: InMemoryRunStore
) -> None:
    chunks.replace_all([_existing()])
    old = runs.start("fake", "fake")
    runs.finish(old, IngestState.SUCCEEDED, chunk_count=1)
    assert _run(sources, chunks, runs) is IngestState.SKIPPED
    run = runs.latest()
    assert run is not None and run.model_count is None and run.project_name is None
