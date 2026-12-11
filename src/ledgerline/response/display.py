from ledgerline.response.schema import Column, Display

_MAX_CATEGORIES = 20


def choose_display(columns: list[Column], row_count: int, truncated: bool) -> Display:
    if row_count == 0:
        return "empty"
    if truncated:
        return "table"
    if row_count == 1 and len(columns) == 1:
        return "single_value"
    types = {c.type for c in columns}
    if row_count >= 2 and types & {"date", "timestamp"} and "number" in types:
        return "time_series"
    if (
        len(columns) == 2
        and sorted(c.type for c in columns) == ["number", "text"]
        and 2 <= row_count <= _MAX_CATEGORIES
    ):
        return "category"
    return "table"
