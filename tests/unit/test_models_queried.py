import pytest

from ledgerline.response.models_queried import models_queried

NAMES = ["customers", "orders"]


@pytest.mark.parametrize(
    ("sql", "expected"),
    [
        ("select * from analytics.customers", ["customers"]),
        ("select * from orders", ["orders"]),
        (
            "select * from analytics.orders o join analytics.customers c on o.id = c.id",
            ["customers", "orders"],
        ),
        ("with c as (select * from analytics.customers) select * from c", ["customers"]),
        ("with customers as (select 1 as x) select * from customers", []),
        ("select * from pg_catalog.pg_tables", []),
        ("select * from analytics.nope", []),
        ("select * from other.customers", []),
        (None, []),
        ("not sql (((", []),
    ],
)
def test_models_queried(sql: str | None, expected: list[str]) -> None:
    assert models_queried(sql, NAMES) == expected
