"""
Vendor-neutral OpenTelemetry GenAI tracing bootstrap (fail-open).

Configured via standard OTel environment variables so every app on the cluster
exports to the same trace backend (Arize AX / Phoenix, Langfuse Cloud, or Grafana Tempo):
  - OTEL_SERVICE_NAME (default: ruirutitans-backend)
  - OTEL_RESOURCE_ATTRIBUTES (e.g. app.name=ruirutitans,deployment.environment=production)
  - OTEL_EXPORTER_OTLP_ENDPOINT (optional; when unset, spans stay local / no-op export)
  - OTEL_EXPORTER_OTLP_HEADERS (optional; e.g. Authorization=Bearer ...)
"""

import logging
import os
import threading
import uuid

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

logger = logging.getLogger(__name__)

_INIT_LOCK = threading.Lock()
_INITIALIZED = False


def init_tracing() -> None:
    """Initialize OTel TracerProvider once per process. Never raises on export errors."""
    global _INITIALIZED
    if _INITIALIZED:
        return
    with _INIT_LOCK:
        if _INITIALIZED:
            return
        try:
            # Respect an already-configured SDK TracerProvider (e.g. pytest InMemorySpanExporter)
            existing = trace.get_tracer_provider()
            if isinstance(existing, TracerProvider):
                _INITIALIZED = True
                return

            service_name = os.environ.get("OTEL_SERVICE_NAME", "ruirutitans-backend").strip() or "ruirutitans-backend"
            app_name = os.environ.get("OBSERVABILITY_APP_NAME", "ruirutitans").strip() or "ruirutitans"
            env_name = os.environ.get("DEPLOYMENT_ENVIRONMENT", "production").strip() or "production"

            resource = Resource.create({
                "service.name": service_name,
                "app.name": app_name,
                "deployment.environment": env_name,
            })
            provider = TracerProvider(resource=resource)

            endpoint = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT", "").strip()
            if endpoint:
                from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

                headers_raw = os.environ.get("OTEL_EXPORTER_OTLP_HEADERS", "").strip()
                headers = {}
                if headers_raw:
                    for pair in headers_raw.split(","):
                        if "=" in pair:
                            k, v = pair.split("=", 1)
                            headers[k.strip()] = v.strip()

                exporter = OTLPSpanExporter(
                    endpoint=endpoint,
                    headers=headers or None,
                    timeout=3,
                )
                provider.add_span_processor(
                    BatchSpanProcessor(
                        exporter,
                        max_queue_size=512,
                        schedule_delay_millis=2000,
                        export_timeout_millis=3000,
                    )
                )
            trace.set_tracer_provider(provider)
        except Exception as exc:
            logger.warning("OpenTelemetry tracing initialization skipped (fail-open): %s", exc)
        finally:
            _INITIALIZED = True


def get_tracer(name: str = "tournaments.ai"):
    init_tracing()
    return trace.get_tracer(name)


def get_current_trace_id() -> str:
    """Return the active 32-char hex OTel trace_id, or a fresh UUID hex fallback."""
    span = trace.get_current_span()
    ctx = span.get_span_context() if span else None
    if ctx and ctx.is_valid and ctx.trace_id:
        return format(ctx.trace_id, "032x")
    return uuid.uuid4().hex
