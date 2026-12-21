import json
import os
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.urls import reverse
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from tournaments.ai_observability import sanitize_payload, sanitize_string
from tournaments.models import AIExecutionLog, AuditLog, Category, Fixture, MatchEvent, Player, Team
from tournaments.services import create_signed_token


class AIObservabilityStageTests(TestCase):
    """
    Stage-gated tests for AI & MCP Observability:
      - Stage 1: Sanitization, immutable AIExecutionLog, grounding checks, RBAC & feedback
      - Stage 2: Standardized Prometheus /metrics endpoint & internal-only access control
      - Stage 3: OpenTelemetry GenAI span hierarchy, trace_id correlation & fail-open resilience
    """

    def setUp(self):
        self.client = Client()
        self.admin = User.objects.create_superuser(
            username="obs_admin",
            email="obs_admin@ruirutitans.com",
            password="SecurePassword123!",
        )
        self.admin_token = create_signed_token(
            {"username": self.admin.username, "role": "cms"},
            salt="titans-cms-auth",
        )
        self.category = Category.objects.create(
            key="obs-test-league",
            label="Observability Test League",
            mode="league",
            format="double",
        )
        self.team_a = Team.objects.create(category=self.category, team_id="TA", name="Ballers FC", color="#111111")
        self.team_b = Team.objects.create(category=self.category, team_id="TB", name="Oxford FC", color="#222222")
        self.player_a = Player.objects.create(team=self.team_a, player_id="PA1", name="Brian Striker", position="ST")
        self.player_b = Player.objects.create(team=self.team_b, player_id="PB1", name="Kevin Keeper", position="GK")
        self.fixture = Fixture.objects.create(
            category=self.category,
            fixture_id="F_OBS_1",
            home_team=self.team_a,
            away_team=self.team_b,
            date="Sat, 24 Oct · 16:00",
            referee="Ref Mwangi",
            played=True,
        )
        MatchEvent.objects.create(
            fixture=self.fixture,
            team=self.team_a,
            player=self.player_a,
            event_type="goal",
            minute=22,
            order=1,
        )

    # ------------------------------------------------------------------
    # Stage 1: Sanitization, Audit Logging & Grounding
    # ------------------------------------------------------------------

    def test_stage1_sanitizer_redacts_secrets_and_kenyan_phones(self):
        raw = {
            "api_key": "AIzaSyD-1234567890abcdefghijk",
            "nested": {
                "authorization": "Bearer supersecrettoken123",
                "note": "Call +254712345678 or 0712345678 with ?key=AIzaSyD-1234567890abcdefghijk",
                "temp_code": "998877",
            },
            "safe": "Ballers FC",
        }
        cleaned = sanitize_payload(raw)
        serialized = json.dumps(cleaned)
        self.assertEqual(cleaned["api_key"], "[REDACTED]")
        self.assertEqual(cleaned["nested"]["authorization"], "[REDACTED]")
        self.assertEqual(cleaned["nested"]["temp_code"], "[REDACTED]")
        self.assertNotIn("0712345678", serialized)
        self.assertNotIn("+254712345678", serialized)
        self.assertNotIn("AIzaSyD-1234567890abcdefghijk", serialized)
        self.assertEqual(cleaned["safe"], "Ballers FC")
        self.assertIn("[REDACTED_PHONE]", sanitize_string("Contact 0712345678"))

    @patch.dict(os.environ, {"GEMINI_API_KEY": "AIzaSyFakeTestKeyForUnitTests123456"})
    @patch("tournaments.ai_report._call_gemini_api")
    def test_stage1_live_gemini_logs_tokens_and_pass_grounding(self, mock_gemini):
        mock_gemini.return_value = (
            {
                "weekly_headline": "Ballers FC Edge Oxford FC",
                "weekly_summary": "Brian Striker fired Ballers FC to victory.",
                "tactical_trends": ["High press", "Compact block", "Fast transitions"],
                "mvp_of_the_week": {
                    "name": "Brian Striker",
                    "team": "Ballers FC",
                    "rationale": "Decisive match-winner.",
                },
                "daily_reports": [
                    {
                        "date": "Sat, 24 Oct",
                        "headline": "Saturday Action",
                        "narrative": "Tight contest.",
                        "match_takeaways": ["Brian Striker scored early."],
                    }
                ],
                "title_race_and_table_movement": "Ballers FC go top.",
                "disciplinary_and_fair_play_audit": "Clean fixture.",
                "next_week_preview": "Rematch looms.",
            },
            {"input_tokens": 1200, "output_tokens": 350},
        )

        url = reverse("tournaments:api_category_ai_matchweek_report_pdf", kwargs={"key": self.category.key})
        res = self.client.get(f"{url}?format=json")
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.has_header("X-Trace-Id"))
        trace_id = res["X-Trace-Id"]

        body = res.json()
        self.assertEqual(body["trace_id"], trace_id)
        self.assertEqual(body["observability"]["engine_used"], "gemini")
        self.assertEqual(body["observability"]["grounding_result"], "pass")
        self.assertEqual(body["observability"]["input_tokens"], 1200)
        self.assertEqual(body["observability"]["output_tokens"], 350)

        log_row = AIExecutionLog.objects.get(trace_id=trace_id)
        self.assertEqual(log_row.engine_used, "gemini")
        self.assertEqual(log_row.grounding_result, "pass")
        self.assertEqual(log_row.input_tokens, 1200)
        self.assertEqual(log_row.output_tokens, 350)
        self.assertTrue(AuditLog.objects.filter(event_type="ai_report", category_key=self.category.key).exists())

    @patch.dict(os.environ, {"GEMINI_API_KEY": "AIzaSyFakeTestKeyForUnitTests123456"})
    @patch("tournaments.ai_report._call_gemini_api")
    def test_stage1_hallucinated_mvp_is_corrected_and_audited(self, mock_gemini):
        mock_gemini.return_value = (
            {
                "weekly_headline": "Imaginary Star Shines",
                "weekly_summary": "Summary text.",
                "tactical_trends": ["A", "B", "C"],
                "mvp_of_the_week": {
                    "name": "Cristiano Imaginary",
                    "team": "Ballers FC",
                    "rationale": "Hallucinated player.",
                },
                "daily_reports": [],
                "title_race_and_table_movement": "Tight.",
                "disciplinary_and_fair_play_audit": "Clean.",
                "next_week_preview": "Next week.",
            },
            {"input_tokens": 900, "output_tokens": 200},
        )

        url = reverse("tournaments:api_category_ai_matchweek_report_pdf", kwargs={"key": self.category.key})
        res = self.client.get(f"{url}?format=json")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertNotEqual(body["ai"]["mvp_of_the_week"]["name"], "Cristiano Imaginary")
        self.assertEqual(body["observability"]["grounding_result"], "mismatch_corrected")

        log_row = AIExecutionLog.objects.get(trace_id=res["X-Trace-Id"])
        self.assertEqual(log_row.grounding_result, "mismatch_corrected")
        self.assertEqual(log_row.grounding_details["mismatches_count"], 1)

    @patch.dict(os.environ, {"GEMINI_API_KEY": "AIzaSyFakeTestKeyForUnitTests123456"})
    @patch("tournaments.ai_report._call_gemini_api", side_effect=TimeoutError("Gemini timeout ?key=AIzaSyFakeTestKeyForUnitTests123456"))
    def test_stage1_gemini_timeout_falls_back_and_redacts_error(self, _mock_gemini):
        url = reverse("tournaments:api_category_ai_matchweek_report_pdf", kwargs={"key": self.category.key})
        res = self.client.get(f"{url}?format=json")
        self.assertEqual(res.status_code, 200)
        log_row = AIExecutionLog.objects.get(trace_id=res["X-Trace-Id"])
        self.assertEqual(log_row.engine_used, "builtin_fallback")
        self.assertEqual(log_row.status, "fallback")
        self.assertNotIn("AIzaSyFakeTestKeyForUnitTests123456", log_row.error_summary)

    def test_stage1_admin_ai_logs_rbac_and_feedback_endpoint(self):
        # Generate one report to get a valid trace_id
        report_url = reverse("tournaments:api_category_ai_matchweek_report_pdf", kwargs={"key": self.category.key})
        res = self.client.get(f"{report_url}?format=json")
        trace_id = res["X-Trace-Id"]

        # Non-admin cannot read /api/ai/logs/
        logs_url = reverse("tournaments:api_ai_logs")
        unauth = self.client.get(logs_url)
        self.assertIn(unauth.status_code, (401, 403))

        # Submit thumbs-up feedback
        fb_url = reverse("tournaments:api_ai_feedback")
        fb_res = self.client.post(
            fb_url,
            data=json.dumps({"trace_id": trace_id, "rating": "up", "note": "Accurate summary, call 0712345678"}),
            content_type="application/json",
        )
        self.assertEqual(fb_res.status_code, 200)
        log_row = AIExecutionLog.objects.get(trace_id=trace_id)
        self.assertEqual(log_row.feedback_rating, "up")
        self.assertNotIn("0712345678", log_row.feedback_note)

        # Admin can read /api/ai/logs/
        admin_res = self.client.get(logs_url, HTTP_X_TITANS_CMS_TOKEN=self.admin_token)
        self.assertEqual(admin_res.status_code, 200)
        data = admin_res.json()
        self.assertGreaterEqual(data["summary"]["total_count"], 1)
        self.assertEqual(data["summary"]["feedback_up_count"], 1)

    # ------------------------------------------------------------------
    # Stage 2: Standardized Prometheus /metrics Endpoint & Security
    # ------------------------------------------------------------------

    def test_stage2_metrics_internal_scrape_allowed_and_public_blocked(self):
        # Trigger a report first so counters are populated
        report_url = reverse("tournaments:api_category_ai_matchweek_report_pdf", kwargs={"key": self.category.key})
        self.client.get(f"{report_url}?format=json")

        # Internal loopback/cluster scrape -> 200 with standardized app-agnostic metrics
        ok_res = self.client.get("/metrics", REMOTE_ADDR="10.42.0.15", HTTP_HOST="10.42.0.22:8000")
        self.assertEqual(ok_res.status_code, 200)
        text = ok_res.content.decode("utf-8")
        self.assertIn("ai_requests_total", text)
        self.assertIn('app="ruirutitans"', text)
        self.assertIn("ai_request_duration_seconds", text)
        self.assertIn("ai_grounding_checks_total", text)

        # Public IP -> 403
        pub_res = self.client.get("/metrics", REMOTE_ADDR="8.8.8.8")
        self.assertEqual(pub_res.status_code, 403)

        # Forwarded via Cloudflare/Ingress proxy -> 403
        proxy_res = self.client.get("/metrics", REMOTE_ADDR="10.42.0.1", HTTP_X_FORWARDED_FOR="203.0.113.10")
        self.assertEqual(proxy_res.status_code, 403)

    # ------------------------------------------------------------------
    # Stage 3: OpenTelemetry Span Hierarchy & Fail-Open Resilience
    # ------------------------------------------------------------------

    @patch.dict(os.environ, {"GEMINI_API_KEY": "AIzaSyFakeTestKeyForUnitTests123456"})
    @patch("tournaments.ai_report._call_gemini_api")
    def test_stage3_otel_spans_correlated_and_redacted(self, mock_gemini):
        mock_gemini.return_value = (
            {
                "weekly_headline": "Traced Report",
                "weekly_summary": "Summary.",
                "tactical_trends": ["A", "B", "C"],
                "mvp_of_the_week": {"name": "Brian Striker", "team": "Ballers FC", "rationale": "Top scorer."},
                "daily_reports": [],
                "title_race_and_table_movement": "Close.",
                "disciplinary_and_fair_play_audit": "Clean.",
                "next_week_preview": "Next.",
            },
            {"input_tokens": 500, "output_tokens": 120},
        )

        exporter = InMemorySpanExporter()
        provider = TracerProvider()
        provider.add_span_processor(SimpleSpanProcessor(exporter))
        tracer = provider.get_tracer("tournaments.ai.test")

        with patch("tournaments.tracing.get_tracer", return_value=tracer), patch("tournaments.ai_report.get_tracer", return_value=tracer, create=True):
            url = reverse("tournaments:api_category_ai_matchweek_report_pdf", kwargs={"key": self.category.key})
            res = self.client.get(f"{url}?format=json")

        self.assertEqual(res.status_code, 200)
        spans = exporter.get_finished_spans()
        names = {s.name for s in spans}
        self.assertTrue({"ai.matchweek_report", "ai.compile_matchweek_json", "gen_ai.chat", "ai.grounding_check"}.issubset(names))

        # All spans share a single trace_id matching HTTP header and DB AIExecutionLog
        trace_ids = {format(s.context.trace_id, "032x") for s in spans}
        self.assertEqual(len(trace_ids), 1)
        expected_trace_id = next(iter(trace_ids))
        self.assertEqual(res["X-Trace-Id"], expected_trace_id)
        self.assertTrue(AIExecutionLog.objects.filter(trace_id=expected_trace_id).exists())

        # GenAI attributes present and zero API key leakage
        chat_span = next(s for s in spans if s.name == "gen_ai.chat")
        self.assertEqual(chat_span.attributes.get("gen_ai.system"), "google_gemini")
        self.assertEqual(chat_span.attributes.get("gen_ai.usage.input_tokens"), 500)
        self.assertEqual(chat_span.attributes.get("gen_ai.usage.output_tokens"), 120)

        all_attrs = str([dict(s.attributes or {}) for s in spans])
        self.assertNotIn("AIzaSyFakeTestKeyForUnitTests123456", all_attrs)

    def test_stage3_fail_open_when_otlp_endpoint_unreachable(self):
        import tournaments.tracing as tracing_mod
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

        # Point OTLP exporter to an unreachable local port; request must still return 200 OK
        exporter = OTLPSpanExporter(endpoint="http://127.0.0.1:19999/v1/traces", timeout=1)
        provider = TracerProvider()
        provider.add_span_processor(BatchSpanProcessor(exporter, export_timeout_millis=500))
        tracer = provider.get_tracer("tournaments.ai.failopen")

        with patch.object(tracing_mod, "get_tracer", return_value=tracer):
            url = reverse("tournaments:api_category_ai_matchweek_report_pdf", kwargs={"key": self.category.key})
            res = self.client.get(f"{url}?format=json")
        self.assertEqual(res.status_code, 200)
        provider.shutdown()
