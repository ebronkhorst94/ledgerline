"""Allowlist check on agent SQL before it reaches Postgres.

Anything not listed is rejected: tables must be documented dbt models in `analytics`, columns
must exist on them, and only reviewed functions and cast types may be used.
"""

from typing import Literal

import sqlglot
from opentelemetry import metrics
from pydantic import BaseModel
from sqlglot import exp
from sqlglot.errors import OptimizeError, SqlglotError
from sqlglot.optimizer.qualify import qualify

from ledgerline.dbt_metadata.models import DbtProject

SCHEMA = "analytics"

Reason = Literal[
    "parse_error",
    "multiple_statements",
    "not_select",
    "write_in_query",
    "schema_not_allowed",
    "table_not_allowed",
    "column_not_allowed",
    "function_not_allowed",
    "cast_not_allowed",
]

_WRITE_NODES = (
    exp.Insert,
    exp.Update,
    exp.Delete,
    exp.Merge,
    exp.Into,
    exp.Create,
    exp.Drop,
    exp.Alter,
)

# sqlglot class names, grouped; names missing from this sqlglot version are skipped (rejected).
_ALLOWED_FUNCTIONS = {
    name
    for group in (
        # logic and conditionals (sqlglot models these as functions)
        "And Or Xor Case If Coalesce Nullif Greatest Least Cast TryCast",
        # aggregates
        "Count CountIf Sum Avg Min Max Stddev StddevPop StddevSamp Variance VariancePop "
        "ArrayAgg GroupConcat PercentileCont PercentileDisc Median LogicalAnd LogicalOr "
        "Corr CovarPop CovarSamp",
        # window
        "RowNumber Rank DenseRank PercentRank CumeDist Ntile Lag Lead FirstValue LastValue "
        "NthValue",
        # date and time
        "TimestampTrunc DateTrunc TimeTrunc Extract CurrentDate CurrentTimestamp CurrentTime "
        "DateAdd DateSub DateDiff TimestampAdd TimestampSub TimestampDiff TsOrDsAdd TsOrDsDiff "
        "TsOrDsToDate ToChar TimeToStr StrToTime StrToDate Date DateFromParts MakeInterval "
        "GenerateDateArray DayOfWeek DayOfMonth DayOfYear WeekOfYear Month Quarter Year "
        "UnixToTime TimeToUnix LastDay",
        # maths
        "Round Abs Ceil Floor Sqrt Cbrt Pow Exp Ln Log Sign SafeDivide Trunc",
        # strings
        "Lower Upper Length Substring Trim Concat ConcatWs Left Right Initcap StrPosition "
        "Replace RegexpLike RegexpReplace RegexpExtract RegexpILike Split SplitPart Pad Repeat "
        "Reverse MD5",
        # misc
        "ToNumber Array ArraySize Unnest",
    )
    for name in group.split()
}
_ALLOWED_FUNC_TYPES = tuple(
    t for name in sorted(_ALLOWED_FUNCTIONS) if isinstance(t := getattr(exp, name, None), type)
)
# Postgres functions sqlglot leaves unparsed (exp.Anonymous), by lowercase name.
_ALLOWED_ANONYMOUS = {"date_part", "to_date", "to_timestamp", "age", "justify_interval"}

_ALLOWED_CAST_TYPES = {
    exp.DataType.Type.BOOLEAN,
    exp.DataType.Type.SMALLINT,
    exp.DataType.Type.INT,
    exp.DataType.Type.BIGINT,
    exp.DataType.Type.DECIMAL,
    exp.DataType.Type.FLOAT,
    exp.DataType.Type.DOUBLE,
    exp.DataType.Type.MONEY,
    exp.DataType.Type.TEXT,
    exp.DataType.Type.VARCHAR,
    exp.DataType.Type.CHAR,
    exp.DataType.Type.DATE,
    exp.DataType.Type.TIME,
    exp.DataType.Type.TIMESTAMP,
    exp.DataType.Type.TIMESTAMPTZ,
    exp.DataType.Type.INTERVAL,
    exp.DataType.Type.UUID,
}

_rejections = metrics.get_meter("ledgerline.guardrails").create_counter(
    "ledgerline.sql_guard.rejections", unit="1", description="Agent SQL rejected, by reason"
)


class GuardResult(BaseModel):
    ok: bool
    reason: Reason | None = None
    detail: str | None = None

    @property
    def message(self) -> str:
        return f"{self.reason}: {self.detail}" if self.detail else str(self.reason)


_OK = GuardResult(ok=True)


def _reject(reason: Reason, detail: str) -> GuardResult:
    _rejections.add(1, {"reason": reason})
    return GuardResult(ok=False, reason=reason, detail=detail)


class SqlGuard:
    def __init__(self, project: DbtProject) -> None:
        self._models = {m.name.lower() for m in project.models}
        self._schema: dict[str, object] = {
            SCHEMA: {
                m.name: {c.name: c.data_type or "text" for c in m.columns} for m in project.models
            }
        }

    def check(self, sql: str) -> GuardResult:
        try:
            statements = [s for s in sqlglot.parse(sql, dialect="postgres") if s is not None]
        except SqlglotError as e:
            return _reject("parse_error", str(e).splitlines()[0])
        if len(statements) != 1:
            return _reject("multiple_statements", "exactly one SQL statement is required")
        query: exp.Expr = statements[0]
        if not isinstance(query, exp.Query):
            return _reject("not_select", "only a single SELECT query is allowed")
        if (banned := query.find(*_WRITE_NODES)) is not None:
            return _reject("write_in_query", f"{type(banned).__name__.upper()} is not allowed")
        for check in (self._tables, self._functions, self._casts, self._columns):
            result = check(query)
            if not result.ok:
                return result
        return _OK

    def _tables(self, query: exp.Expr) -> GuardResult:
        ctes = {cte.alias_or_name.lower() for cte in query.find_all(exp.CTE)}
        for table in query.find_all(exp.Table):
            if not isinstance(table.this, exp.Identifier):
                return _reject("table_not_allowed", f"{table.sql('postgres')} is not a table")
            name, db = table.name.lower(), table.db.lower()
            if table.catalog:
                return _reject("schema_not_allowed", f"{table.sql('postgres')}: no catalog names")
            if not db and name in ctes:
                continue
            if not db:
                return _reject(
                    "table_not_allowed", f"{table.name}: use analytics.<model> for every table"
                )
            if db != SCHEMA:
                return _reject(
                    "schema_not_allowed",
                    f"{table.db}: only analytics is allowed; use get_model_schema or search_docs "
                    "to find models and columns",
                )
            if name not in self._models:
                return _reject("table_not_allowed", f"analytics.{table.name} is not a dbt model")
        return _OK

    @staticmethod
    def _functions(query: exp.Expr) -> GuardResult:
        for func in query.find_all(exp.Func):
            if isinstance(func, exp.Anonymous):
                if func.name.lower() not in _ALLOWED_ANONYMOUS:
                    return _reject("function_not_allowed", f"{func.name}() is not allowed")
            elif not isinstance(func, _ALLOWED_FUNC_TYPES):
                return _reject("function_not_allowed", f"{func.sql_name()} is not allowed")
        return _OK

    @staticmethod
    def _casts(query: exp.Expr) -> GuardResult:
        for cast in query.find_all(exp.Cast):
            target = cast.to
            if target.this not in _ALLOWED_CAST_TYPES:
                return _reject("cast_not_allowed", f"cast to {target.sql('postgres')}")
        return _OK

    def _columns(self, query: exp.Expr) -> GuardResult:
        try:
            qualify(
                query.copy(),
                schema=self._schema,
                dialect="postgres",
                validate_qualify_columns=True,
                identify=False,
            )
        except (OptimizeError, SqlglotError) as e:
            return _reject("column_not_allowed", str(e).splitlines()[0])
        return _OK
