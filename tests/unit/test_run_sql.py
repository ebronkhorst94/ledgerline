import json
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import pytest

from ledgerline.dbt_metadata.models import ColumnDoc, DbtProject, ModelDoc
from ledgerline.guardrails.sql_guard import SqlGuard
from ledgerline.response.schema import Column, QueryResult
from ledgerline.tools.base import ToolError, to_json
from ledgerline.tools.run_sql import RunSqlInput, RunSqlTool

GUARD = SqlGuard(
    DbtProject(
        models=(
            ModelDoc(
                unique_id="model.jaffle_shop.customers",
                name="customers",
                description="",
                materialized="table",
                upstream=(),
                downstream=(),
                columns=(ColumnDoc(name="customer_id", data_type="int", description="", tests=()),),
            ),
        )
    )
)


class RecordingExecutor:
    def __init__(
        self,
        rows: list[tuple[Any, ...]] | None = None,
        columns: list[tuple[str, str | None]] | None = None,
    ) -> None:
        self.calls: list[tuple[str, int]] = []
        self.rows = rows if rows is not None else [(1,)]
        self.columns = columns if columns is not None else [("c", "int4")]

    def execute(
        self, sql: str, max_rows: int
    ) -> tuple[list[tuple[str, str | None]], list[tuple[Any, ...]]]:
        self.calls.append((sql, max_rows))
        return self.columns, self.rows


@pytest.mark.parametrize(
    "sql",
    [
        "delete from analytics.orders",
        "drop table analytics.orders",
        "select 1; select 2",
        "insert into analytics.x select 1",
        "",
        "not sql at all (((",
        "select * into analytics.x from analytics.orders",
        "with d as (delete from analytics.orders returning *) select * from d",
        "with i as (insert into analytics.x values (1) returning *) select * from i",
    ],
)
def test_rejected_before_db(sql: str) -> None:
    ex = RecordingExecutor()
    with pytest.raises(ToolError):
        RunSqlTool(ex, GUARD).run(RunSqlInput(sql=sql))
    assert ex.calls == []


@pytest.mark.parametrize(
    "sql",
    [
        "select count(*) from analytics.customers",
        "with c as (select 1 as n) select n from c",
        "select 1 union select 2",
        "SELECT 1;",
        "-- count\nselect 1",
    ],
)
def test_accepted(sql: str) -> None:
    assert GUARD.check(sql).ok


def test_truncates_at_100() -> None:
    ex = RecordingExecutor(rows=[(i,) for i in range(101)])
    out = RunSqlTool(ex, GUARD).run(RunSqlInput(sql="select 1"))
    assert out.data["row_count"] == 100
    assert len(out.data["rows"]) == 100
    assert out.data["truncated"] is True
    assert out.executed_sql == "select 1"
    assert ex.calls == [("select 1", 101)]


def test_not_truncated_under_limit() -> None:
    out = RunSqlTool(RecordingExecutor(), GUARD).run(RunSqlInput(sql="select 1"))
    assert out.data == {"columns": ["c"], "rows": [[1]], "row_count": 1, "truncated": False}


def test_json_safe_values() -> None:
    row = (Decimal("1.50"), date(2025, 8, 1), datetime(2025, 8, 1, 9), None)
    columns: list[tuple[str, str | None]] = [
        ("a", "numeric"),
        ("b", "date"),
        ("c", "timestamp"),
        ("d", "text"),
    ]
    out = RunSqlTool(RecordingExecutor(rows=[row], columns=columns), GUARD).run(
        RunSqlInput(sql="select 1")
    )
    assert json.loads(to_json(out.data))["rows"][0] == [
        "1.50",
        "2025-08-01",
        "2025-08-01T09:00:00",
        None,
    ]


def test_typed_result_single_value() -> None:
    ex = RecordingExecutor(rows=[(935,)], columns=[("n", "int8")])
    out = RunSqlTool(ex, GUARD).run(RunSqlInput(sql="select 1"))
    assert out.result == QueryResult(
        columns=[Column(name="n", type="number")],
        rows=[[935]],
        row_count=1,
        truncated=False,
        display="single_value",
    )


def test_null_numeric_row_still_displays() -> None:
    ex = RecordingExecutor(rows=[(None,)], columns=[("n", "numeric")])
    out = RunSqlTool(ex, GUARD).run(RunSqlInput(sql="select 1"))
    assert out.result is not None
    assert out.result.rows == [[None]]
    assert out.result.display == "single_value"


def test_typed_result_values_and_truncation() -> None:
    ex = RecordingExecutor(
        rows=[(date(2025, 8, 1), Decimal("1.50")) for _ in range(101)],
        columns=[("d", "date"), ("v", "numeric")],
    )
    out = RunSqlTool(ex, GUARD).run(RunSqlInput(sql="select 1"))
    assert out.result is not None
    assert out.result.rows[0] == ["2025-08-01", 1.5]
    assert out.result.row_count == 100
    assert out.result.truncated is True
    assert out.result.display == "table"
    assert out.data["columns"] == ["d", "v"]
