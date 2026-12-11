import sqlglot
from sqlglot.errors import SqlglotError

from ledgerline.response.schema import QueryResult


def _normalise(sql: str) -> str:
    return sqlglot.parse_one(sql, dialect="postgres").sql(dialect="postgres")


def sql_matches(claimed: str | None, executed: str | None) -> bool | None:
    if claimed is None or executed is None:
        return None
    try:
        return _normalise(claimed) == _normalise(executed)
    except SqlglotError:
        return False


def choose_query(
    queries: list[tuple[str, QueryResult]], claimed_sql: str | None
) -> tuple[str, QueryResult] | None:
    for entry in reversed(queries):
        if sql_matches(claimed_sql, entry[0]) is True:
            return entry
    return queries[-1] if queries else None
