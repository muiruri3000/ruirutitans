from datetime import date

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from tournaments.models import Category, Player, PracticeMeasurement, Team
from tournaments.ultimate_team import FORMATIONS, MENTALITIES, build_ultimate_team_for_queryset


class UltimateTeamTests(TestCase):
    def setUp(self):
        self.cat = Category.objects.create(key="oct-nov", label="Oct/Nov League", mode="league", format="league")
        self.team = Team.objects.create(category=self.cat, team_id="mancheli", name="Mancheli")

        self.admin = User.objects.create_superuser("coach_admin", "coach@example.com", "AdminPass123!")
        self.regular_user = User.objects.create_user("regular_fan", "fan@example.com", "UserPass123!")
        self.client = APIClient()

        # Create a 7+ player U15 squad with clearly differentiated practice profiles
        # Reference date 2026-12-02: born 2011 -> age 15 (u15)
        u15_dob = date(2011, 4, 15)
        u13_dob = date(2014, 6, 10)

        self.gk = self._make_player(
            "U15-GK", "Keeper One", "GK", u15_dob,
            speed_m=20, speed_s=3.5, endurance=7.0, pa=20, pc=16, pos=9.0, def_ab=8.8, track=7.5, coach=8.5,
        )
        self.cb1 = self._make_player(
            "U15-CB1", "Rock Defender", "CB", u15_dob,
            speed_m=30, speed_s=4.5, endurance=7.5, pa=20, pc=15, pos=8.5, def_ab=9.5, track=9.0, coach=8.5,
        )
        self.cb2 = self._make_player(
            "U15-CB2", "Ball Playing CB", "CB", u15_dob,
            speed_m=30, speed_s=4.2, endurance=7.5, pa=30, pc=28, pos=8.5, def_ab=8.0, track=8.0, coach=8.5,
        )
        # Two competing central midfielders with opposite strengths:
        # 1) Attacking / Pace / Passing maestro (weak defense)
        self.cm_attack = self._make_player(
            "U15-CMA", "Attack Maestro", "CM", u15_dob,
            speed_m=30, speed_s=3.3, endurance=7.5, pa=40, pc=38, pos=9.2, def_ab=3.2, track=3.8, coach=8.0,
        )
        # 2) Defensive destroyer (low speed/passing, elite defending & tracking)
        self.cm_defend = self._make_player(
            "U15-CMD", "Iron Destroyer", "CM", u15_dob,
            speed_m=30, speed_s=5.0, endurance=8.0, pa=30, pc=17, pos=8.2, def_ab=9.7, track=9.6, coach=9.0,
        )
        self.lw = self._make_player(
            "U15-LW", "Speed Winger L", "LW", u15_dob,
            speed_m=30, speed_s=3.2, endurance=8.5, pa=25, pc=20, pos=8.0, def_ab=5.0, track=7.0, coach=7.5,
        )
        self.rw = self._make_player(
            "U15-RW", "Speed Winger R", "RW", u15_dob,
            speed_m=30, speed_s=3.3, endurance=8.2, pa=25, pc=21, pos=8.2, def_ab=5.2, track=7.2, coach=7.8,
        )
        self.st = self._make_player(
            "U15-ST", "Clinical Nine", "ST", u15_dob,
            speed_m=30, speed_s=3.4, endurance=7.8, pa=20, pc=16, pos=9.5, def_ab=4.0, track=5.5, coach=8.0,
        )
        # Unassessed U15 player
        self.u15_unassessed = Player.objects.create(
            category=self.cat,
            team=self.team,
            player_id="U15-UNRATED",
            name="Unrated Sub",
            position="CM",
            date_of_birth=u15_dob,
        )
        # Separate U13 player
        self.u13_star = self._make_player(
            "U13-ST", "U13 Prodigy", "ST", u13_dob,
            speed_m=30, speed_s=3.6, endurance=8.0, pa=25, pc=22, pos=8.8, def_ab=6.0, track=7.0, coach=9.0,
        )

    def _make_player(
        self, pid, name, pos_code, dob,
        *, speed_m, speed_s, endurance, pa, pc, pos, def_ab, track, coach,
    ):
        p = Player.objects.create(
            category=self.cat,
            team=self.team,
            player_id=pid,
            name=name,
            position=pos_code,
            date_of_birth=dob,
        )
        PracticeMeasurement.objects.create(
            player=p,
            session_date=date(2026, 12, 1),
            sprint_distance_m=speed_m,
            sprint_time_s=speed_s,
            endurance=endurance,
            passes_attempted=pa,
            passes_completed=pc,
            positioning=pos,
            defensive_ability=def_ab,
            tracking=track,
            coachability=coach,
            recorded_by="coach_admin",
        )
        return p

    def test_mentality_changes_selected_players(self):
        players = list(Player.objects.filter(is_active=True))
        m_map = {}
        for m in PracticeMeasurement.objects.all():
            m_map.setdefault(m.player_id, []).append(m)

        # In 7v7 2-3-1, there is exactly 1 central CM slot.
        # Attacking mentality should pick Attack Maestro; Defensive should pick Iron Destroyer!
        atk = build_ultimate_team_for_queryset(
            players, m_map,
            age_group="u15",
            formation_key="2-3-1",
            mentality_key="attacking",
            reference_date=date(2026, 12, 2),
        )
        dfn = build_ultimate_team_for_queryset(
            players, m_map,
            age_group="u15",
            formation_key="2-3-1",
            mentality_key="defensive",
            reference_date=date(2026, 12, 2),
        )

        atk_cm = next(s for s in atk["starters"] if s["slot_id"] == "CM")["player"]["player_pk"]
        dfn_cm = next(s for s in dfn["starters"] if s["slot_id"] == "CM")["player"]["player_pk"]
        self.assertEqual(atk_cm, self.cm_attack.id)
        self.assertEqual(dfn_cm, self.cm_defend.id)

        # GK slot must always go to natural goalkeeper
        atk_gk = next(s for s in atk["starters"] if s["slot_id"] == "GK")["player"]["player_pk"]
        self.assertEqual(atk_gk, self.gk.id)

    def test_age_group_isolation_and_unassessed_toggle(self):
        players = list(Player.objects.filter(is_active=True))
        m_map = {}
        for m in PracticeMeasurement.objects.all():
            m_map.setdefault(m.player_id, []).append(m)

        u13 = build_ultimate_team_for_queryset(
            players, m_map,
            age_group="u13",
            formation_key="1-2-1",
            mentality_key="balanced",
            reference_date=date(2026, 12, 2),
        )
        self.assertEqual(u13["pool_summary"]["total_in_group"], 1)
        filled_pks = [s["player"]["player_pk"] for s in u13["starters"] if s["player"]]
        self.assertEqual(filled_pks, [self.u13_star.id])

        # With include_unassessed=False, u15_unassessed should not appear in starters or bench
        u15_only_assessed = build_ultimate_team_for_queryset(
            players, m_map,
            age_group="u15",
            formation_key="2-3-1",
            mentality_key="balanced",
            include_unassessed=False,
            reference_date=date(2026, 12, 2),
        )
        all_pks = {s["player"]["player_pk"] for s in u15_only_assessed["starters"] if s["player"]}
        all_pks.update(b["player_pk"] for b in u15_only_assessed["bench"])
        self.assertNotIn(self.u15_unassessed.id, all_pks)

    def test_api_permissions_locking_and_exclusions(self):
        url = "/api/admin/ultimate-team/"

        # Unauthenticated and non-admin blocked
        self.assertIn(self.client.get(url).status_code, (401, 403))
        self.client.force_authenticate(user=self.regular_user)
        self.assertIn(self.client.get(url).status_code, (401, 403))

        # Admin succeeds with locking and exclusions
        self.client.force_authenticate(user=self.admin)
        res = self.client.get(
            f"{url}?age_group=u15&formation=2-3-1&mentality=attacking"
            f"&lock=CM:{self.cm_defend.id}&exclude={self.st.id}"
        )
        self.assertEqual(res.status_code, 200)
        data = res.data
        self.assertEqual(data["status"], "success")
        self.assertEqual(data["formation_meta"]["key"], "2-3-1")
        self.assertEqual(data["mentality_meta"]["key"], "attacking")
        self.assertEqual(len(data["starters"]), 7)

        # Locked CM must be cm_defend even under attacking mentality
        cm_slot = next(s for s in data["starters"] if s["slot_id"] == "CM")
        self.assertEqual(cm_slot["player"]["player_pk"], self.cm_defend.id)
        self.assertTrue(cm_slot["is_locked"])

        # Excluded ST must not be in starters or bench
        starter_pks = {s["player"]["player_pk"] for s in data["starters"] if s["player"]}
        bench_pks = {b["player_pk"] for b in data["bench"]}
        self.assertNotIn(self.st.id, starter_pks)
        self.assertNotIn(self.st.id, bench_pks)
        self.assertEqual(data["pool_summary"]["excluded_count"], 1)

        # Verify metadata lists all defined formations and mentalities
        self.assertEqual(len(data["available_formations"]), len(FORMATIONS))
        self.assertEqual(len(data["available_mentalities"]), len(MENTALITIES))

    def test_dashboard_preferred_positions_and_positional_subs(self):
        # Give lw a dashboard preference for RW and left foot (inverted winger in attacking)
        self.lw.position = ""
        self.lw.preferred_positions = ["RW"]
        self.lw.active_foot = "left"
        self.lw.save()

        # Give rw a dashboard preference for LW and right foot
        self.rw.position = ""
        self.rw.preferred_positions = ["LW"]
        self.rw.active_foot = "right"
        self.rw.save()

        # Add a reserve goalkeeper for bench GK cover
        u15_dob = date(2011, 4, 15)
        backup_gk = self._make_player(
            "U15-GK2", "Backup Keeper", "GK", u15_dob,
            speed_m=20, speed_s=3.8, endurance=6.5, pa=15, pc=11, pos=7.5, def_ab=7.4, track=6.5, coach=8.0,
        )
        backup_gk.preferred_positions = ["GK"]
        backup_gk.save()

        players = list(Player.objects.filter(is_active=True))
        m_map = {}
        for m in PracticeMeasurement.objects.all():
            m_map.setdefault(m.player_id, []).append(m)

        res = build_ultimate_team_for_queryset(
            players, m_map,
            age_group="u15",
            formation_key="2-3-1",
            mentality_key="attacking",
            reference_date=date(2026, 12, 2),
        )

        # Dashboard preferred_positions should place self.lw at RW and self.rw at LW
        rw_slot = next(s for s in res["starters"] if s["slot_id"] == "RW")
        lw_slot = next(s for s in res["starters"] if s["slot_id"] == "LW")
        self.assertEqual(rw_slot["player"]["player_pk"], self.lw.id)
        self.assertEqual(rw_slot["fit_type"], "preferred")
        self.assertEqual(lw_slot["player"]["player_pk"], self.rw.id)
        self.assertEqual(lw_slot["fit_type"], "preferred")

        # Bench should include backup GK as GK Cover and non-starters with sub_category + can_cover_slots
        self.assertGreaterEqual(len(res["bench"]), 2)
        gk_sub = next((b for b in res["bench"] if b["player_pk"] == backup_gk.id), None)
        self.assertIsNotNone(gk_sub)
        self.assertEqual(gk_sub["sub_category"], "GK Cover")
        self.assertIn("GK", gk_sub["can_cover_slots"])

