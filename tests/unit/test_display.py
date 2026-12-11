from typing import Any

import pytest

from ledgerline.response.display import choose_display
from ledgerline.response.schema import Column, ColumnType


def cols(*types: ColumnType) -> list[Column]:
    return [Column(name=f"c{i}", type=t) for i, t in enumerate(types)]


@pytest.mark.parametrize(
    ("types", "row_count", "truncated", "expected"),
    [
        (("number",), 0, False, "empty"),
        (("date", "number"), 0, True, "empty"),
        (("date", "number"), 100, True, "table"),
        (("number",), 1, False, "single_value"),
        (("date", "number"), 3, False, "time_series"),
        (("timestamp", "number", "number"), 3, False, "time_series"),
        (("text", "number"), 5, False, "category"),
        (("text", "number"), 21, False, "table"),
        (("number", "text"), 5, False, "category"),
        (("text", "text"), 5, False, "table"),
        (("text", "number", "number"), 1, False, "table"),
        (("text", "number"), 1, False, "table"),
        (("date", "number"), 1, False, "table"),
    ],
)
def test_choose_display(
    types: tuple[ColumnType, ...], row_count: int, truncated: bool, expected: Any
) -> None:
    assert choose_display(cols(*types), row_count, truncated) == expected
