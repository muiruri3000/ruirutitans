from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from mcp_server.auth import VerifiedActor
from mcp_server.schemas import GetSeasonPredictionsInput, GetTeamProjectionsInput
from mcp_server.tools.tournaments_tools import (
    get_season_predictions_handler,
    get_team_projections_handler,
)
from tournaments.models import Category, Fixture, MatchEvent, Player, SeasonPrediction, Team
from tournaments.predictions import evaluate_prediction, get_category_actual_summary


class SeasonPredictionTests(TestCase):
    def setUp(self):
        self.cat = Category.objects.create(
            key="oct-nov",
            label="Oct/Nov League",
            mode="league",
            format="league",
        )
        self.t1 = Team.objects.create(category=self.cat, team_id="mancheli", name="Mancheli")
        self.t2 = Team.objects.create(category=self.cat, team_id="masters", name="Masters")
        self.t3 = Team.objects.create(category=self.cat, team_id="strikers", name="Super Strikers")
        self.t4 = Team.objects.create(category=self.cat, team_id="blackhawk", name="Black Hawk")
        self.t5 = Team.objects.create(category=self.cat, team_id="oxford", name="Oxford")
        self.t6 = Team.objects.create(category=self.cat, team_id="exmilitary", name="ExMilitary FC")

        self.p_aizo = Player.objects.create(
            category=self.cat,
            team=self.t1,
            player_id="P-AIZO",
            name="Aizo",
            username="aizo",
        )
        self.p_other = Player.objects.create(
            category=self.cat,
            team=self.t2,
            player_id="P-OTHER",
            name="Brian",
            username="brian",
        )

        # Create completed fixtures producing order: Mancheli, Masters, Super Strikers, Black Hawk, Oxford, ExMilitary FC
        f1 = Fixture.objects.create(
            category=self.cat,
            fixture_id="F1",
            home_team=self.t1,
            away_team=self.t6,
            played=True,
        )
        for i in range(3):
            MatchEvent.objects.create(
                fixture=f1, team=self.t1, player=self.p_aizo, event_type="goal", order=i
            )

        f2 = Fixture.objects.create(
            category=self.cat,
            fixture_id="F2",
            home_team=self.t2,
            away_team=self.t5,
            played=True,
        )
        MatchEvent.objects.create(
            fixture=f2, team=self.t2, player=self.p_other, event_type="goal", order=0
        )

        f3 = Fixture.objects.create(
            category=self.cat,
            fixture_id="F3",
            home_team=self.t3,
            away_team=self.t4,
            played=True,
        )
        # 0-0 draw between Super Strikers and Black Hawk (both 1 pt; Super Strikers ahead alphabetically/tiebreak)
        self.assertEqual(f3.score, (0, 0))

        self.admin = User.objects.create_superuser("admin_pred", "admin@example.com", "AdminPass123!")
        self.client = APIClient()

    def test_evaluate_prediction_perfect_and_partial(self):
        actual = get_category_actual_summary(self.cat)
        self.assertTrue(actual["all_fixtures_played"])
        self.assertEqual(actual["actual_champion"], "Mancheli")
        self.assertEqual(actual["actual_top_scorers"][0]["player_name"], "Aizo")

        perfect = evaluate_prediction(
            actual,
            predicted_standings=[
                "Mancheli",
                "Masters",
                "Super Strikers",
                "Black Hawk",
                "Oxford",
                "ExMilitary FC",
            ],
            predicted_top_scorer="Aizo",
        )
        self.assertTrue(perfect["champion_correct"])
        self.assertEqual(perfect["top_four_hit_count"], 4)
        self.assertEqual(perfect["bottom_two_hit_count"], 2)
        self.assertTrue(perfect["top_scorer_correct"])
        self.assertEqual(perfect["mean_absolute_rank_error"], 0.0)
        self.assertEqual(perfect["overall_accuracy_score"], 100.0)

        partial = evaluate_prediction(
            actual,
            predicted_standings=[
                "Masters",
                "Mancheli",
                "Oxford",
                "Super Strikers",
                "Black Hawk",
                "ExMilitary FC",
            ],
            predicted_top_scorer="Brian",
        )
        self.assertFalse(partial["champion_correct"])
        self.assertFalse(partial["top_scorer_correct"])
        self.assertEqual(partial["top_four_hit_count"], 3)
        self.assertEqual(partial["bottom_two_hit_count"], 1)
        self.assertGreater(partial["mean_absolute_rank_error"], 0.0)

    def test_api_list_create_and_delete_prediction(self):
        url = f"/api/categories/{self.cat.key}/predictions/"

        # Unauthenticated POST rejected
        res_unauth = self.client.post(
            url,
            {"predictor_name": "Guest", "predicted_champion": "Mancheli"},
            format="json",
        )
        self.assertEqual(res_unauth.status_code, 401)

        # Authenticated admin POST succeeds
        self.client.force_authenticate(user=self.admin)
        res_create = self.client.post(
            url,
            {
                "predictor_name": "Preseason Panel",
                "prediction_type": "preseason",
                "predicted_standings": [
                    "Mancheli",
                    "Masters",
                    "Super Strikers",
                    "Black Hawk",
                    "Oxford",
                    "ExMilitary FC",
                ],
                "predicted_top_scorer": "Aizo",
                "notes": "Mancheli favored for title.",
            },
            format="json",
        )
        self.assertEqual(res_create.status_code, 201)
        pred_id = res_create.data["prediction"]["id"]
        self.assertEqual(res_create.data["prediction"]["evaluation"]["overall_accuracy_score"], 100.0)

        # Public GET returns stored prediction + evaluation
        self.client.force_authenticate(user=None)
        res_list = self.client.get(url)
        self.assertEqual(res_list.status_code, 200)
        self.assertEqual(res_list.data["count"], 1)
        self.assertEqual(res_list.data["actual"]["actual_champion"], "Mancheli")

        # Admin DELETE removes prediction
        self.client.force_authenticate(user=self.admin)
        res_del = self.client.delete(f"{url}{pred_id}/")
        self.assertEqual(res_del.status_code, 200)
        self.assertEqual(SeasonPrediction.objects.count(), 0)

    def test_mcp_predictions_and_projections_handlers(self):
        SeasonPrediction.objects.create(
            category=self.cat,
            predictor_name="Club Panel",
            prediction_type="preseason",
            predicted_standings=["Mancheli", "Masters", "Super Strikers", "Black Hawk", "Oxford", "ExMilitary FC"],
            predicted_top_scorer="Aizo",
        )
        actor = VerifiedActor(user=self.admin, role="admin", jti="test-jti", token_claims={})

        # Stored + ad-hoc evaluation via MCP
        out = get_season_predictions_handler(
            actor,
            GetSeasonPredictionsInput(
                category_key=self.cat.key,
                ad_hoc_standings=["Masters", "Mancheli", "Super Strikers", "Black Hawk", "Oxford", "ExMilitary FC"],
                ad_hoc_top_scorer="Aizo",
            ),
        )
        self.assertEqual(len(out.stored_predictions), 1)
        self.assertEqual(out.stored_predictions[0].evaluation.overall_accuracy_score, 100.0)
        self.assertIsNotNone(out.ad_hoc_evaluation)
        self.assertFalse(out.ad_hoc_evaluation.champion_correct)
        self.assertTrue(out.ad_hoc_evaluation.top_scorer_correct)

        # Team projections via MCP
        proj_out = get_team_projections_handler(
            actor,
            GetTeamProjectionsInput(category_key=self.cat.key),
        )
        self.assertEqual(len(proj_out.teams), 6)
        self.assertEqual(proj_out.teams[0].team_name, "Mancheli")
        self.assertEqual(proj_out.teams[0].current_rank, 1)
        self.assertEqual(proj_out.teams[0].champion_probability, 100.0)

    def test_league_auto_completes_when_all_fixtures_played(self):
        from tournaments.services import sync_league_completion_status

        cat2 = Category.objects.create(key="auto-end-league", label="Auto End League", mode="league", format="league")
        ta = Team.objects.create(category=cat2, team_id="ta", name="Alpha FC")
        tb = Team.objects.create(category=cat2, team_id="tb", name="Beta FC")
        pa = Player.objects.create(category=cat2, team=ta, player_id="PA1", name="Alpha Striker")

        f_done = Fixture.objects.create(category=cat2, fixture_id="AE1", home_team=ta, away_team=tb, played=True)
        MatchEvent.objects.create(fixture=f_done, team=ta, player=pa, event_type="goal", order=0)
        f_rem = Fixture.objects.create(category=cat2, fixture_id="AE2", home_team=tb, away_team=ta, played=False)

        # Still has 1 unplayed fixture -> remains active
        self.assertFalse(sync_league_completion_status(cat2))
        cat2.refresh_from_db()
        self.assertFalse(cat2.is_ended)

        # Submit final fixture result -> auto-marks completed with champion & runner-up
        f_rem.played = True
        f_rem.save(update_fields=["played"])
        self.assertTrue(sync_league_completion_status(cat2))
        cat2.refresh_from_db()
        self.assertTrue(cat2.is_ended)
        self.assertIsNotNone(cat2.ended_at)
        self.assertEqual(cat2.champion_team, "Alpha FC")
        self.assertEqual(cat2.runner_up_team, "Beta FC")
