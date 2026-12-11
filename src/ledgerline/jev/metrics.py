from decimal import Decimal

from opentelemetry import metrics
from opentelemetry.metrics import Meter

from ledgerline.jev.schema import JevUsage

# Seconds; Jev requests are capped by JEV_TIMEOUT_MS (default 1 s).
_LATENCY_BUCKETS = (0.025, 0.05, 0.075, 0.1, 0.15, 0.2, 0.3, 0.5, 0.75, 1.0, 2.0, 5.0)


class JevMetrics:
    """Request, token and cost counters for TypeSafe Jev, labelled by model and caller."""

    def __init__(self, meter: Meter | None = None) -> None:
        meter = meter or metrics.get_meter("ledgerline.jev")
        self._requests = meter.create_counter(
            "ledgerline.jev.requests", unit="1", description="Jev requests by outcome"
        )
        self._questions = meter.create_counter(
            "ledgerline.jev.questions", unit="1", description="Questions sent to Jev, by type"
        )
        self._tokens = meter.create_counter(
            "ledgerline.jev.tokens", unit="1", description="Jev tokens, direction=input|output"
        )
        self._cost = meter.create_counter(
            "ledgerline.jev.cost_usd", unit="1", description="Jev spend in USD from the price table"
        )
        self._unpriced = meter.create_counter(
            "ledgerline.jev.unpriced_requests",
            unit="1",
            description="Successful Jev requests whose model has no price, so cost is missing",
        )
        self._duration = meter.create_histogram(
            "ledgerline.jev.request.duration",
            unit="s",
            description="Jev request latency including SDK retries",
            explicit_bucket_boundaries_advisory=_LATENCY_BUCKETS,
        )

    def record_success(
        self,
        *,
        model: str,
        caller: str,
        question_types: list[str],
        usage: JevUsage,
        cost_usd: Decimal | None,
        seconds: float,
    ) -> None:
        labels = {"model": model, "caller": caller}
        self._requests.add(1, {**labels, "outcome": "ok"})
        self._duration.record(seconds, {**labels, "outcome": "ok"})
        self._tokens.add(usage.input_tokens, {**labels, "direction": "input"})
        self._tokens.add(usage.output_tokens, {**labels, "direction": "output"})
        for qtype in question_types:
            self._questions.add(1, {"caller": caller, "type": qtype})
        if cost_usd is None:
            self._unpriced.add(1, labels)
        else:
            self._cost.add(float(cost_usd), labels)

    def record_error(self, *, model: str, caller: str, kind: str, seconds: float) -> None:
        labels = {"model": model, "caller": caller, "outcome": kind}
        self._requests.add(1, labels)
        self._duration.record(seconds, labels)
