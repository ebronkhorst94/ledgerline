from datetime import UTC, datetime
from uuid import uuid4

import pytest

from ledgerline.corpus.schema import IngestRun, IngestState
from ledgerline.retrieval.guard import RetrievalError, check_corpus_model


def ready(model: str) -> IngestRun:
    now = datetime.now(UTC)
    return IngestRun(
        run_id=uuid4(),
        state=IngestState.SUCCEEDED,
        phase=None,
        processed=1,
        total=1,
        chunk_count=1,
        embed_provider="fastembed",
        embed_model=model,
        manifest_hash="h",
        error=None,
        started_at=now,
        updated_at=now,
        finished_at=now,
    )


def test_no_ready_run() -> None:
    with pytest.raises(RetrievalError) as exc:
        check_corpus_model(None, "m")
    assert str(exc.value) == "corpus not built: run `make up`"


def test_model_mismatch() -> None:
    with pytest.raises(RetrievalError) as exc:
        check_corpus_model(ready("old"), "new")
    assert str(exc.value) == (
        "corpus was embedded with old but EMBED_MODEL is new: run `make reindex`"
    )


def test_model_match_passes() -> None:
    check_corpus_model(ready("m"), "m")
