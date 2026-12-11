from decimal import Decimal
from typing import Any

import httpx2
import pytest
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader

from ledgerline.jev import JevClient, JevError, JevUsage, Noul, Score
from ledgerline.jev.metrics import JevMetrics
from ledgerline.jev.pricing import jev_cost_usd

Points = dict[str, list[tuple[dict[str, Any], Any]]]


@pytest.fixture
def reader() -> InMemoryMetricReader:
    return InMemoryMetricReader()


@pytest.fixture
def jev_metrics(reader: InMemoryMetricReader) -> JevMetrics:
    return JevMetrics(MeterProvider(metric_readers=[reader]).get_meter("test"))


def _points(reader: InMemoryMetricReader) -> Points:
    data = reader.get_metrics_data()
    out: Points = {}
    assert data is not None
    for rm in data.resource_metrics:
        for sm in rm.scope_metrics:
            for m in sm.metrics:
                out[m.name] = [
                    (
                        dict(p.attributes or {}),
                        getattr(p, "value", None) or getattr(p, "count", None),
                    )
                    for p in m.data.data_points
                ]
    return out


def _client(handler: Any, jev_metrics: JevMetrics, model: str = "jev-latest") -> JevClient:
    return JevClient(
        "k",
        transport=httpx2.MockTransport(handler),
        max_retries=0,
        model=model,
        caller="test_caller",
        metrics=jev_metrics,
    )


def _ok(model: str = "jev-1.14.0") -> Any:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(
            200,
            json={
                "model": model,
                "answers": {
                    "a": {"type": "noul", "noul": 0.9},
                    "b": {
                        "type": "score",
                        "score": 1.0,
                        "confidence": 0.8,
                        "legend": {"0": "low", "1": "high"},
                        "probabilities": {"0": 0.2, "1": 0.8},
                    },
                },
                "usage": {"input_tokens": 1_000_000, "output_tokens": 7},
            },
        )

    return handler


_QUESTIONS = {"a": Noul(instructions="a?"), "b": Score(criteria=["low", "high"])}


def test_cost_uses_input_price_and_free_output() -> None:
    usage = JevUsage(input_tokens=2_000_000, output_tokens=500)
    assert jev_cost_usd(usage, "jev-1.14.0") == Decimal("0.084")
    assert jev_cost_usd(usage, "jev-9.9.9") is None


def test_success_records_tokens_cost_requests_and_questions(
    reader: InMemoryMetricReader, jev_metrics: JevMetrics
) -> None:
    with _client(_ok(), jev_metrics) as jev:
        res = jev.ask("state", _QUESTIONS)

    assert res.cost_usd == Decimal("0.042")
    pts = _points(reader)
    labels = {"model": "jev-1.14.0", "caller": "test_caller"}
    assert sorted(pts["ledgerline.jev.tokens"], key=lambda p: p[0]["direction"]) == [
        ({**labels, "direction": "input"}, 1_000_000),
        ({**labels, "direction": "output"}, 7),
    ]
    assert pts["ledgerline.jev.cost_usd"] == [(labels, pytest.approx(0.042))]
    assert pts["ledgerline.jev.requests"] == [({**labels, "outcome": "ok"}, 1)]
    assert pts["ledgerline.jev.request.duration"] == [({**labels, "outcome": "ok"}, 1)]
    assert sorted(p[0]["type"] for p in pts["ledgerline.jev.questions"]) == ["noul", "score"]
    assert "ledgerline.jev.unpriced_requests" not in pts


def test_unknown_model_counts_as_unpriced(
    reader: InMemoryMetricReader, jev_metrics: JevMetrics
) -> None:
    with _client(_ok("jev-9.9.9"), jev_metrics) as jev:
        assert jev.ask("state", _QUESTIONS).cost_usd is None

    pts = _points(reader)
    assert pts["ledgerline.jev.unpriced_requests"] == [
        ({"model": "jev-9.9.9", "caller": "test_caller"}, 1)
    ]
    assert "ledgerline.jev.cost_usd" not in pts


def test_error_records_outcome_with_requested_model(
    reader: InMemoryMetricReader, jev_metrics: JevMetrics
) -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(429, json={"detail": "slow down"})

    with _client(handler, jev_metrics) as jev, pytest.raises(JevError) as exc:
        jev.ask("state", _QUESTIONS)

    assert exc.value.kind == "rate_limited"
    pts = _points(reader)
    labels = {"model": "jev-latest", "caller": "test_caller", "outcome": "rate_limited"}
    assert pts["ledgerline.jev.requests"] == [(labels, 1)]
    assert "ledgerline.jev.tokens" not in pts
