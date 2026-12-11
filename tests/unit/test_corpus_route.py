from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg_pool import PoolTimeout

from ledgerline.api.app import app
from ledgerline.api.deps import get_clock, get_run_reader
from ledgerline.corpus.ports import IngestRunReader
from ledgerline.corpus.schema import IngestPhase, IngestRun, IngestState

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)


class FakeReader:
    def __init__(self, latest: IngestRun | None, last_ready: IngestRun | None) -> None:
        self._latest = latest
        self._last_ready = last_ready

    def latest(self) -> IngestRun | None:
        return self._latest

    def last_ready(self) -> IngestRun | None:
        return self._last_ready


def raising(exc: Exception) -> Callable[[], Iterator[IngestRunReader]]:
    def dep() -> Iterator[IngestRunReader]:
        raise exc
        yield

    return dep


def running_run() -> IngestRun:
    return IngestRun(
        run_id=uuid4(),
        state=IngestState.RUNNING,
        phase=IngestPhase.EMBEDDING,
        processed=40,
        total=100,
        chunk_count=None,
        embed_provider="fastembed",
        embed_model="BAAI/bge-small-en-v1.5",
        manifest_hash=None,
        error=None,
        started_at=NOW - timedelta(seconds=30),
        updated_at=NOW - timedelta(seconds=5),
        finished_at=None,
    )


@pytest.fixture
def client() -> Iterator[TestClient]:
    app.dependency_overrides[get_clock] = lambda: lambda: NOW
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_status_pending_with_no_runs(client: TestClient) -> None:
    app.dependency_overrides[get_run_reader] = lambda: FakeReader(latest=None, last_ready=None)
    body = client.get("/corpus/status").json()
    assert body["state"] == "pending" and body["corpus_available"] is False


def test_status_running(client: TestClient) -> None:
    app.dependency_overrides[get_run_reader] = lambda: FakeReader(
        latest=running_run(), last_ready=None
    )
    body = client.get("/corpus/status").json()
    assert body["state"] == "running"
    assert body["phase"] == "embedding"
    assert body["processed"] == 40
    assert body["total"] == 100
    assert body["embed_model"] == "BAAI/bge-small-en-v1.5"
    assert body["corpus_available"] is False


def test_database_unavailable_returns_503(client: TestClient) -> None:
    app.dependency_overrides[get_run_reader] = raising(psycopg.OperationalError("down"))
    r = client.get("/corpus/status")
    assert r.status_code == 503
    assert r.json() == {"detail": "corpus unavailable"}


def test_pool_timeout_returns_503(client: TestClient) -> None:
    app.dependency_overrides[get_run_reader] = raising(PoolTimeout("busy"))
    r = client.get("/corpus/status")
    assert r.status_code == 503
    assert r.json() == {"detail": "corpus unavailable"}


def test_other_psycopg_error_returns_503(client: TestClient) -> None:
    app.dependency_overrides[get_run_reader] = raising(psycopg.errors.UndefinedTable("gone"))
    assert client.get("/corpus/status").status_code == 503


def test_openapi_exposes_status_schema(client: TestClient) -> None:
    assert "CorpusStatus" in client.get("/openapi.json").json()["components"]["schemas"]


def ready_run() -> IngestRun:
    return running_run().model_copy(
        update={
            "state": IngestState.SUCCEEDED,
            "chunk_count": 120,
            "manifest_hash": "a1f3c9e0",
            "finished_at": NOW,
            "project_name": "jaffle_shop",
            "model_count": 13,
            "glossary_term_count": 7,
        }
    )


def test_dataset_describes_last_ready_run(client: TestClient) -> None:
    ready = ready_run()
    app.dependency_overrides[get_run_reader] = lambda: FakeReader(
        latest=running_run(), last_ready=ready
    )
    r = client.get("/corpus/dataset")
    assert r.status_code == 200
    assert r.json() == {
        "name": "jaffle_shop",
        "model_count": 13,
        "glossary_term_count": 7,
        "chunk_count": 120,
        "manifest_hash": "a1f3c9e0",
        "indexed_at": NOW.isoformat().replace("+00:00", "Z"),
    }


def test_dataset_404_before_first_ready_run(client: TestClient) -> None:
    app.dependency_overrides[get_run_reader] = lambda: FakeReader(
        latest=running_run(), last_ready=None
    )
    r = client.get("/corpus/dataset")
    assert r.status_code == 404
    assert r.json() == {"detail": "no dataset indexed yet"}


def test_dataset_503_when_database_down(client: TestClient) -> None:
    app.dependency_overrides[get_run_reader] = raising(psycopg.OperationalError("down"))
    assert client.get("/corpus/dataset").status_code == 503
