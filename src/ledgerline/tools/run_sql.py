from typing import Any, Protocol

import psycopg
from opentelemetry import trace
from pydantic import BaseModel, ConfigDict

from ledgerline.guardrails.sql_guard import SqlGuard
from ledgerline.response.display import choose_display
from ledgerline.response.schema import Column, QueryResult
from ledgerline.response.values import column_type, display_value
from ledgerline.tools.base import ToolError, ToolOutput

MAX_ROWS = 100
STATEMENT_TIMEOUT_MS = 5000


class SqlExecutor(Protocol):
    def execute(
        self, sql: str, max_rows: int
    ) -> tuple[list[tuple[str, str | None]], list[tuple[Any, ...]]]: ...


class PgSqlExecutor:
    def __init__(
        self, conn: psycopg.Connection, statement_timeout_ms: int = STATEMENT_TIMEOUT_MS
    ) -> None:
        self._conn = conn
        self._statement_timeout_ms = int(statement_timeout_ms)

    def execute(
        self, sql: str, max_rows: int
    ) -> tuple[list[tuple[str, str | None]], list[tuple[Any, ...]]]:
        # Settings are re-applied per call: a SELECT can call set_config() and change the session.
        with self._conn.transaction(), self._conn.cursor() as cur:
            cur.execute("set transaction read only")
            # overrides the agent_ro role default (5s), up or down
            cur.execute(f"set local statement_timeout = {self._statement_timeout_ms}")
            cur.execute(sql)
            types = self._conn.adapters.types
            columns = [
                (d.name, info.name if (info := types.get(d.type_code)) else None)
                for d in cur.description or []
            ]
            return columns, cur.fetchmany(max_rows)


class RunSqlInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sql: str


class RunSqlTool:
    name = "run_sql"
    input_model = RunSqlInput

    def __init__(self, executor: SqlExecutor, guard: SqlGuard, max_rows: int = MAX_ROWS) -> None:
        self._executor = executor
        self._guard = guard
        self._max_rows = max_rows
        self.description = (
            "Run a single read-only SELECT query against the analytics schema and return up to "
            f"{max_rows} rows. Use fully qualified analytics.<model> names for dbt models only; "
            "system catalogs and other schemas are rejected."
        )

    def run(self, args: BaseModel) -> ToolOutput:
        assert isinstance(args, RunSqlInput)
        verdict = self._guard.check(args.sql)
        span = trace.get_current_span()
        span.set_attribute("ledgerline.sql_guard.decision", "allowed" if verdict.ok else "rejected")
        if not verdict.ok:
            span.set_attribute("ledgerline.sql_guard.reason", verdict.message)
            raise ToolError(f"rejected by SQL guard: {verdict.message}")
        try:
            columns, rows = self._executor.execute(args.sql, self._max_rows + 1)
        except psycopg.Error as e:
            raise ToolError(str(e)) from e
        kept = rows[: self._max_rows]
        truncated = len(rows) > self._max_rows
        typed = [Column(name=name, type=column_type(pg)) for name, pg in columns]
        result = QueryResult(
            columns=typed,
            rows=[[display_value(v, c.type) for v, c in zip(r, typed, strict=True)] for r in kept],
            row_count=len(kept),
            truncated=truncated,
            display=choose_display(typed, len(kept), truncated),
        )
        return ToolOutput(
            data={
                "columns": [name for name, _ in columns],
                "rows": [list(r) for r in kept],
                "row_count": len(kept),
                "truncated": truncated,
            },
            executed_sql=args.sql,
            result=result,
        )
