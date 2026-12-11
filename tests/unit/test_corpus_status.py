from datetime import UTC, datetime, timedelta
from uuid import uuid4

from ledgerline.corpus.schema import IngestPhase, IngestRun, IngestState
from ledgerline.corpus.status import STALE_AFTER, derive_status

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
EARLIER = NOW - timedelta(hours=1)


def run(
    state: IngestState,
    phase: IngestPhase | None = None,
    processed: int = 0,
    total: int = 0,
    error: str | None = None,
    updated_at: datetime = NOW,
    finished_at: datetime | None = None,
) -> IngestRun:
    return IngestRun(
        run_id=uuid4(),
        state=state,
        phase=phase,
        processed=processed,
        total=total,
        chunk_count=None,
        embed_provider="local",
        embed_model="bge-small",
        manifest_hash=None,
        error=error,
        started_at=EARLIER,
        updated_at=updated_at,
        finished_at=finished_at,
    )


def test_no_runs_is_pending() -> None:
    s = derive_status(None, None, NOW)
    assert s.state == "pending" and not s.corpus_available


def test_running_reports_phase_and_progress() -> None:
    latest = run(
        IngestState.RUNNING,
        phase=IngestPhase.EMBEDDING,
        processed=40,
        total=106,
        updated_at=NOW,
    )
    s = derive_status(latest, None, NOW)
    assert (s.state, s.phase, s.processed, s.total) == (
        "running",
        IngestPhase.EMBEDDING,
        40,
        106,
    )
    assert s.updated_at == NOW
    assert s.embed_model == "bge-small"


def test_stale_running_is_failed_interrupted() -> None:
    stale = NOW - STALE_AFTER - timedelta(seconds=1)
    s = derive_status(run(IngestState.RUNNING, updated_at=stale), None, NOW)
    assert s.state == "failed" and s.error == "interrupted"


def test_running_at_exactly_threshold_is_still_running() -> None:
    s = derive_status(run(IngestState.RUNNING, updated_at=NOW - STALE_AFTER), None, NOW)
    assert s.state == "running" and s.error is None


def test_succeeded_and_skipped_are_ready() -> None:
    for state in (IngestState.SUCCEEDED, IngestState.SKIPPED):
        latest = run(state, finished_at=EARLIER)
        s = derive_status(latest, latest, NOW)
        assert s.state == "ready"
        assert s.corpus_available
        assert s.last_ready_at == EARLIER


def test_failed_reindex_keeps_corpus_available() -> None:
    ready = run(IngestState.SUCCEEDED, finished_at=EARLIER)
    s = derive_status(run(IngestState.FAILED, error="boom"), ready, NOW)
    assert s.state == "failed" and s.corpus_available and s.last_ready_at == EARLIER
    assert s.error == "boom"


def test_first_run_failed_has_no_corpus() -> None:
    s = derive_status(run(IngestState.FAILED, error="boom"), None, NOW)
    assert s.state == "failed" and not s.corpus_available
    assert s.last_ready_at is None
