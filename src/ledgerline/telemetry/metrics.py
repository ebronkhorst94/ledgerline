import logging

from opentelemetry import metrics
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource

from ledgerline.config import Settings

logger = logging.getLogger(__name__)

_provider: MeterProvider | None = None


def setup_metrics(settings: Settings, service_name: str) -> None:
    """Export OTel metrics over OTLP/HTTP. Instruments made before this call start exporting too."""
    global _provider
    if _provider is not None or not settings.otel_metrics_enabled:
        return
    exporter = OTLPMetricExporter(
        endpoint=f"{settings.otel_exporter_otlp_endpoint.rstrip('/')}/v1/metrics"
    )
    reader = PeriodicExportingMetricReader(
        exporter, export_interval_millis=settings.otel_metric_export_interval_ms
    )
    _provider = MeterProvider(
        resource=Resource.create({"service.name": service_name}), metric_readers=[reader]
    )
    metrics.set_meter_provider(_provider)
    logger.info("exporting metrics to %s", settings.otel_exporter_otlp_endpoint)


def shutdown_metrics() -> None:
    """Flush pending points; a short-lived CLI run would otherwise lose them."""
    global _provider
    if _provider is None:
        return
    _provider.shutdown()
    _provider = None
