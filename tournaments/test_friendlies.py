from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from tournaments.models import FriendlyFixture


class FriendlyFixtureTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("coach_admin", "coach@example.com", "AdminPass123!")
        self.regular_user = User.objects.create_user("fan_user", "fan@example.com", "UserPass123!")
        self.client = APIClient()

    def test_public_read_and_admin_crud_with_record_summary(self):
        url = "/api/friendlies/"

        # Public GET works
        res_public = self.client.get(url)
        self.assertEqual(res_public.status_code, 200)
        self.assertEqual(res_public.data["summary"]["total"], 0)

        # Unauthenticated and non-admin POST blocked
        payload = {
            "match_type": "external",
            "age_group": "u15",
            "title": "Youth Friendly",
            "home_team_name": "Ruiru Titans U15",
            "away_team_name": "Thika Youth FC",
            "match_date": "2026-12-14",
            "kickoff_time": "10:30",
            "venue": "Thoome Pri.",
        }
        self.assertIn(self.client.post(url, payload, format="json").status_code, (401, 403))
        self.client.force_authenticate(user=self.regular_user)
        self.assertIn(self.client.post(url, payload, format="json").status_code, (401, 403))

        # Admin creates external + internal friendlies
        self.client.force_authenticate(user=self.admin)
        res_ext = self.client.post(url, payload, format="json")
        self.assertEqual(res_ext.status_code, 201)
        ext_id = res_ext.data["fixture"]["id"]

        res_int = self.client.post(
            url,
            {
                "match_type": "internal",
                "age_group": "all",
                "title": "Internal Test Match",
                "home_team_name": "Mancheli",
                "away_team_name": "Kimbo United",
                "home_team_id": "MAN",
                "away_team_id": "KIM",
                "match_date": "2026-12-16",
            },
            format="json",
        )
        self.assertEqual(res_int.status_code, 201)

        # Admin records result & events on external friendly
        res_patch = self.client.patch(
            f"{url}{ext_id}/",
            {
                "status": "completed",
                "home_score": 3,
                "away_score": 1,
                "events": [
                    {"type": "goal", "side": "home", "player_name": "Kevin M.", "minute": "18"},
                    {"type": "yellow", "side": "away", "player_name": "Opponent #4", "minute": "55"},
                ],
                "notes": "Dominant high-press performance.",
            },
            format="json",
        )
        self.assertEqual(res_patch.status_code, 200)
        self.assertEqual(res_patch.data["fixture"]["status"], "completed")
        self.assertEqual(len(res_patch.data["fixture"]["events"]), 2)

        # Verify summary reflects 1 external win (3:1) and 1 upcoming internal match
        res_list = self.client.get(url)
        self.assertEqual(res_list.status_code, 200)
        summary = res_list.data["summary"]
        self.assertEqual(summary["total"], 2)
        self.assertEqual(summary["upcoming"], 1)
        self.assertEqual(summary["completed"], 1)
        self.assertEqual(summary["wins"], 1)
        self.assertEqual(summary["goals_for"], 3)
        self.assertEqual(summary["goals_against"], 1)

        # Filter by match_type=internal
        res_int_only = self.client.get(f"{url}?match_type=internal")
        self.assertEqual(len(res_int_only.data["fixtures"]), 1)
        self.assertEqual(res_int_only.data["fixtures"][0]["home_team_name"], "Mancheli")

        # Admin DELETE works
        res_del = self.client.delete(f"{url}{ext_id}/")
        self.assertEqual(res_del.status_code, 200)
        self.assertEqual(FriendlyFixture.objects.count(), 1)
