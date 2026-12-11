from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest

from ledgerline.config import get_settings
from ledgerline.db import conninfo
from ledgerline.dbt_metadata.loader import load_project
from ledgerline.guardrails.sql_guard import SqlGuard
from ledgerline.tools.base import ToolError
from ledgerline.tools.run_sql import PgSqlExecutor, RunSqlInput, RunSqlTool

pytestmark = pytest.mark.integration
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def conn() -> Iterator[psycopg.Connection]:
    c = psycopg.connect(conninfo(get_settings(), "agent_ro"), autocommit=True)
    yield c
    c.close()


@pytest.fixture
def tool(conn: psycopg.Connection) -> RunSqlTool:
    guard = SqlGuard(load_project(ROOT / get_settings().dbt_target_dir))
    return RunSqlTool(PgSqlExecutor(conn), guard)


@pytest.fixture
def unguarded(conn: psycopg.Connection) -> PgSqlExecutor:
    """The executor without the SQL guard: what Postgres alone allows agent_ro to do."""
    return PgSqlExecutor(conn)


def run(tool: RunSqlTool, sql: str):  # type: ignore[no-untyped-def]
    return tool.run(RunSqlInput(sql=sql))


def test_reads_analytics(tool: RunSqlTool) -> None:
    out = run(tool, "select count(*) from analytics.customers")
    assert out.data["row_count"] == 1
    assert out.data["rows"][0][0] > 0


def test_truncates(tool: RunSqlTool) -> None:
    out = run(tool, "select order_id from analytics.orders")
    assert out.data["row_count"] == 100
    assert out.data["truncated"] is True


def test_statement_timeout(tool: RunSqlTool) -> None:
    with pytest.raises(ToolError, match="statement timeout"):
        run(
            tool,
            "select count(*) from analytics.orders a, analytics.orders b, analytics.orders c",
        )


def test_rag_rejected_by_guard_and_denied_by_db(tool: RunSqlTool, unguarded: PgSqlExecutor) -> None:
    with pytest.raises(ToolError, match="schema_not_allowed"):
        run(tool, "select * from rag.chunks")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        unguarded.execute("select * from rag.chunks", 1)


@pytest.mark.parametrize(
    "sql",
    [
        "select pg_sleep(0.1)",
        "select set_config('statement_timeout', '0', false)",
        "select current_setting('data_directory')",
        "select pg_advisory_lock(1)",
        "select pg_terminate_backend(1)",
        "select lo_creat(-1)",
    ],
)
def test_risky_functions_rejected_by_guard_and_denied_by_db(
    tool: RunSqlTool, unguarded: PgSqlExecutor, sql: str
) -> None:
    with pytest.raises(ToolError, match="function_not_allowed"):
        run(tool, sql)
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        unguarded.execute(sql, 1)


def test_catalogs_rejected_by_guard(tool: RunSqlTool) -> None:
    for sql in ("select rolname from pg_catalog.pg_roles", "select version()"):
        with pytest.raises(ToolError, match="rejected by SQL guard"):
            run(tool, sql)


def test_connection_usable_after_error(tool: RunSqlTool) -> None:
    with pytest.raises(ToolError):
        run(tool, "select nope from analytics.customers")
    assert run(tool, "select 1").data["rows"] == [[1]]


def test_data_modifying_cte_rejected_and_rows_unchanged(tool: RunSqlTool) -> None:
    before = run(tool, "select count(*) from analytics.orders").data["rows"][0][0]
    with pytest.raises(ToolError, match="DELETE"):
        run(tool, "with d as (delete from analytics.orders returning *) select * from d")
    assert run(tool, "select count(*) from analytics.orders").data["rows"][0][0] == before


def test_transaction_stays_read_only(unguarded: PgSqlExecutor) -> None:
    with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
        unguarded.execute(
            "with d as (delete from analytics.orders returning 1) select count(*) from d", 1
        )


def test_typed_count(tool: RunSqlTool) -> None:
    out = run(tool, "select count(*) as n from analytics.customers")
    assert out.result is not None
    assert out.result.columns[0].type == "number"
    assert out.result.display == "single_value"


def test_typed_time_series(tool: RunSqlTool) -> None:
    out = run(
        tool,
        "select ordered_at::date as d, count(*) from analytics.orders "
        "group by 1 order by 1 limit 5",
    )
    assert out.result is not None
    assert out.result.display == "time_series"


@pytest.mark.parametrize(("ms", "shown"), [(7000, "7s"), (2500, "2500ms")])
def test_statement_timeout_overrides_role_default(
    conn: psycopg.Connection, ms: int, shown: str
) -> None:
    _, rows = PgSqlExecutor(conn, statement_timeout_ms=ms).execute("show statement_timeout", 1)
    assert rows == [(shown,)]
