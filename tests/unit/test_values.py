from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

import pytest

from ledgerline.response.values import column_type, display_value


@pytest.mark.parametrize(
    ("pg", "expected"),
    [
        *[(t, "number") for t in ("int2", "int4", "int8", "numeric", "float4", "float8", "oid")],
        *[(t, "text") for t in ("text", "varchar", "bpchar", "name", "uuid")],
        ("date", "date"),
        ("timestamp", "timestamp"),
        ("timestamptz", "timestamp"),
        ("bool", "boolean"),
        ("jsonb", "other"),
        ("interval", "other"),
        (None, "other"),
    ],
)
def test_column_type(pg: str | None, expected: str) -> None:
    assert column_type(pg) == expected


@pytest.mark.parametrize(
    ("value", "ctype", "expected"),
    [
        (Decimal("1.50"), "number", 1.5),
        (935, "number", 935),
        (None, "number", None),
        (float("nan"), "number", None),
        (float("inf"), "number", None),
        (Decimal("NaN"), "number", None),
        (2.5, "number", 2.5),
        (date(2025, 8, 1), "date", "2025-08-01"),
        (datetime(2025, 8, 1, 9), "timestamp", "2025-08-01T09:00:00"),
        (True, "boolean", True),
        ("x", "text", "x"),
        (
            UUID("12345678-1234-5678-1234-567812345678"),
            "text",
            "12345678-1234-5678-1234-567812345678",
        ),
        ({"a": 1}, "other", "{'a': 1}"),
    ],
)
def test_display_value(value: Any, ctype: Any, expected: Any) -> None:
    result = display_value(value, ctype)
    assert result == expected
    assert type(result) is type(expected)
