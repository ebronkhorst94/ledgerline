import logging
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path

from ledgerline.corpus.ports import ChunkStore, IngestRunStore
from ledgerline.corpus.schema import (
    DatasetSummary,
    EmbeddedChunk,
    IngestPhase,
    IngestRun,
    IngestState,
)
from ledgerline.dbt_metadata.glossary import load_glossary
from ledgerline.dbt_metadata.loader import MANIFEST_FILE, ArtifactsNotFoundError, load_project
from ledgerline.embeddings.base import Embedder
from ledgerline.ingest.chunker import chunk_project
from ledgerline.ingest.hashing import compute_manifest_hash
from ledgerline.ingest.progress import RunProgress

logger = logging.getLogger(__name__)

MISSING_ARTIFACTS = "dbt artifacts not found: run `make seed`"


ERROR_MAX_CHARS = 500


class VerbatimIngestError(Exception):
    pass


def _stored_error(exc: Exception) -> str:
    if isinstance(exc, ArtifactsNotFoundError):
        return MISSING_ARTIFACTS
    if isinstance(exc, VerbatimIngestError):
        return str(exc)
    first_line = (str(exc).splitlines() or [""])[0]
    return f"{type(exc).__name__}: {first_line}"[:ERROR_MAX_CHARS]


def _carried_dataset(previous: IngestRun | None) -> DatasetSummary | None:
    if previous is None or previous.model_count is None or previous.glossary_term_count is None:
        return None
    return DatasetSummary(
        project_name=previous.project_name,
        model_count=previous.model_count,
        glossary_term_count=previous.glossary_term_count,
    )


@dataclass(frozen=True)
class IngestSources:
    target_dir: Path
    definitions_dir: Path


def run_ingest(
    *,
    sources: IngestSources,
    embedder_factory: Callable[[], Embedder],
    provider: str,
    model: str,
    chunks: ChunkStore,
    runs: IngestRunStore,
    lock: AbstractContextManager[None],
    force: bool = False,
    batch_size: int = 32,
) -> IngestState:
    with lock:
        runs.mark_interrupted()
        run_id = runs.start(provider, model)
        progress = RunProgress(runs, run_id)
        manifest_hash: str | None = None
        try:
            progress.phase(IngestPhase.LOADING)
            embedder = embedder_factory()
            column_dim = chunks.embedding_dimension()
            if column_dim != embedder.dimension:
                raise VerbatimIngestError(
                    f"EMBED_DIM is {column_dim} but the model returns {embedder.dimension}: "
                    "run `make reset`"
                )
            existing = chunks.count()
            if existing > 0 and not force:
                previous = runs.last_ready()
                if previous is not None and previous.embed_model != model:
                    raise VerbatimIngestError(
                        f"corpus was embedded with {previous.embed_model} but EMBED_MODEL is "
                        f"{model}: run `make reindex`"
                    )
                runs.finish(
                    run_id,
                    IngestState.SKIPPED,
                    chunk_count=existing,
                    manifest_hash=previous.manifest_hash if previous else None,
                    dataset=_carried_dataset(previous),
                )
                return IngestState.SKIPPED

            project = load_project(sources.target_dir)
            glossary = load_glossary(sources.definitions_dir)
            manifest_hash = compute_manifest_hash(
                sources.target_dir / MANIFEST_FILE, [doc.path for doc in glossary]
            )

            progress.phase(IngestPhase.CHUNKING)
            pending = chunk_project(project, glossary, manifest_hash)
            if not pending:
                raise VerbatimIngestError("no chunks produced")

            progress.phase(IngestPhase.EMBEDDING, len(pending))
            embedded: list[EmbeddedChunk] = []
            for start in range(0, len(pending), batch_size):
                batch = pending[start : start + batch_size]
                vectors = embedder.embed_documents([c.content for c in batch])
                if len(vectors) != len(batch):
                    raise ValueError(
                        f"embedder returned {len(vectors)} vectors for {len(batch)} texts"
                    )
                embedded.extend(
                    EmbeddedChunk(chunk=c, embedding=v) for c, v in zip(batch, vectors, strict=True)
                )
                progress.advance(len(batch))

            progress.phase(IngestPhase.WRITING, len(embedded))
            written = chunks.replace_all(embedded)
            progress.advance(len(embedded))
            runs.finish(
                run_id,
                IngestState.SUCCEEDED,
                chunk_count=written,
                manifest_hash=manifest_hash,
                dataset=DatasetSummary(
                    project_name=project.project_name,
                    model_count=len(project.models),
                    glossary_term_count=len(glossary),
                ),
            )
            return IngestState.SUCCEEDED
        except Exception as exc:
            logger.exception("ingest failed")
            runs.finish(
                run_id, IngestState.FAILED, manifest_hash=manifest_hash, error=_stored_error(exc)
            )
            return IngestState.FAILED
