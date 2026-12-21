# Shared Multi-App Kubernetes AI Observability Platform Pack

Apply these manifests **once** to your `monitoring` namespace so **Ruiru Titans**, **RentFlow (`telmacsolutions.co.ke`)**, **CleaHub (`cleahub.co.ke`)**, and every future AI/MCP app on `k3s` automatically share the same Prometheus scraping, Grafana dashboard, and Gmail SMTP alerts:

```bash
export KUBECONFIG=/etc/rancher/k3s/k3s.yaml
kubectl apply -f k8s/monitoring-platform/servicemonitor-ai-apps.yaml
kubectl apply -f k8s/monitoring-platform/grafana-dashboard-ai-agents-cm.yaml
kubectl apply -f k8s/monitoring-platform/grafana-alerts-ai-agents.yaml
```

## 3-Step Onboarding Contract for Any New AI App

1. **Emit Standardized Metrics (`app` + `tenant` labels) & Internal `/metrics`:**
   - Emit `ai_requests_total`, `ai_request_duration_seconds`, `ai_tokens_total`, `ai_estimated_cost_usd_total`, `ai_grounding_checks_total`, `ai_fallbacks_total`, `ai_feedback_total` (plus `mcp_tool_calls_total` & `mcp_auth_denials_total` for MCP apps) with `app="<your-app-slug>"`.
   - Serve `/metrics` internally via `InternalMetricsMiddleware` (private cluster IPs only; **never** route `/metrics` in public Traefik `Ingress`).
2. **Label Your Kubernetes `Service` for Auto-Discovery:**
   ```yaml
   metadata:
     labels:
       ai-observability.muiruri.top/scrape: "true"
   ```
   *(If running multi-worker Gunicorn, mount an `emptyDir` at `/tmp/prometheus_multiproc` and set `PROMETHEUS_MULTIPROC_DIR=/tmp/prometheus_multiproc`.)*
3. **Wire Unified OpenTelemetry Tracing (Optional, Fail-Open):**
   - Set `OTEL_SERVICE_NAME=<app>-backend`, `OBSERVABILITY_APP_NAME=<app>`, and (in your app Secret) `OTEL_EXPORTER_OTLP_ENDPOINT` + `OTEL_EXPORTER_OTLP_HEADERS` pointing to Arize AX / Phoenix, Langfuse Cloud, or Grafana Tempo.

Once deployed, Prometheus automatically scrapes the new app, the shared **Platform AI Agents & MCP Observability** Grafana dashboard adds it to the `$app` dropdown, and all 5 multi-app alerts protect it immediately.
