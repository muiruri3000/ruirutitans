from datetime import date

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from mcp_server.auth import VerifiedActor
from mcp_server.schemas import GetPracticePerformanceInput
from mcp_server.tools.tournaments_tools import get_practice_performance_handler
from tournaments.models import Category, Player, PracticeMeasurement, Team
from tournaments.practices import (
    build_player_practice_analytics,
    calculate_player_age,
    categorize_age_group,
    compute_passing_rate,
    compute_sprint_speed,
)


class PracticesTests(TestCase):
    def setUp(self):
        self.cat = Category.objects.create(key="oct-nov", label="Oct/Nov League", mode="league", format="league")
        self.team = Team.objects.create(category=self.cat, team_id="mancheli", name="Mancheli")

        # Reference year 2026: ages 12 (u13), 15 (u15), 20 (u21), 28 (wazae), None (unassigned)
        self.p_u13 = Player.objects.create(
            category=self.cat, team=self.team, player_id="P-U13", name="Junior Kid", date_of_birth=date(2014, 5, 1)
        )
        self.p_u15 = Player.objects.create(
            category=self.cat, team=self.team, player_id="P-U15", name="Youth Star", date_of_birth=date(2011, 3, 10)
        )
        self.p_u21 = Player.objects.create(
            category=self.cat, team=self.team, player_id="P-U21", name="Academy Mid", date_of_birth=date(2006, 1, 15)
        )
        self.p_wazae = Player.objects.create(
            category=self.cat, team=self.team, player_id="P-WAZAE", name="Veteran Capt", date_of_birth=date(1998, 2, 20)
        )
        self.p_nodob = Player.objects.create(
            category=self.cat, team=self.team, player_id="P-NODOB", name="No DOB Player", date_of_birth=None
        )

        self.admin = User.objects.create_superuser("coach_admin", "coach@example.com", "AdminPass123!")
        self.regular_user = User.objects.create_user("regular_fan", "fan@example.com", "UserPass123!")
        self.client = APIClient()

    def test_age_group_categorization(self):
        ref = date(2026, 12, 2)
        self.assertEqual(categorize_age_group(calculate_player_age(self.p_u13.date_of_birth, ref))["key"], "u13")
        self.assertEqual(categorize_age_group(calculate_player_age(self.p_u15.date_of_birth, ref))["key"], "u15")
        self.assertEqual(categorize_age_group(calculate_player_age(self.p_u21.date_of_birth, ref))["key"], "u21")
        self.assertEqual(categorize_age_group(calculate_player_age(self.p_wazae.date_of_birth, ref))["key"], "wazae")
        self.assertEqual(categorize_age_group(calculate_player_age(self.p_nodob.date_of_birth, ref))["key"], "unassigned")

    def test_passing_rate_and_subsequent_progression(self):
        self.assertEqual(compute_passing_rate(40, 32), 80.0)
        self.assertEqual(compute_passing_rate(0, 0), 0.0)
        self.assertEqual(compute_sprint_speed(30, 4.0), 27.0)
        self.assertEqual(compute_sprint_speed(0, 4.0), 0.0)

        m1 = PracticeMeasurement.objects.create(
            player=self.p_u21,
            session_date=date(2026, 12, 1),
            sprint_distance_m=30.0,
            sprint_time_s=4.5,
            endurance=6.0,
            passes_attempted=20,
            passes_completed=12,
            positioning=6.0,
            defensive_ability=4.5,
            tracking=5.0,
            coachability=8.0,
            recorded_by="coach_admin",
        )
        self.assertEqual(m1.top_speed, 24.0)
        self.assertEqual(m1.passing_rate, 60.0)
        self.assertEqual(m1.tracking, 5.0)

        m2 = PracticeMeasurement.objects.create(
            player=self.p_u21,
            session_date=date(2026, 12, 2),
            sprint_distance_m=30.0,
            sprint_time_s=4.0,
            endurance=7.5,
            passes_attempted=25,
            passes_completed=20,
            positioning=7.0,
            defensive_ability=5.0,
            tracking=7.5,
            coachability=8.5,
            recorded_by="coach_admin",
        )
        self.assertEqual(m2.top_speed, 27.0)
        self.assertEqual(m2.passing_rate, 80.0)
        self.assertEqual(m2.tracking, 7.5)
        self.assertGreater(m2.overall_score, m1.overall_score)

        analytics = build_player_practice_analytics(self.p_u21, [m1, m2], reference_date=date(2026, 12, 2))
        self.assertEqual(analytics["age_group"], "u21")
        self.assertEqual(analytics["trend"], "improving")
        self.assertGreater(analytics["overall_delta"], 0)
        self.assertTrue(any(i["metric"] == "passing_rate" for i in analytics["improvements"]))
        self.assertTrue(any(i["metric"] == "tracking" for i in analytics["improvements"]))
        self.assertTrue(any(a["metric"] == "defensive_ability" for a in analytics["areas_of_improvement"]))

    def test_admin_only_api_and_mcp_tool(self):
        url = "/api/admin/practices/"

        # Unauthenticated and non-staff blocked
        self.assertIn(self.client.get(url).status_code, (401, 403))
        self.client.force_authenticate(user=self.regular_user)
        self.assertIn(self.client.get(url).status_code, (401, 403))

        # Admin POST creates measurement and returns analytics
        self.client.force_authenticate(user=self.admin)
        res_post = self.client.post(
            url,
            {
                "player_pk": self.p_wazae.id,
                "session_date": "2026-12-01",
                "session_title": "Conditioning",
                "sprint_distance_m": 40.0,
                "sprint_time_s": 5.0,
                "endurance": 8.0,
                "passes_attempted": 30,
                "passes_completed": 27,
                "positioning": 8.5,
                "defensive_ability": 8.0,
                "tracking": 8.5,
                "coachability": 9.0,
                "notes": "Strong leadership in drills.",
            },
            format="json",
        )
        self.assertEqual(res_post.status_code, 201)
        m_id = res_post.data["measurement"]["id"]
        self.assertEqual(res_post.data["measurement"]["passing_rate"], 90.0)
        self.assertEqual(res_post.data["measurement"]["tracking"], 8.5)
        self.assertEqual(res_post.data["player_analytics"]["age_group"], "wazae")

        # Admin GET filtered by age_group=wazae
        res_get = self.client.get(f"{url}?age_group=wazae")
        self.assertEqual(res_get.status_code, 200)
        self.assertEqual(res_get.data["age_group_counts"]["wazae"], 1)
        self.assertEqual(len(res_get.data["players"]), 1)
        self.assertEqual(res_get.data["players"][0]["name"], "Veteran Capt")

        # MCP handler returns the practice summary
        actor = VerifiedActor(user=self.admin, role="admin", jti="test-jti", token_claims={})
        mcp_out = get_practice_performance_handler(
            actor,
            GetPracticePerformanceInput(age_group="wazae"),
        )
        self.assertEqual(mcp_out.assessed_players, 1)
        self.assertEqual(mcp_out.players[0].age_group, "wazae")
        self.assertEqual(mcp_out.players[0].latest_passing_rate, 90.0)
        self.assertEqual(mcp_out.players[0].latest_tracking, 8.5)

        # Admin DELETE removes measurement
        res_del = self.client.delete(f"{url}{m_id}/")
        self.assertEqual(res_del.status_code, 200)
        self.assertEqual(PracticeMeasurement.objects.count(), 0)

    def test_multi_admin_panel_assessment_up_to_five_and_averaging(self):
        url = "/api/admin/practices/"
        self.client.force_authenticate(user=self.admin)

        # 1. Batch submit 3 admins at once for the same player & date -> consolidated into ONE record
        res1 = self.client.post(
            url,
            {
                "player_pk": self.p_u15.id,
                "session_date": "2026-12-04",
                "session_title": "Panel Assessment",
                "panel_assessments": [
                    {
                        "assessor": "Coach A",
                        "sprint_distance_m": 30,
                        "sprint_time_s": 4.0,  # 27.0 km/h
                        "endurance": 6.0,
                        "passes_attempted": 20,
                        "passes_completed": 14,  # 70%
                        "positioning": 6.0,
                        "defensive_ability": 6.0,
                        "tracking": 6.0,
                        "tackling": 6.0,
                        "coachability": 7.0,
                        "notes": "Good hustle",
                    },
                    {
                        "assessor": "Coach B",
                        "sprint_distance_m": 30,
                        "sprint_time_s": 3.6,  # 30.0 km/h
                        "endurance": 8.0,
                        "passes_attempted": 20,
                        "passes_completed": 16,  # 80%
                        "positioning": 8.0,
                        "defensive_ability": 8.0,
                        "tracking": 8.0,
                        "tackling": 8.0,
                        "coachability": 8.0,
                        "notes": "Sharp turns",
                    },
                    {
                        "assessor": "Coach C",
                        "sprint_distance_m": 30,
                        "sprint_time_s": 3.2727,  # ~33.0 km/h
                        "endurance": 10.0,
                        "passes_attempted": 20,
                        "passes_completed": 18,  # 90%
                        "positioning": 10.0,
                        "defensive_ability": 10.0,
                        "tracking": 10.0,
                        "tackling": 10.0,
                        "coachability": 9.0,
                    },
                ],
            },
            format="json",
        )
        self.assertEqual(res1.status_code, 201)
        self.assertEqual(PracticeMeasurement.objects.filter(player=self.p_u15).count(), 1)
        m_data = res1.data["measurement"]
        m_id = m_data["id"]
        self.assertEqual(m_data["assessors_count"], 3)
        self.assertEqual(m_data["endurance"], 8.0)
        self.assertEqual(m_data["passing_rate"], 80.0)
        self.assertEqual(m_data["positioning"], 8.0)
        self.assertEqual(m_data["defensive_ability"], 8.0)
        self.assertEqual(m_data["tracking"], 8.0)
        self.assertEqual(m_data["tackling"], 8.0)
        self.assertEqual(m_data["coachability"], 8.0)

        # 2. 4th and 5th admins submit separately for the same player & date -> merged into the SAME record
        for name, score in (("Coach D", 9.0), ("Coach E", 7.0)):
            res_add = self.client.post(
                url,
                {
                    "player_pk": self.p_u15.id,
                    "session_date": "2026-12-04",
                    "assessor": name,
                    "sprint_distance_m": 30,
                    "sprint_time_s": 4.0,
                    "endurance": score,
                    "passes_attempted": 20,
                    "passes_completed": 16,
                    "positioning": score,
                    "defensive_ability": score,
                    "tracking": score,
                    "coachability": score,
                },
                format="json",
            )
            self.assertEqual(res_add.status_code, 200)
            self.assertTrue(res_add.data["merged_into_existing"])

        self.assertEqual(PracticeMeasurement.objects.filter(player=self.p_u15).count(), 1)
        m = PracticeMeasurement.objects.get(id=m_id)
        self.assertEqual(len(m.panel_assessments), 5)
        # (6 + 8 + 10 + 9 + 7) / 5 = 8.0
        self.assertEqual(m.endurance, 8.0)

        # 3. 6th distinct admin is rejected (max 5 admins)
        res_sixth = self.client.post(
            url,
            {
                "player_pk": self.p_u15.id,
                "session_date": "2026-12-04",
                "assessor": "Coach F",
                "sprint_distance_m": 30,
                "sprint_time_s": 4.0,
                "endurance": 8.0,
                "passes_attempted": 20,
                "passes_completed": 16,
                "positioning": 8.0,
                "defensive_ability": 8.0,
                "tracking": 8.0,
                "coachability": 8.0,
            },
            format="json",
        )
        self.assertEqual(res_sixth.status_code, 400)
        self.assertIn("5", res_sixth.data["error"])

        # 4. Removing one assessor recalculates remaining 4-admin average
        res_rm = self.client.delete(f"{url}{m_id}/?assessor=Coach%20A")
        self.assertEqual(res_rm.status_code, 200)
        self.assertEqual(res_rm.data["measurement"]["assessors_count"], 4)
        # (8 + 10 + 9 + 7) / 4 = 8.5
        self.assertEqual(res_rm.data["measurement"]["endurance"], 8.5)

