from datetime import datetime

from pydantic import BaseModel

from ledgerline.corpus.schema import IngestRun


class IndexedDataset(BaseModel):
    name: str | None
    model_count: int | None
    glossary_term_count: int | None
    chunk_count: int | None
    manifest_hash: str | None
    indexed_at: datetime | None


def describe_dataset(last_ready: IngestRun) -> IndexedDataset:
    return IndexedDataset(
        name=last_ready.project_name,
        model_count=last_ready.model_count,
        glossary_term_count=last_ready.glossary_term_count,
        chunk_count=last_ready.chunk_count,
        manifest_hash=last_ready.manifest_hash,
        indexed_at=last_ready.finished_at,
    )
