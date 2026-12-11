from collections.abc import Collection

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

ANALYTICS_SCHEMA = "analytics"


def models_queried(sql: str | None, model_names: Collection[str]) -> list[str]:
    if not sql:
        return []
    try:
        tree = sqlglot.parse_one(sql, dialect="postgres")
    except SqlglotError:
        return []
    ctes = {cte.alias_or_name for cte in tree.find_all(exp.CTE)}
    found: set[str] = set()
    for table in tree.find_all(exp.Table):
        if table.name not in model_names:
            continue
        if table.db and table.db != ANALYTICS_SCHEMA:
            continue
        if not table.db and table.name in ctes:
            continue
        found.add(table.name)
    return sorted(found)
