"""
Standardized, app-agnostic Prometheus AI & MCP metrics + internal-only /metrics middleware.

Metric names follow the shared cluster-wide contract (`ai_*` and `mcp_*` with `app` and `tenant`
labels) so a single Grafana dashboard and single alert rule set automatically monitor
Ruiru Titans, RentFlow, CleaHub, and any future AI-enabled app on k3s.
"""

import ipaddress
import os
from django.http import HttpResponse
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Histogram,
    REGISTRY,
    generate_latest,
    multiprocess,
)

APP_NAME = os.environ.get("OBSERVABILITY_APP_NAME", "ruirutitans").strip() or "ruirutitans"
DEFAULT_TENANT = os.environ.get("OBSERVABILITY_DEFAULT_TENANT", "club").strip() or "club"

AI_REQUESTS_TOTAL = Counter(
    "ai_requests_total",
    "Total AI requests across all apps",
    ["app", "tenant", "channel", "engine", "model", "status"],
)

AI_REQUEST_DURATION_SECONDS = Histogram(
    "ai_request_duration_seconds",
    "End-to-end AI turn latency in seconds",
    ["app", "channel", "engine", "model"],
    buckets=(0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 20.0, 30.0),
)

AI_TOKENS_TOTAL = Counter(
    "ai_tokens_total",
    "Total LLM tokens consumed",
    ["app", "tenant", "model", "direction"],  # direction: input | output
)

AI_ESTIMATED_COST_USD_TOTAL = Counter(
    "ai_estimated_cost_usd_total",
    "Estimated LLM spend in USD",
    ["app", "tenant", "model"],
)

AI_GROUNDING_CHECKS_TOTAL = Counter(
    "ai_grounding_checks_total",
    "Deterministic grounding validation outcomes",
    ["app", "tenant", "result"],  # pass | mismatch_corrected | blocked | fallback
)

AI_FALLBACKS_TOTAL = Counter(
    "ai_fallbacks_total",
    "AI engine fallback invocations by reason",
    ["app", "reason"],  # missing_key | timeout | http_error | invalid_json | error
)

AI_FEEDBACK_TOTAL = Counter(
    "ai_feedback_total",
    "User feedback ratings on AI outputs",
    ["app", "tenant", "rating"],  # up | down
)


def record_ai_execution(
    *,
    engine: str,
    model: str,
    status: str,
    grounding_result: str,
    latency_seconds: float,
    input_tokens: int = 0,
    output_tokens: int = 0,
    estimated_cost_usd: float = 0.0,
    channel: str = "matchweek_report",
    tenant: str = DEFAULT_TENANT,
    fallback_reason: str = "",
) -> None:
    AI_REQUESTS_TOTAL.labels(
        app=APP_NAME,
        tenant=tenant,
        channel=channel,
        engine=engine,
        model=model,
        status=status,
    ).inc()
    AI_REQUEST_DURATION_SECONDS.labels(
        app=APP_NAME,
        channel=channel,
        engine=engine,
        model=model,
    ).observe(max(0.0, float(latency_seconds)))
    if input_tokens > 0:
        AI_TOKENS_TOTAL.labels(
            app=APP_NAME, tenant=tenant, model=model, direction="input"
        ).inc(int(input_tokens))
    if output_tokens > 0:
        AI_TOKENS_TOTAL.labels(
            app=APP_NAME, tenant=tenant, model=model, direction="output"
        ).inc(int(output_tokens))
    if estimated_cost_usd > 0:
        AI_ESTIMATED_COST_USD_TOTAL.labels(
            app=APP_NAME, tenant=tenant, model=model
        ).inc(float(estimated_cost_usd))
    AI_GROUNDING_CHECKS_TOTAL.labels(
        app=APP_NAME, tenant=tenant, result=grounding_result
    ).inc()
    if fallback_reason:
        AI_FALLBACKS_TOTAL.labels(app=APP_NAME, reason=fallback_reason).inc()


def record_ai_feedback(rating: str, tenant: str = DEFAULT_TENANT) -> None:
    if rating in ("up", "down"):
        AI_FEEDBACK_TOTAL.labels(app=APP_NAME, tenant=tenant, rating=rating).inc()


def render_prometheus_metrics() -> bytes:
    """Render metrics supporting both single-process and Gunicorn multi-process modes."""
    multiproc_dir = os.environ.get("PROMETHEUS_MULTIPROC_DIR", "").strip()
    if multiproc_dir and os.path.isdir(multiproc_dir):
        registry = CollectorRegistry()
        multiprocess.MultiProcessCollector(registry)
        return generate_latest(registry)
    return generate_latest(REGISTRY)


def _is_internal_ip(raw_ip: str) -> bool:
    if not raw_ip:
        return False
    cleaned = raw_ip.strip().split(",")[0].strip()
    try:
        ip_obj = ipaddress.ip_address(cleaned)
        return ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local
    except ValueError:
        return False


class InternalMetricsMiddleware:
    """
    Serves GET /metrics exclusively to cluster-internal/private IPs before
    SecurityMiddleware / ALLOWED_HOSTS host validation so Prometheus can scrape
    any app pod across namespaces without per-app Host headers or public exposure.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path in ("/metrics", "/metrics/"):
            # Reject requests forwarded through public ingress proxies
            if request.META.get("HTTP_CF_CONNECTING_IP") or request.META.get("HTTP_X_FORWARDED_FOR"):
                return HttpResponse("Forbidden", status=403, content_type="text/plain")
            remote_addr = request.META.get("REMOTE_ADDR", "")
            if not _is_internal_ip(remote_addr):
                return HttpResponse("Forbidden", status=403, content_type="text/plain")
            payload = render_prometheus_metrics()
            return HttpResponse(payload, status=200, content_type=CONTENT_TYPE_LATEST)
        return self.get_response(request)
