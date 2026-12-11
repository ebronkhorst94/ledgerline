import json
import logging
from typing import Any

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from ledgerline.config import Settings

logger = logging.getLogger(__name__)

# Tempo keeps large attributes, but a whole result set per span is noise
MAX_ATTR_CHARS = 8000

_provider: TracerProvider | None = None


def setup_tracing(settings: Settings, service_name: str) -> None:
    """Export spans over OTLP/HTTP; without this call the global tracer is a no-op."""
    global _provider
    if _provider is not None or not settings.otel_traces_enabled:
        return
    exporter = OTLPSpanExporter(
        endpoint=f"{settings.otel_exporter_otlp_endpoint.rstrip('/')}/v1/traces"
    )
    _provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
    _provider.add_span_processor(BatchSpanProcessor(exporter, schedule_delay_millis=1000))
    trace.set_tracer_provider(_provider)
    logger.info("exporting traces to %s", settings.otel_exporter_otlp_endpoint)


def shutdown_tracing() -> None:
    global _provider
    if _provider is None:
        return
    _provider.shutdown()
    _provider = None


def text(value: Any) -> str:
    """Span attribute value: JSON for structures, clipped to MAX_ATTR_CHARS."""
    s = value if isinstance(value, str) else json.dumps(value, default=str)
    return s if len(s) <= MAX_ATTR_CHARS else s[: MAX_ATTR_CHARS - 1] + "…"


def trace_id_hex(span: trace.Span) -> str | None:
    ctx = span.get_span_context()
    return format(ctx.trace_id, "032x") if ctx.is_valid else None
