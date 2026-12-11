from datetime import datetime, timedelta
from typing import Literal

from pydantic import BaseModel

from ledgerline.corpus.schema import IngestPhase, IngestRun, IngestState

CorpusState = Literal["pending", "running", "ready", "failed"]

STALE_AFTER = timedelta(minutes=2)


class CorpusStatus(BaseModel):
    state: CorpusState
    phase: IngestPhase | None
    processed: int
    total: int
    error: str | None
    embed_model: str | None
    updated_at: datetime | None
    corpus_available: bool
    last_ready_at: datetime | None


def derive_status(
    latest: IngestRun | None, last_ready: IngestRun | None, now: datetime
) -> CorpusStatus:
    corpus_available = last_ready is not None
    last_ready_at = last_ready.finished_at if last_ready else None
    if latest is None:
        return CorpusStatus(
            state="pending",
            phase=None,
            processed=0,
            total=0,
            error=None,
            embed_model=None,
            updated_at=None,
            corpus_available=corpus_available,
            last_ready_at=last_ready_at,
        )

    state: CorpusState
    error = latest.error
    if latest.state is IngestState.RUNNING:
        if now - latest.updated_at > STALE_AFTER:
            state, error = "failed", "interrupted"
        else:
            state = "running"
    elif latest.state is IngestState.FAILED:
        state = "failed"
    else:
        state = "ready"

    return CorpusStatus(
        state=state,
        phase=latest.phase,
        processed=latest.processed,
        total=latest.total,
        error=error,
        embed_model=latest.embed_model,
        updated_at=latest.updated_at,
        corpus_available=corpus_available,
        last_ready_at=last_ready_at,
    )
