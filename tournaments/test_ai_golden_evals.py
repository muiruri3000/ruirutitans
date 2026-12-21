import os
from unittest.mock import patch

from django.test import TestCase

from tournaments.ai_report import compile_matchweek_json, generate_ai_matchweek_analysis
from tournaments.models import Category, Fixture, MatchEvent, Player, Team


class AIGoldenEvalSuiteTests(TestCase):
    """
    Stage 4 CI Golden Eval Suite (P0 anti-hallucination & reliability gate):
    Runs deterministically on every push/PR to ensure:
      1. 0% imaginary player names slip through grounding.
      2. Wrong player-team pairings and fabricated matchday dates are caught & corrected.
      3. Malformed LLM outputs fail safe to the verified built-in engine.
    """

    def setUp(self):
        self.category = Category.objects.create(
            key="golden-eval-league",
            label="Golden Eval League",
            mode="league",
            format="double",
        )
        self.team_a = Team.objects.create(category=self.category, team_id="MAN", name="Mancheli", color="#C9A227")
        self.team_b = Team.objects.create(category=self.category, team_id="OXF", name="Oxford", color="#1E4636")
        self.player_a = Player.objects.create(team=self.team_a, player_id="P_MAN_1", name="Joseph Muiruri", position="CM")
        self.player_b = Player.objects.create(team=self.team_b, player_id="P_OXF_1", name="Dennis Wanjiku", position="ST")

        self.fixture = Fixture.objects.create(
            category=self.category,
            fixture_id="F_EVAL_1",
            home_team=self.team_a,
            away_team=self.team_b,
            date="Sun, 25 Oct · 15:30",
            referee="Ref Kamau",
            played=True,
        )
        MatchEvent.objects.create(
            fixture=self.fixture,
            team=self.team_a,
            player=self.player_a,
            event_type="goal",
            minute=19,
            order=1,
        )
        MatchEvent.objects.create(
            fixture=self.fixture,
            team=self.team_b,
            player=self.player_b,
            event_type="goal",
            minute=64,
            order=2,
        )

    def test_golden_eval_builtin_engine_zero_imaginary_players(self):
        raw = compile_matchweek_json(self.category)
        with patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
            result, telemetry = generate_ai_matchweek_analysis(raw, return_telemetry=True)
        self.assertEqual(telemetry["grounding_result"], "pass")
        self.assertIn(result["mvp_of_the_week"]["name"], raw["all_verified_player_names"])

    @patch.dict(os.environ, {"GEMINI_API_KEY": "AIzaSyGoldenEvalKey1234567890abcdef"})
    @patch("tournaments.ai_report._call_gemini_api")
    def test_golden_eval_catches_wrong_team_and_fabricated_date(self, mock_gemini):
        raw = compile_matchweek_json(self.category)
        mock_gemini.return_value = (
            {
                "weekly_headline": "Derby Draw",
                "weekly_summary": "Balanced clash.",
                "tactical_trends": ["Midfield battle", "Set pieces", "Discipline"],
                "mvp_of_the_week": {
                    "name": "Joseph Muiruri",
                    "team": "Oxford",  # Wrong club! Registered to Mancheli
                    "rationale": "Ran the midfield.",
                },
                "daily_reports": [
                    {
                        "date": "Fri, 31 Dec 2099",  # Fabricated date!
                        "headline": "Ghost Matchday",
                        "narrative": "Never happened.",
                        "match_takeaways": [],
                    }
                ],
                "title_race_and_table_movement": "Level.",
                "disciplinary_and_fair_play_audit": "Clean.",
                "next_week_preview": "Big weekend.",
            },
            {"input_tokens": 700, "output_tokens": 210},
        )
        result, telemetry = generate_ai_matchweek_analysis(raw, return_telemetry=True)
        self.assertEqual(telemetry["grounding_result"], "mismatch_corrected")
        self.assertEqual(result["mvp_of_the_week"]["team"], "Mancheli")
        self.assertGreaterEqual(telemetry["grounding_details"]["mismatches_count"], 2)
        for rep in result["daily_reports"]:
            self.assertNotEqual(rep["date"], "Fri, 31 Dec 2099")

    @patch.dict(os.environ, {"GEMINI_API_KEY": "AIzaSyGoldenEvalKey1234567890abcdef"})
    @patch("tournaments.ai_report._call_gemini_api", return_value=({"unexpected": True}, {"input_tokens": 100, "output_tokens": 20}))
    def test_golden_eval_malformed_llm_schema_falls_back_safely(self, _mock_gemini):
        raw = compile_matchweek_json(self.category)
        result, telemetry = generate_ai_matchweek_analysis(raw, return_telemetry=True)
        self.assertEqual(telemetry["engine_used"], "builtin_fallback")
        self.assertEqual(telemetry["status"], "fallback")
        self.assertIn("weekly_headline", result)
        self.assertIn(result["mvp_of_the_week"]["name"], raw["all_verified_player_names"])
