import pytest

from ledgerline.dbt_metadata.models import ColumnDoc, DbtProject, ModelDoc
from ledgerline.guardrails.sql_guard import SqlGuard


def _model(name: str, *columns: str) -> ModelDoc:
    return ModelDoc(
        unique_id=f"model.jaffle_shop.{name}",
        name=name,
        description="",
        materialized="table",
        upstream=(),
        downstream=(),
        columns=tuple(
            ColumnDoc(name=c, data_type="text", description="", tests=()) for c in columns
        ),
    )


GUARD = SqlGuard(
    DbtProject(
        models=(
            _model("customers", "customer_id", "customer_name", "lifetime_spend", "customer_type"),
            _model(
                "orders",
                "order_id",
                "customer_id",
                "location_id",
                "ordered_at",
                "order_total",
                "subtotal",
                "is_drink_order",
            ),
            _model("locations", "location_id", "location_name"),
            _model("products", "product_name", "product_type"),
        )
    )
)


@pytest.mark.parametrize(
    "sql",
    [
        "select count(*) from analytics.customers",
        "select * from analytics.orders order by ordered_at desc limit 5",
        "select date_trunc('month', ordered_at) as month, sum(order_total) "
        "from analytics.orders group by 1 order by 1",
        "select extract(year from ordered_at) as y, count(distinct customer_id) "
        "from analytics.orders group by y having count(*) > 10",
        "select customer_name, rank() over (order by lifetime_spend desc) as r "
        "from analytics.customers order by r limit 10",
        "with m as (select date_trunc('month', ordered_at)::date as month, sum(subtotal) as rev "
        "from analytics.orders group by 1) "
        "select month, rev - lag(rev) over (order by month) as delta from m",
        "select l.location_name, count(*) filter (where o.is_drink_order) "
        "from analytics.orders o join analytics.locations l using (location_id) group by 1",
        "select product_type, string_agg(product_name, ', ' order by product_name) "
        "from analytics.products group by 1",
        "select round(avg(order_total)::numeric, 2) from analytics.orders "
        "where ordered_at >= now() - interval '90 days'",
        "select coalesce(max(order_total), 0), nullif(min(subtotal), 0) from analytics.orders",
        "select x.n from (select count(*) as n from analytics.orders) x",
        "select order_id from analytics.orders where customer_id in "
        "(select customer_id from analytics.customers where customer_type = 'returning')",
        "select count(*) from analytics.orders union all select count(*) from analytics.customers",
        "select percentile_cont(0.5) within group (order by order_total) from analytics.orders",
        "select to_char(ordered_at, 'YYYY-MM') as ym, count(*) from analytics.orders group by ym",
        "select date_part('dow', ordered_at), avg(order_total) from analytics.orders group by 1",
        "select case when order_total > 20 then 'big' else 'small' end as size, count(*) "
        "from analytics.orders group by size",
        "select upper(customer_name) from analytics.customers where customer_name ilike '%smith%'",
        "SELECT 1;",
        "-- count\nselect 1",
        "select 1 union select 2",
    ],
)
def test_allows_ordinary_analytics_sql(sql: str) -> None:
    result = GUARD.check(sql)
    assert result.ok, result.message


@pytest.mark.parametrize(
    ("sql", "reason"),
    [
        ("", "multiple_statements"),
        ("not sql at all (((", "parse_error"),
        ("select 1; select 2", "multiple_statements"),
        ("delete from analytics.orders", "not_select"),
        ("insert into analytics.orders select 1", "not_select"),
        ("drop table analytics.orders", "not_select"),
        ("create table analytics.x as select 1", "not_select"),
        ("select * into analytics.x from analytics.orders", "write_in_query"),
        (
            "with d as (delete from analytics.orders returning *) select * from d",
            "write_in_query",
        ),
        ("select * from rag.chunks", "schema_not_allowed"),
        ("select * from ops.agent_runs", "schema_not_allowed"),
        ("select * from pg_catalog.pg_roles", "schema_not_allowed"),
        ("select * from information_schema.tables", "schema_not_allowed"),
        ("select * from mydb.analytics.orders", "schema_not_allowed"),
        ("select rolname from pg_roles", "table_not_allowed"),
        ("select * from customers", "table_not_allowed"),
        ("select * from analytics.secret", "table_not_allowed"),
        ("select * from analytics.orders, generate_series(1, 3)", "table_not_allowed"),
        ("select * from dblink('host=x', 'select 1') as t(a int)", "table_not_allowed"),
        ("select password from analytics.customers", "column_not_allowed"),
        ("select c.nope from analytics.customers c", "column_not_allowed"),
        ("select pg_sleep(4)", "function_not_allowed"),
        ("select current_setting('data_directory')", "function_not_allowed"),
        ("select pg_catalog.current_setting('x')", "function_not_allowed"),
        ("select set_config('statement_timeout', '0', false)", "function_not_allowed"),
        ("select version()", "function_not_allowed"),
        ("select current_user", "function_not_allowed"),
        ("select inet_server_addr()", "function_not_allowed"),
        ("select pg_read_file('/etc/passwd')", "function_not_allowed"),
        ("select lo_import('/etc/passwd')", "function_not_allowed"),
        ("select has_table_privilege('ops.agent_runs', 'select')", "function_not_allowed"),
        ("select count(*) from analytics.orders where pg_sleep(1) is null", "function_not_allowed"),
        ("select '10'::regrole", "cast_not_allowed"),
        ("select 'pg_authid'::regclass::oid", "cast_not_allowed"),
    ],
)
def test_rejects_with_reason(sql: str, reason: str) -> None:
    result = GUARD.check(sql)
    assert (result.ok, result.reason) == (False, reason), result.message


def test_rejection_message_points_to_the_agents_own_tools() -> None:
    result = GUARD.check("select table_name from information_schema.columns")
    assert "get_model_schema" in result.message
