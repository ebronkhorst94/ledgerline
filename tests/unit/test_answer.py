from ledgerline.agent.answer import choose_query, sql_matches
from ledgerline.response.schema import QueryResult


def _qr(n: int) -> QueryResult:
    return QueryResult(columns=[], rows=[[n]], row_count=1, truncated=False, display="table")


QUERIES = [
    ("select count(*) from analytics.customers", _qr(1)),
    ("select 1", _qr(2)),
    ("select count(*) from analytics.customers", _qr(3)),
    ("select 2", _qr(4)),
]


def test_choose_query_empty() -> None:
    assert choose_query([], "select 1") is None
    assert choose_query([], None) is None


def test_choose_query_latest_match() -> None:
    assert choose_query(QUERIES, "SELECT COUNT(*) FROM analytics.customers;") == QUERIES[2]


def test_choose_query_no_match_uses_latest() -> None:
    assert choose_query(QUERIES, "select 99") == QUERIES[3]


def test_choose_query_null_claim_uses_latest() -> None:
    assert choose_query(QUERIES, None) == QUERIES[3]


def test_choose_query_unparseable_claim_uses_latest() -> None:
    assert choose_query(QUERIES, "select from where (") == QUERIES[3]


def test_sql_matches_reformatted() -> None:
    assert sql_matches("SELECT  1", "select 1") is True


def test_sql_matches_different() -> None:
    assert sql_matches("select 1", "select 2") is False


def test_sql_matches_none() -> None:
    assert sql_matches(None, "select 1") is None
    assert sql_matches("select 1", None) is None
    assert sql_matches(None, None) is None


def test_sql_matches_unparseable_claim() -> None:
    assert sql_matches("select from where (", "select 1") is False
