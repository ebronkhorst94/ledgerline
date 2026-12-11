import math
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from ledgerline.response.schema import ColumnType

_TYPES: dict[str, ColumnType] = {
    **dict.fromkeys(("int2", "int4", "int8", "numeric", "float4", "float8", "oid"), "number"),
    **dict.fromkeys(("text", "varchar", "bpchar", "name", "uuid"), "text"),
    "date": "date",
    "timestamp": "timestamp",
    "timestamptz": "timestamp",
    "bool": "boolean",
}


def column_type(pg_type_name: str | None) -> ColumnType:
    return _TYPES.get(pg_type_name or "", "other")


def display_value(value: Any, ctype: ColumnType) -> str | float | int | bool | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, Decimal | float):
        number = float(value)
        return number if math.isfinite(number) else None
    if isinstance(value, date | datetime):
        return value.isoformat()
    return str(value)
