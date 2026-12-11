import pytest

from ledgerline.retrieval.fusion import RRF_K, rrf


def test_rrf_sums_reciprocal_ranks() -> None:
    out = dict(rrf([[10, 20, 30], [20, 40]]))
    assert out[20] == pytest.approx(1 / 62 + 1 / 61)
    assert out[10] == pytest.approx(1 / 61)
    assert out[40] == pytest.approx(1 / 62)
    assert out[30] == pytest.approx(1 / 63)


def test_rrf_orders_by_score_then_id() -> None:
    assert [i for i, _ in rrf([[7, 3], [5, 3]])] == [3, 5, 7]


def test_rrf_custom_k_and_empty() -> None:
    assert RRF_K == 60
    assert rrf([[1]], k=0) == [(1, 1.0)]
    assert rrf([[], []]) == []
