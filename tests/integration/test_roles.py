import os
from collections.abc import Iterator

import psycopg
import pytest
from psycopg import errors

pytestmark = pytest.mark.integration


@pytest.fixture
def agent_ro() -> Iterator[psycopg.Connection]:
    conn = psycopg.connect(
        host=os.environ.get("POSTGRES_HOST", "localhost"),
        port=int(os.environ.get("POSTGRES_PORT", "5432")),
        dbname=os.environ.get("POSTGRES_DB", "ledgerline"),
        user="agent_ro",
        password=os.environ["AGENT_RO_PASSWORD"],
        autocommit=True,
    )
    yield conn
    conn.close()


def test_agent_ro_can_read_analytics(agent_ro: psycopg.Connection) -> None:
    row = agent_ro.execute("select count(*) from analytics.customers").fetchone()
    assert row is not None
    assert row[0] > 0


@pytest.mark.parametrize(
    ("sql", "expected"),
    [
        (
            "insert into analytics.customers (customer_id) values ('x')",
            errors.ReadOnlySqlTransaction,
        ),
        ("create table analytics.x (id int)", errors.ReadOnlySqlTransaction),
        ("select * from raw.raw_customers", errors.InsufficientPrivilege),
        ("select * from rag.chunks", errors.InsufficientPrivilege),
        ("select * from ops.agent_runs", errors.InsufficientPrivilege),
    ],
)
def test_agent_ro_is_denied(
    agent_ro: psycopg.Connection, sql: str, expected: type[Exception]
) -> None:
    with pytest.raises(expected):
        agent_ro.execute(sql)


def test_agent_ro_write_denied_even_outside_read_only(agent_ro: psycopg.Connection) -> None:
    agent_ro.execute("set default_transaction_read_only = off")
    with pytest.raises(errors.InsufficientPrivilege):
        agent_ro.execute("insert into analytics.customers (customer_id) values ('x')")
    with pytest.raises(errors.InsufficientPrivilege):
        agent_ro.execute("create table analytics.x (id int)")


def test_agent_ro_statement_timeout(agent_ro: psycopg.Connection) -> None:
    with pytest.raises(errors.QueryCanceled):
        agent_ro.execute(
            "select count(*) from analytics.orders a, analytics.orders b, analytics.orders c"
        )


def test_agent_ro_cannot_sleep(agent_ro: psycopg.Connection) -> None:
    with pytest.raises(errors.InsufficientPrivilege):
        agent_ro.execute("select pg_sleep(1)")


@pytest.fixture
def app_rw() -> Iterator[psycopg.Connection]:
    conn = psycopg.connect(
        host=os.environ.get("POSTGRES_HOST", "localhost"),
        port=int(os.environ.get("POSTGRES_PORT", "5432")),
        dbname=os.environ.get("POSTGRES_DB", "ledgerline"),
        user="app_rw",
        password=os.environ["APP_RW_PASSWORD"],
        autocommit=True,
    )
    yield conn
    conn.close()


def test_app_rw_can_read_ingest_runs(app_rw: psycopg.Connection) -> None:
    app_rw.execute("select * from rag.ingest_runs").fetchall()


def test_app_rw_denied_chunks(app_rw: psycopg.Connection) -> None:
    with pytest.raises(errors.InsufficientPrivilege):
        app_rw.execute("select * from rag.chunks")
