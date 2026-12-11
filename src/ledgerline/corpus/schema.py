from datetime import datetime
from enum import StrEnum
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

ChunkType = Literal["model", "column", "definition"]


class Chunk(BaseModel):
    model_config = ConfigDict(frozen=True)

    chunk_type: ChunkType
    model_name: str | None
    column_name: str | None
    content: str
    manifest_hash: str


class EmbeddedChunk(BaseModel):
    model_config = ConfigDict(frozen=True)

    chunk: Chunk
    embedding: list[float]


class DatasetSummary(BaseModel):
    model_config = ConfigDict(frozen=True)

    project_name: str | None
    model_count: int
    glossary_term_count: int


class IngestState(StrEnum):
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    SKIPPED = "skipped"
    FAILED = "failed"


class IngestPhase(StrEnum):
    LOADING = "loading"
    CHUNKING = "chunking"
    EMBEDDING = "embedding"
    WRITING = "writing"


class IngestRun(BaseModel):
    model_config = ConfigDict(frozen=True)

    run_id: UUID
    state: IngestState
    phase: IngestPhase | None
    processed: int
    total: int
    chunk_count: int | None
    embed_provider: str
    embed_model: str
    manifest_hash: str | None
    error: str | None
    started_at: datetime
    updated_at: datetime
    finished_at: datetime | None
    project_name: str | None = None
    model_count: int | None = None
    glossary_term_count: int | None = None
