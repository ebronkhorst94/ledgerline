from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from ledgerline.corpus.schema import (
    DatasetSummary,
    EmbeddedChunk,
    IngestPhase,
    IngestRun,
    IngestState,
)


class ChunkStore(Protocol):
    def count(self) -> int: ...

    def embedding_dimension(self) -> int: ...

    def replace_all(self, chunks: Sequence[EmbeddedChunk]) -> int: ...


class IngestRunReader(Protocol):
    def latest(self) -> IngestRun | None: ...

    def last_ready(self) -> IngestRun | None: ...


class IngestRunStore(IngestRunReader, Protocol):
    def start(self, provider: str, model: str) -> UUID: ...

    def update_progress(
        self, run_id: UUID, phase: IngestPhase, processed: int, total: int
    ) -> None: ...

    def finish(
        self,
        run_id: UUID,
        state: IngestState,
        *,
        chunk_count: int | None = None,
        manifest_hash: str | None = None,
        error: str | None = None,
        dataset: DatasetSummary | None = None,
    ) -> None: ...

    def mark_interrupted(self) -> int: ...
