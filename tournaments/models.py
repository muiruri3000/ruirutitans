import re
from django.db import models
from django.db.models import Q
from django.utils.text import slugify


_MONTH_MAP = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}


def parse_fixture_date_key(date_str):
    """
    Parses a fixture date string into a chronological comparison tuple:
    (has_no_valid_date, year, month, day, hour, minute)
    so dated fixtures always sort chronologically from earliest to latest,
    and 'TBD' / 'Upcoming Weekend' fixtures sort at the end.
    """
    if not date_str:
        return (1, 9999, 99, 99, 99, 99)
    s = str(date_str).strip()
    if not s or s.upper().startswith("TBD") or "upcoming" in s.lower():
        return (1, 9999, 99, 99, 99, 99)

    # Extract time HH:MM if present
    time_match = re.search(r"(\d{1,2}):(\d{2})", s)
    hour = int(time_match.group(1)) if time_match else 0
    minute = int(time_match.group(2)) if time_match else 0

    # 1. ISO date: YYYY-MM-DD
    iso_match = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
    if iso_match:
        return (0, int(iso_match.group(1)), int(iso_match.group(2)), int(iso_match.group(3)), hour, minute)

    # 2. Day + Month name (e.g. 'Wed, 21 Oct · 17:10' or '21 Oct 2026')
    dm_match = re.search(r"\b(\d{1,2})\s+([A-Za-z]{3})[a-z]*\b(?:\s+(\d{4}))?", s)
    if dm_match:
        day = int(dm_match.group(1))
        mon = _MONTH_MAP.get(dm_match.group(2).lower(), 0)
        yr = int(dm_match.group(3)) if dm_match.group(3) else 2026
        if mon:
            return (0, yr, mon, day, hour, minute)

    # 3. Month name + Day (e.g. 'Aug 12' or 'Oct 21, 2026')
    md_match = re.search(r"\b([A-Za-z]{3})[a-z]*\s+(\d{1,2})\b(?:,?\s*(\d{4}))?", s)
    if md_match:
        mon = _MONTH_MAP.get(md_match.group(1).lower(), 0)
        day = int(md_match.group(2))
        yr = int(md_match.group(3)) if md_match.group(3) else 2026
        if mon:
            return (0, yr, mon, day, hour, minute)

    return (1, 9999, 99, 99, hour, minute)


def fixture_sort_key(f):
    """
    Sort key for Fixture instances or fixture dicts ensuring chronological date ordering first,
    followed by sequential tie-breakers:
    1. Chronological date & kickoff time (parsed from `date`)
    2. round_index if defined (or round if dict)
    3. numeric sequence extracted from fixture_id (e.g. 'F3' -> 3, 'KO-R2-T1' -> (2, 1))
    4. database id (or 0)
    """
    raw_date = getattr(f, "date", None) if not isinstance(f, dict) else f.get("date")
    date_key = parse_fixture_date_key(raw_date)

    fid = getattr(f, "fixture_id", None) or (f.get("id") if isinstance(f, dict) else "") or ""
    nums = [int(n) for n in re.findall(r'\d+', str(fid))]
    primary_num = nums[0] if nums else 999999

    r_idx = getattr(f, "round_index", None) if not isinstance(f, dict) else f.get("round_index", f.get("round"))
    if r_idx is None:
        r_idx = primary_num

    db_id = getattr(f, "id", 0) if not isinstance(f, dict) else f.get("db_id", 0)
    return (date_key, r_idx, nums or [999999], db_id)


class GlobalSettings(models.Model):
    active_category_key = models.CharField(max_length=64, default="open")
    homepage_data = models.JSONField(default=dict, blank=True)

    class Meta:
        verbose_name = "Global Tournament Setting"
        verbose_name_plural = "Global Tournament Settings"

    def __str__(self):
        return f"Active Category: {self.active_category_key}"


class Category(models.Model):
    MODE_CHOICES = [
        ("league", "League (Round Robin)"),
        ("cup", "Cup (Groups + Knockout)"),
    ]
    FORMAT_CHOICES = [
        ("single", "Single Round-Robin"),
        ("double", "Double Round-Robin"),
    ]

    key = models.SlugField(max_length=64, unique=True, primary_key=True)
    label = models.CharField(max_length=128)
    mode = models.CharField(max_length=16, choices=MODE_CHOICES, default="league")
    format = models.CharField(max_length=16, choices=FORMAT_CHOICES, default="double")
    note = models.TextField(blank=True, default="")
    schedule_time = models.CharField(max_length=16, default="18:00")
    schedule_days = models.JSONField(default=dict, blank=True)
    group_letters = models.JSONField(default=list, blank=True)
    group_of = models.JSONField(default=dict, blank=True)
    rounds_data = models.JSONField(default=list, blank=True, null=True)
    voting_team_size = models.PositiveSmallIntegerField(default=6)
    voting_max_picks = models.PositiveSmallIntegerField(default=2)
    voting_include_gk = models.BooleanField(default=True)
    tots_formation = models.CharField(max_length=64, blank=True, default="")
    tots_custom_lineup = models.JSONField(default=list, blank=True)
    transfer_window_open = models.BooleanField(default=True)
    is_ended = models.BooleanField(default=False)
    ended_at = models.DateTimeField(null=True, blank=True)
    champion_team = models.CharField(max_length=128, blank=True, default="")
    runner_up_team = models.CharField(max_length=128, blank=True, default="")
    is_deleted = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Category / Tournament"
        verbose_name_plural = "Categories / Tournaments"
        ordering = ["key"]

    def __init__(self, *args, **kwargs):
        schedule = kwargs.pop("schedule", None)
        super().__init__(*args, **kwargs)
        if schedule is not None:
            self.schedule = schedule

    @property
    def schedule(self):
        days = self.schedule_days
        matches_per_day = 1
        start_date = None
        venue = "Thoome Pri."
        if isinstance(days, dict):
            if "matches_per_day" in days:
                matches_per_day = days.get("matches_per_day", 1)
            start_date = days.get("startDate") or days.get("start_date")
            venue = days.get("venue") or venue
            if "days" in days:
                days = days.get("days", days)
        res = {
            "time": self.schedule_time or "18:00",
            "days": days or {3: 1, 4: 1, 5: 1, 6: 1},
            "matches_per_day": matches_per_day,
            "venue": venue,
        }
        if start_date:
            res["startDate"] = start_date
            res["start_date"] = start_date
        return res

    @schedule.setter
    def schedule(self, val):
        if isinstance(val, dict):
            if "time" in val:
                self.schedule_time = val.get("time") or "18:00"
            days = val.get("days", {})
            mpd = val.get("matches_per_day") or val.get("fixtures_per_day")
            start_date = val.get("startDate") or val.get("start_date")
            venue = val.get("venue") or "Thoome Pri."
            data = {"days": days, "venue": venue}
            if mpd is not None:
                data["matches_per_day"] = int(mpd)
            if start_date:
                data["startDate"] = str(start_date)
                data["start_date"] = str(start_date)
            # Preserve existing duty_roster if not explicitly provided
            if isinstance(self.schedule_days, dict) and "duty_roster" in self.schedule_days:
                data["duty_roster"] = self.schedule_days["duty_roster"]
            if "duty_roster" in val:
                data["duty_roster"] = val["duty_roster"]
            elif "dutyRoster" in val:
                data["duty_roster"] = val["dutyRoster"]
            self.schedule_days = data

    def __str__(self):
        suffix = " [SOFT-DELETED]" if self.is_deleted else ""
        return f"{self.label} ({self.get_mode_display()}){suffix}"

    def to_state_dict(self):
        """Serialize category to match frontend state format."""
        teams_data = [t.to_dict() for t in self.teams.all().order_by("id")]
        referees_list = [r.name for r in self.referees.all().order_by("id")]

        schedule = self.schedule
        duty_roster = (self.schedule_days or {}).get("duty_roster", {})
        voting_config = {
            "team_size": self.voting_team_size or 6,
            "max_picks_per_position": self.voting_max_picks or 2,
            "include_gk": bool(self.voting_include_gk),
        }

        weekly_mvps_data = [m.to_dict() for m in self.weekly_mvps.all().order_by("week_number")]
        free_agents_data = [
            p.to_dict()
            for p in self.players.filter(team__isnull=True, is_unknown=False).order_by("id")
        ]

        if self.mode == "league":
            league_fixtures = list(self.fixtures.filter(phase="league"))
            league_fixtures.sort(key=fixture_sort_key)
            fixtures_data = [f.to_dict() for f in league_fixtures]
            return {
                "label": self.label,
                "mode": "league",
                "format": self.format,
                "note": self.note,
                "teams": teams_data,
                "freeAgents": free_agents_data,
                "fixtures": fixtures_data,
                "schedule": schedule,
                "dutyRoster": duty_roster,
                "referees": referees_list,
                "votingConfig": voting_config,
                "weeklyMvp": weekly_mvps_data,
                "transferWindowOpen": bool(getattr(self, "transfer_window_open", True)),
                "activeBans": [b.to_dict() for b in self.player_bans.filter(is_active=True)],
                "completedTransfers": [t.to_dict() for t in self.transfers.filter(status="approved")],
                "isEnded": bool(self.is_ended),
                "endedAt": self.ended_at.isoformat() if self.ended_at else None,
                "championTeam": self.champion_team or "",
                "runnerUpTeam": self.runner_up_team or "",
                "isDeleted": bool(self.is_deleted),
                "deletedAt": self.deleted_at.isoformat() if self.deleted_at else None,
            }
        else:
            # Cup mode: organize group fixtures and knockout rounds ordered by date
            group_fixtures = {}
            for letter in self.group_letters or []:
                g_list = list(self.fixtures.filter(phase="group", group_letter=letter))
                g_list.sort(key=fixture_sort_key)
                group_fixtures[letter] = [f.to_dict() for f in g_list]

            cup_list = list(self.fixtures.all())
            cup_list.sort(key=fixture_sort_key)
            all_cup_fixtures = [f.to_dict() for f in cup_list]

            return {
                "label": self.label,
                "mode": "cup",
                "teams": teams_data,
                "freeAgents": free_agents_data,
                "fixtures": all_cup_fixtures,
                "groupLetters": self.group_letters or [],
                "groupOf": self.group_of or {},
                "groupFixtures": group_fixtures,
                "rounds": self.rounds_data or None,
                "schedule": schedule,
                "dutyRoster": duty_roster,
                "referees": referees_list,
                "note": self.note,
                "votingConfig": voting_config,
                "weeklyMvp": weekly_mvps_data,
                "transferWindowOpen": bool(getattr(self, "transfer_window_open", True)),
                "activeBans": [b.to_dict() for b in self.player_bans.filter(is_active=True)],
                "completedTransfers": [t.to_dict() for t in self.transfers.filter(status="approved")],
                "isEnded": bool(self.is_ended),
                "endedAt": self.ended_at.isoformat() if self.ended_at else None,
                "championTeam": self.champion_team or "",
                "runnerUpTeam": self.runner_up_team or "",
                "isDeleted": bool(self.is_deleted),
                "deletedAt": self.deleted_at.isoformat() if self.deleted_at else None,
            }


class Team(models.Model):
    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name="teams")
    team_id = models.CharField(max_length=32)
    name = models.CharField(max_length=128)
    color = models.CharField(max_length=16, default="#2E5A8F")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("category", "team_id")
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.team_id})"

    def to_dict(self):
        players_data = [p.to_dict() for p in self.players.all().order_by("id")]
        return {
            "id": self.team_id,
            "name": self.name,
            "color": self.color,
            "players": players_data,
        }


def get_default_player_password_hash():
    """
    Returns an unusable Django password hash (prefixed with '!') so newly created
    player accounts never share a predictable default password.
    New accounts must be activated via an administrator-issued 4-digit activation code
    or an explicit password setup.
    """
    from django.contrib.auth.hashers import make_password
    return make_password(None)


class Player(models.Model):
    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name="players", null=True, blank=True)
    team = models.ForeignKey(Team, on_delete=models.SET_NULL, null=True, blank=True, related_name="players")
    player_id = models.CharField(max_length=64)
    name = models.CharField(max_length=128)
    first_name = models.CharField(max_length=64, blank=True, default="")
    surname = models.CharField(max_length=64, blank=True, default="")
    date_of_birth = models.DateField(null=True, blank=True)
    active_foot = models.CharField(
        max_length=16,
        blank=True,
        default="right",
        choices=[("left", "Left"), ("right", "Right"), ("both", "Both")],
    )
    preferred_positions = models.JSONField(default=list, blank=True)
    username = models.CharField(max_length=64, blank=True, default="")
    password = models.CharField(max_length=128, blank=True, default="")
    position = models.CharField(
        max_length=16,
        blank=True,
        default="",
        choices=[
            ("", "No position set"),
            ("GK", "Goalkeeper (GK)"),
            ("LB", "Left Back (LB)"),
            ("CB", "Center Back (CB)"),
            ("RB", "Right Back (RB)"),
            ("CDM", "Defensive Midfielder (CDM)"),
            ("CM", "Central Midfielder (CM)"),
            ("LW", "Left Winger (LW)"),
            ("RW", "Right Winger (RW)"),
            ("ST", "Striker (ST)"),
        ],
    )
    is_unknown = models.BooleanField(default=False)
    jersey_number = models.PositiveSmallIntegerField(null=True, blank=True)
    must_change_password = models.BooleanField(default=False)
    temp_code = models.CharField(max_length=16, blank=True, default="")
    temp_code_created_at = models.DateTimeField(null=True, blank=True)
    temp_code_attempts = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        unique_together = ("team", "player_id")
        ordering = ["is_unknown", "name"]
        indexes = [
            models.Index(fields=["category", "team"], name="player_cat_team_idx"),
            models.Index(fields=["category", "is_unknown"], name="player_cat_unkn_idx"),
            models.Index(fields=["team", "is_unknown"], name="player_team_unkn_idx"),
            models.Index(fields=["category", "is_active"], name="player_cat_act_idx"),
        ]

    def __str__(self):
        pos = f" [{self.position}]" if self.position else ""
        team_label = self.team.name if self.team else "Free Agent"
        return f"{self.name}{pos} ({self.player_id}) - {team_label}"

    @property
    def effective_category(self):
        return self.category or (self.team.category if self.team_id and self.team else None)

    def set_password(self, raw_password):
        from django.contrib.auth.hashers import make_password
        if raw_password:
            self.password = make_password(raw_password)
        else:
            self.password = make_password(None)

    def check_password(self, raw_password):
        from django.contrib.auth.hashers import check_password, is_password_usable
        if not self.password or not raw_password:
            return False
        if not is_password_usable(self.password):
            return False
        # Never allow the legacy predictable default password to authenticate
        if str(raw_password).strip() == "titans2026":
            return False
        # Detect standard Django password hashes
        if self.password.startswith("pbkdf2_") or self.password.startswith("argon2") or self.password.startswith("bcrypt"):
            return check_password(raw_password, self.password)
        # Support legacy plaintext passwords and automatically upgrade them to hash on verification
        if self.password == raw_password:
            self.set_password(raw_password)
            self.save(update_fields=["password"])
            return True
        return False

    def is_temp_code_valid(self, code, max_age_hours=24):
        import secrets
        from datetime import timedelta
        from django.utils import timezone
        if not self.temp_code or not code:
            return False
        if getattr(self, "temp_code_attempts", 0) >= 5:
            # Locked out after 5 failed attempts
            return False
        if self.temp_code_created_at:
            if timezone.now() > self.temp_code_created_at + timedelta(hours=max_age_hours):
                return False
        match = secrets.compare_digest(str(self.temp_code).strip(), str(code).strip())
        if not match:
            self.temp_code_attempts = getattr(self, "temp_code_attempts", 0) + 1
            if self.temp_code_attempts >= 5:
                # Lockout: invalidate code upon reaching attempt limit
                self.temp_code = ""
                self.temp_code_created_at = None
            if self.pk:
                Player.objects.filter(pk=self.pk).update(
                    temp_code_attempts=self.temp_code_attempts,
                    temp_code=self.temp_code,
                    temp_code_created_at=self.temp_code_created_at,
                )
            return False
        # Reset failed attempts counter on successful verification
        if getattr(self, "temp_code_attempts", 0) != 0:
            self.temp_code_attempts = 0
            if self.pk:
                Player.objects.filter(pk=self.pk).update(temp_code_attempts=0)
        return True

    def clear_temp_code(self):
        self.temp_code = ""
        self.temp_code_created_at = None
        self.temp_code_attempts = 0
        self.must_change_password = False

    def get_effective_permissions(self) -> dict:
        """
        Combines and returns all functional permissions/powers inherited inherently
        from all GroupRoles this player belongs to.
        """
        base = {k: False for k in CMS_PERMISSION_KEYS}
        try:
            for gr in self.group_roles.all():
                gr_perms = (
                    gr.get_effective_permissions()
                    if hasattr(gr, "get_effective_permissions")
                    else (gr.permissions if isinstance(gr.permissions, dict) else {})
                )
                for k in CMS_PERMISSION_KEYS:
                    if gr_perms.get(k):
                        base[k] = True
        except Exception:
            pass
        return base

    def get_group_roles_summary(self) -> list:
        """
        Returns a serializable summary list of group roles this player belongs to.
        """
        try:
            return [
                {
                    "id": gr.id,
                    "name": gr.name,
                    "description": gr.description,
                    "permissions": gr.get_effective_permissions(),
                }
                for gr in self.group_roles.all()
            ]
        except Exception:
            return []

    def save(self, *args, **kwargs):
        from django.contrib.auth.hashers import make_password
        # Keep category synced with assigned team when a team is present
        if self.team_id:
            self.category_id = self.team.category_id
        # Preserve permanent player_id once assigned, or assign a permanent unique ID on creation
        if self.pk:
            orig = Player.objects.filter(pk=self.pk).values_list("player_id", flat=True).first()
            if orig:
                self.player_id = orig
        if not self.player_id:
            if self.team_id:
                prefix = self.team.team_id.upper()
                if self.is_unknown:
                    self.player_id = f"{prefix}-UNK"
                else:
                    existing_ids = set(
                        Player.objects.filter(team=self.team).values_list("player_id", flat=True)
                    )
                    seq = 1
                    while f"{prefix}-P{seq}" in existing_ids:
                        seq += 1
                    self.player_id = f"{prefix}-P{seq}"
            else:
                prefix = "FA"
                if self.category_id:
                    existing_ids = set(
                        Player.objects.filter(
                            Q(category_id=self.category_id) | Q(team__category_id=self.category_id)
                        ).values_list("player_id", flat=True)
                    )
                else:
                    existing_ids = set(
                        Player.objects.filter(team__isnull=True).values_list("player_id", flat=True)
                    )
                seq = 1
                while f"{prefix}-P{seq}" in existing_ids:
                    seq += 1
                self.player_id = f"{prefix}-P{seq}"

        if self.first_name or self.surname:
            self.name = f"{self.first_name} {self.surname}".strip()
        elif self.name and not (self.first_name or self.surname):
            parts = self.name.strip().split(" ", 1)
            self.first_name = parts[0]
            self.surname = parts[1] if len(parts) > 1 else ""

        if isinstance(self.preferred_positions, list) and self.preferred_positions and not self.position:
            self.position = self.preferred_positions[0]

        if not self.is_unknown:
            if not self.username:
                base_slug = slugify(self.name).replace("-", "_") or self.player_id.lower().replace("-", "_")
                self.username = base_slug
            if not self.password or self.password == "titans2026":
                self.password = make_password(None)
                if not self.pk:
                    self.must_change_password = True
            elif not (
                self.password.startswith("!")
                or self.password.startswith("pbkdf2_")
                or self.password.startswith("argon2")
                or self.password.startswith("bcrypt")
            ):
                self.password = make_password(self.password)
        super().save(*args, **kwargs)

    @property
    def active_ban(self):
        if not self.pk:
            return None
        return self.disciplinary_bans.filter(is_active=True).first()

    @property
    def is_banned(self):
        return self.active_ban is not None

    def to_dict(self):
        default_uname = self.username or (
            slugify(self.name).replace("-", "_") if not self.is_unknown else ""
        )
        first_n = self.first_name or (self.name.split(" ", 1)[0] if self.name else "")
        sur_n = self.surname or (self.name.split(" ", 1)[1] if (self.name and " " in self.name) else "")
        res = {
            "id": self.player_id,
            "permanentId": self.player_id,
            "name": self.name,
            "firstName": first_n,
            "surname": sur_n,
            "dob": str(self.date_of_birth) if self.date_of_birth else "",
            "dateOfBirth": str(self.date_of_birth) if self.date_of_birth else "",
            "username": default_uname,
            "activeFoot": self.active_foot or "right",
            "preferredPositions": self.preferred_positions or ([self.position] if self.position else []),
            "position": self.position or (self.preferred_positions[0] if (isinstance(self.preferred_positions, list) and self.preferred_positions) else ""),
            "jerseyNumber": self.jersey_number,
            "mustChangePassword": bool(self.must_change_password),
            "isActive": bool(self.is_active),
            "isFreeAgent": self.team_id is None,
            "teamId": self.team.team_id if self.team_id and self.team else None,
            "teamName": self.team.name if self.team_id and self.team else "Free Agent",
        }
        active_b = self.active_ban
        res["isBanned"] = bool(active_b)
        res["activeBan"] = active_b.to_dict() if active_b else None
        if self.is_unknown:
            res["unknown"] = True
        return res


class Referee(models.Model):
    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name="referees")
    name = models.CharField(max_length=128)

    class Meta:
        unique_together = ("category", "name")
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.category.label})"


class Fixture(models.Model):
    PHASE_CHOICES = [
        ("league", "League"),
        ("group", "Group Stage"),
        ("knockout", "Knockout"),
    ]

    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name="fixtures")
    fixture_id = models.CharField(max_length=64)
    phase = models.CharField(max_length=16, choices=PHASE_CHOICES, default="league")
    group_letter = models.CharField(max_length=8, blank=True, default="")
    round_index = models.PositiveSmallIntegerField(null=True, blank=True)
    tie_index = models.PositiveSmallIntegerField(null=True, blank=True)

    date = models.CharField(max_length=64, default="TBD")
    home_team = models.ForeignKey(
        Team, on_delete=models.SET_NULL, null=True, blank=True, related_name="home_fixtures"
    )
    away_team = models.ForeignKey(
        Team, on_delete=models.SET_NULL, null=True, blank=True, related_name="away_fixtures"
    )
    played = models.BooleanField(default=False)
    walkover_winner = models.ForeignKey(
        Team, on_delete=models.SET_NULL, null=True, blank=True, related_name="walkover_fixtures"
    )
    home_pens = models.PositiveSmallIntegerField(null=True, blank=True)
    away_pens = models.PositiveSmallIntegerField(null=True, blank=True)
    referee = models.CharField(max_length=128, blank=True, default="")
    report = models.JSONField(default=dict, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("category", "fixture_id")
        ordering = ["id"]
        indexes = [
            models.Index(fields=["category", "phase"], name="fix_cat_phase_idx"),
            models.Index(fields=["category", "played"], name="fix_cat_played_idx"),
            models.Index(fields=["category", "date"], name="fix_cat_date_idx"),
            models.Index(fields=["category", "group_letter"], name="fix_cat_group_idx"),
            models.Index(fields=["home_team", "away_team"], name="fix_ht_at_idx"),
            models.Index(fields=["category", "fixture_id"], name="fix_cat_fixid_idx"),
        ]

    def __str__(self):
        h = self.home_team.team_id if self.home_team else "TBD"
        a = self.away_team.team_id if self.away_team else "TBD"
        return f"{self.fixture_id}: {h} vs {a} ({self.date})"

    @property
    def score(self):
        """Calculate match score considering events and walkovers."""
        if self.walkover_winner_id:
            if self.home_team_id and self.walkover_winner_id == self.home_team_id:
                return 3, 0
            elif self.away_team_id and self.walkover_winner_id == self.away_team_id:
                return 0, 3

        h_goals = 0
        a_goals = 0
        for ev in self.events.all():
            if ev.event_type == "goal":
                if self.home_team_id and ev.team_id == self.home_team_id:
                    h_goals += 1
                elif self.away_team_id and ev.team_id == self.away_team_id:
                    a_goals += 1
            elif ev.event_type == "owngoal":
                # Own goal is awarded to opponent
                if self.home_team_id and ev.team_id == self.home_team_id:
                    a_goals += 1
                elif self.away_team_id and ev.team_id == self.away_team_id:
                    h_goals += 1
        return h_goals, a_goals

    def to_dict(self):
        events_data = [e.to_dict() for e in self.events.all().order_by("order", "id")]
        is_completed = bool(self.played or self.walkover_winner_id or len(events_data) > 0)
        res = {
            "id": self.fixture_id,
            "date": self.date,
            "venue": self.category.schedule.get("venue", "Thoome Pri."),
            "home": self.home_team.team_id if self.home_team else None,
            "away": self.away_team.team_id if self.away_team else None,
            "played": is_completed,
            "events": events_data,
        }
        res["referee"] = self.referee or ""
        res["report"] = self.report or {}
        if self.walkover_winner:
            res["walkover"] = self.walkover_winner.team_id
        if self.home_pens is not None or self.away_pens is not None:
            res["pens"] = [self.home_pens or 0, self.away_pens or 0]
        return res


class MatchEvent(models.Model):
    EVENT_TYPES = [
        ("goal", "Goal"),
        ("owngoal", "Own Goal"),
        ("assist", "Assist"),
        ("yellow", "Yellow Card"),
        ("red", "Red Card"),
    ]

    fixture = models.ForeignKey(Fixture, on_delete=models.CASCADE, related_name="events")
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="events")
    player = models.ForeignKey(
        Player, on_delete=models.SET_NULL, null=True, blank=True, related_name="events"
    )
    event_type = models.CharField(max_length=16, choices=EVENT_TYPES)
    assist_player = models.ForeignKey(
        Player, on_delete=models.SET_NULL, null=True, blank=True, related_name="assist_events"
    )
    is_penalty = models.BooleanField(default=False)
    is_interference = models.BooleanField(default=False)
    minute = models.PositiveSmallIntegerField(null=True, blank=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]
        indexes = [
            models.Index(fields=["fixture", "event_type"], name="me_fix_type_idx"),
            models.Index(fields=["team", "event_type"], name="me_team_type_idx"),
            models.Index(fields=["player", "event_type"], name="me_player_type_idx"),
            models.Index(fields=["assist_player"], name="me_assist_p_idx"),
        ]

    def __str__(self):
        p_name = self.player.name if self.player else "Unknown"
        suffix = " [Interference]" if self.is_interference else ""
        return f"{self.get_event_type_display()} - {p_name} ({self.team.team_id}){suffix}"

    def to_dict(self):
        data = {
            "teamId": self.team.team_id,
            "team": self.team.team_id,
            "playerId": self.player.player_id if self.player else None,
            "player": self.player.player_id if self.player else None,
            "playerName": self.player.name if self.player else None,
            "type": self.event_type,
        }
        if self.event_type == "goal":
            data["assistPlayerId"] = self.assist_player.player_id if self.assist_player else None
            data["assistPlayer"] = self.assist_player.name if self.assist_player else None
            data["penalty"] = bool(self.is_penalty)
            data["is_penalty"] = bool(self.is_penalty)
        if self.is_interference:
            data["interference"] = True
            data["is_interference"] = True
        return data


def assign_pitch_coordinates(lineup, team_size=6, include_gk=True, formation_name=None):
    """
    Ensures every player in a TOTW or TOTS lineup has valid virtual pitch coordinates (x, y).
    x: 0-100% (horizontal), y: 0-100% (vertical, where GK is at bottom ~88-91%).
    """
    if not lineup:
        return lineup

    standard_layouts = {
        5: [
            {"role": "GK", "x": 50.0, "y": 88.0},
            {"role": "DEF", "x": 50.0, "y": 66.0},
            {"role": "MID", "x": 28.0, "y": 42.0},
            {"role": "MID", "x": 72.0, "y": 42.0},
            {"role": "ST", "x": 50.0, "y": 18.0},
        ],
        6: [
            {"role": "GK", "x": 50.0, "y": 88.0},
            {"role": "DEF", "x": 28.0, "y": 68.0},
            {"role": "DEF", "x": 72.0, "y": 68.0},
            {"role": "MID", "x": 28.0, "y": 44.0},
            {"role": "MID", "x": 72.0, "y": 44.0},
            {"role": "ST", "x": 50.0, "y": 18.0},
        ],
        7: [
            {"role": "GK", "x": 50.0, "y": 88.0},
            {"role": "DEF", "x": 30.0, "y": 70.0},
            {"role": "DEF", "x": 70.0, "y": 70.0},
            {"role": "MID", "x": 20.0, "y": 46.0},
            {"role": "MID", "x": 50.0, "y": 48.0},
            {"role": "MID", "x": 80.0, "y": 46.0},
            {"role": "ST", "x": 50.0, "y": 18.0},
        ],
        8: [
            {"role": "GK", "x": 50.0, "y": 88.0},
            {"role": "DEF", "x": 30.0, "y": 72.0},
            {"role": "DEF", "x": 70.0, "y": 72.0},
            {"role": "MID", "x": 18.0, "y": 46.0},
            {"role": "MID", "x": 38.0, "y": 48.0},
            {"role": "MID", "x": 62.0, "y": 48.0},
            {"role": "MID", "x": 82.0, "y": 46.0},
            {"role": "ST", "x": 50.0, "y": 18.0},
        ],
        11: [
            {"role": "GK", "x": 50.0, "y": 91.0},
            {"role": "DEF", "x": 18.0, "y": 74.0},
            {"role": "DEF", "x": 38.0, "y": 76.0},
            {"role": "DEF", "x": 62.0, "y": 76.0},
            {"role": "DEF", "x": 82.0, "y": 74.0},
            {"role": "MID", "x": 50.0, "y": 56.0},
            {"role": "MID", "x": 32.0, "y": 44.0},
            {"role": "MID", "x": 68.0, "y": 44.0},
            {"role": "ST", "x": 20.0, "y": 22.0},
            {"role": "ST", "x": 50.0, "y": 16.0},
            {"role": "ST", "x": 80.0, "y": 22.0},
        ],
    }

    pos_coords_map = {
        "GK": {"x": 50.0, "y": 88.0},
        "LB": {"x": 22.0, "y": 70.0},
        "CB": {"x": 50.0, "y": 72.0},
        "RB": {"x": 78.0, "y": 70.0},
        "DEF": {"x": 50.0, "y": 70.0},
        "CDM": {"x": 50.0, "y": 56.0},
        "CM": {"x": 50.0, "y": 46.0},
        "MID": {"x": 50.0, "y": 46.0},
        "CAM": {"x": 50.0, "y": 36.0},
        "LM": {"x": 24.0, "y": 44.0},
        "RM": {"x": 76.0, "y": 44.0},
        "LW": {"x": 24.0, "y": 20.0},
        "RW": {"x": 76.0, "y": 20.0},
        "WING": {"x": 25.0, "y": 20.0},
        "ST": {"x": 50.0, "y": 18.0},
    }

    n = len(lineup)
    layout = standard_layouts.get(n)

    used_coords = set()
    for idx, player in enumerate(lineup):
        if "x" in player and "y" in player and player["x"] is not None and player["y"] is not None:
            continue
        pos = player.get("position", "CM")
        base = pos_coords_map.get(pos)
        if base and (base["x"], base["y"]) not in used_coords:
            player["x"] = base["x"]
            player["y"] = base["y"]
            used_coords.add((base["x"], base["y"]))
        elif layout and idx < len(layout):
            player["x"] = layout[idx]["x"]
            player["y"] = layout[idx]["y"]
            used_coords.add((layout[idx]["x"], layout[idx]["y"]))
        else:
            player["x"] = round(18.0 + ((idx % 4) * 22.0), 1)
            player["y"] = round(20.0 + ((idx // 4) * 26.0), 1)

    return lineup


class VotingRound(models.Model):
    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name="voting_rounds")
    week_number = models.PositiveIntegerField(default=1)
    title = models.CharField(max_length=128, default="Week 1")
    is_open = models.BooleanField(default=True)
    opened_at = models.DateTimeField(auto_now_add=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    formation = models.CharField(max_length=64, blank=True, default="")
    custom_lineup = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["-week_number", "-id"]
        verbose_name = "Voting Window / Round"
        verbose_name_plural = "Voting Windows / Rounds"

    def __str__(self):
        status = "OPEN" if self.is_open else "CLOSED"
        return f"{self.category.label} - {self.title} [{status}]"

    def get_totw(self):
        """
        Calculates the Team of the Week (TOTW) for this round featuring `voting_team_size` players.
        Respects `voting_include_gk` (excludes GK completely when False).
        Supports all official positions: GK, LB, CB, RB, CDM, CM, LW, RW, ST
        (plus legacy group keys DEF, MID, WING).
        """
        from django.db.models import Count
        pos_names = dict(PositionVote.POSITION_CHOICES)
        team_size = max(1, int(self.category.voting_team_size or 6))
        include_gk = bool(self.category.voting_include_gk)

        if self.custom_lineup and isinstance(self.custom_lineup, list) and len(self.custom_lineup) > 0:
            custom_list = []
            for item in self.custom_lineup:
                entry = dict(item)
                if not include_gk and entry.get("position") == "GK":
                    continue
                custom_list.append(entry)
            if custom_list:
                return assign_pitch_coordinates(custom_list[:team_size], team_size=team_size, include_gk=include_gk, formation_name=self.formation)

        # Aggregate votes per player across this round
        tallies = (
            PositionVote.objects.filter(voting_round=self)
            .values("player", "position")
            .annotate(vote_count=Count("id"))
            .order_by("-vote_count")
        )

        # Group by tactical line so the TOTW is balanced across lines:
        # GK, DEF_LINE (LB, CB, RB), MID_LINE (CDM, CM), WING_LINE (LW, RW), ST_LINE (ST)
        line_map = {
            "GK": "GK",
            "LB": "DEF", "CB": "DEF", "RB": "DEF", "DEF": "DEF",
            "CDM": "MID", "CM": "MID", "MID": "MID",
            "LW": "WING", "RW": "WING", "WING": "WING",
            "ST": "ST",
        }
        ranked_by_line = {"GK": [], "DEF": [], "MID": [], "WING": [], "ST": []}
        seen_in_line = {k: set() for k in ranked_by_line}

        # Aggregate total round votes per player
        player_totals = {}
        for t in tallies:
            if not include_gk and t["position"] == "GK":
                continue
            pid = t["player"]
            player_totals[pid] = player_totals.get(pid, 0) + t["vote_count"]

        for t in sorted(tallies, key=lambda x: (-player_totals.get(x["player"], 0), -x["vote_count"])):
            p = Player.objects.filter(id=t["player"]).select_related("team").first()
            if not p:
                continue
            actual_pos = p.position if p.position in pos_names else t["position"]
            if not include_gk and actual_pos == "GK":
                continue
            line_key = line_map.get(actual_pos, "MID")
            if p.player_id not in seen_in_line[line_key]:
                seen_in_line[line_key].add(p.player_id)
                ranked_by_line[line_key].append({
                    "player": p,
                    "position": actual_pos,
                    "votes": player_totals.get(p.id, 0),
                })

        active_players = []
        used_player_ids = set()

        # 1. Outfield base picks: top 1 from DEF (LB/CB/RB), MID (CDM/CM), WING (LW/RW), ST
        outfield_lines = ["DEF", "MID", "WING", "ST"]
        for lkey in outfield_lines:
            if len(active_players) >= team_size:
                break
            cands = ranked_by_line.get(lkey, [])
            if cands and cands[0]["votes"] > 0:
                top = cands[0]
                used_player_ids.add(top["player"].player_id)
                pos_code = top["position"]
                active_players.append({
                    "position": pos_code,
                    "position_name": pos_names.get(pos_code, pos_code),
                    "slot_label": f"{pos_code} • {pos_names.get(pos_code, pos_code)}",
                    "player_id": top["player"].player_id,
                    "player_name": top["player"].name,
                    "team_id": top["player"].team.team_id,
                    "team_name": top["player"].team.name,
                    "team_color": top["player"].team.color,
                    "votes": top["votes"],
                })

        # 2. Add GK if enabled and voted
        if include_gk and len(active_players) < team_size:
            gk_candidates = ranked_by_line.get("GK", [])
            if gk_candidates and gk_candidates[0]["votes"] > 0:
                top_gk = gk_candidates[0]
                used_player_ids.add(top_gk["player"].player_id)
                active_players.append({
                    "position": "GK",
                    "position_name": "Goalkeeper",
                    "slot_label": "GK • Goalkeeper",
                    "player_id": top_gk["player"].player_id,
                    "player_name": top_gk["player"].name,
                    "team_id": top_gk["player"].team.team_id,
                    "team_name": top_gk["player"].team.name,
                    "team_color": top_gk["player"].team.color,
                    "votes": top_gk["votes"],
                })

        # 3. Fill up to `team_size` players from remaining highest-voted outfielders
        all_remaining = []
        for lkey in outfield_lines:
            for c in ranked_by_line.get(lkey, []):
                if c["player"].player_id not in used_player_ids and c["votes"] > 0:
                    all_remaining.append(c)
        all_remaining.sort(key=lambda x: -x["votes"])

        for rem in all_remaining:
            if len(active_players) >= team_size:
                break
            used_player_ids.add(rem["player"].player_id)
            pos_code = rem["position"]
            active_players.append({
                "position": pos_code,
                "position_name": pos_names.get(pos_code, pos_code),
                "slot_label": f"{pos_code} • {pos_names.get(pos_code, pos_code)}",
                "player_id": rem["player"].player_id,
                "player_name": rem["player"].name,
                "team_id": rem["player"].team.team_id,
                "team_name": rem["player"].team.name,
                "team_color": rem["player"].team.color,
                "votes": rem["votes"],
            })

        # 4. If fewer than `team_size` players have votes, fill with fallback placeholders
        outfield_fallback_slots = [
            ("CB", "Center Back", "CB • Center Back"),
            ("LB", "Left Back", "LB • Left Back"),
            ("RB", "Right Back", "RB • Right Back"),
            ("CDM", "Defensive Midfielder", "CDM • Defensive Midfielder"),
            ("CM", "Central Midfielder", "CM • Central Midfielder"),
            ("LW", "Left Winger", "LW • Left Winger"),
            ("RW", "Right Winger", "RW • Right Winger"),
            ("ST", "Striker", "ST • Striker"),
        ]
        default_fallback_slots = (
            [("GK", "Goalkeeper", "GK • Goalkeeper")] + outfield_fallback_slots
            if include_gk
            else outfield_fallback_slots
        )
        represented_positions = [p["position"] for p in active_players]
        for f_pos, f_pname, f_slabel in default_fallback_slots:
            if len(active_players) >= team_size:
                break
            if f_pos not in represented_positions:
                active_players.append({
                    "position": f_pos,
                    "position_name": f_pname,
                    "slot_label": f_slabel,
                    "player_id": None,
                    "player_name": "Pending votes",
                    "team_id": None,
                    "team_name": "",
                    "team_color": "#2B4E40",
                    "votes": 0,
                })
                represented_positions.append(f_pos)

        idx = 0
        while len(active_players) < team_size:
            fb = default_fallback_slots[idx % len(default_fallback_slots)]
            active_players.append({
                "position": fb[0],
                "position_name": fb[1],
                "slot_label": fb[2],
                "player_id": None,
                "player_name": "Pending votes",
                "team_id": None,
                "team_name": "",
                "team_color": "#2B4E40",
                "votes": 0,
            })
            idx += 1

        pos_sort_order = {
            "GK": 0,
            "LB": 1, "CB": 2, "RB": 3, "DEF": 2,
            "CDM": 4, "CM": 5, "MID": 5,
            "LW": 6, "RW": 7, "WING": 7,
            "ST": 8,
        }
        active_players.sort(key=lambda p: (pos_sort_order.get(p["position"], 99), 0 if p["player_id"] else 1))

        return assign_pitch_coordinates(active_players[:team_size], team_size=team_size, include_gk=include_gk, formation_name=self.formation)


class PositionVote(models.Model):
    POSITION_CHOICES = [
        ("GK", "Goalkeeper"),
        ("LB", "Left Back"),
        ("CB", "Center Back"),
        ("RB", "Right Back"),
        ("CDM", "Defensive Midfielder"),
        ("CM", "Central Midfielder"),
        ("LW", "Left Winger"),
        ("RW", "Right Winger"),
        ("ST", "Striker"),
        ("DEF", "Defender"),
        ("MID", "Midfielder"),
        ("WING", "Winger"),
    ]

    voting_round = models.ForeignKey(VotingRound, on_delete=models.CASCADE, related_name="votes")
    voter_id = models.CharField(max_length=128, db_index=True)
    voter_name = models.CharField(max_length=128, blank=True, default="Player/Fan")
    position = models.CharField(max_length=16, choices=POSITION_CHOICES)
    player = models.ForeignKey(Player, on_delete=models.CASCADE, related_name="position_votes")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("voting_round", "voter_id", "position", "player")
        ordering = ["-created_at"]
        verbose_name = "Position Vote"
        verbose_name_plural = "Position Votes"

    def __str__(self):
        return f"{self.voter_id} voted {self.player.name} for {self.position}"


class HighlightVideo(models.Model):
    VIDEO_TYPE_CHOICES = [
        ("youtube", "YouTube Video"),
        ("upload", "Uploaded Video File"),
        ("external", "External Video Link"),
    ]

    title = models.CharField(max_length=255)
    description = models.TextField(blank=True, default="")
    category_key = models.CharField(max_length=64, blank=True, default="")
    match_name = models.CharField(max_length=255, blank=True, default="")
    match_date = models.CharField(max_length=64, blank=True, default="")
    video_type = models.CharField(max_length=16, choices=VIDEO_TYPE_CHOICES, default="youtube")
    video_url = models.URLField(max_length=1000, blank=True, default="")
    video_file = models.FileField(upload_to="highlights/", blank=True, null=True)
    thumbnail_url = models.URLField(max_length=1000, blank=True, default="")
    duration = models.CharField(max_length=32, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Highlight Video"
        verbose_name_plural = "Highlight Videos"

    def __str__(self):
        return f"{self.title} ({self.get_video_type_display()})"

    def to_dict(self):
        file_url = self.video_file.url if self.video_file else ""
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "categoryKey": self.category_key,
            "matchName": self.match_name,
            "matchDate": self.match_date,
            "videoType": self.video_type,
            "videoUrl": self.video_url,
            "fileUrl": file_url,
            "thumbnailUrl": self.thumbnail_url,
            "duration": self.duration,
            "createdAt": self.created_at.isoformat() if self.created_at else None,
        }


class VisitorComment(models.Model):
    """
    Visitor & User comments / matchday reactions displayed in the Home page community carousel.
    Requires moderation (is_approved=True) before appearing in the public carousel.
    """
    STATUS_CHOICES = [
        ("pending", "Pending Moderation"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
    ]

    author_name = models.CharField(max_length=120, blank=True, default="Anonymous")
    content = models.TextField()
    reaction = models.CharField(max_length=48, blank=True, default="❤️")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending", db_index=True)
    is_approved = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    moderated_at = models.DateTimeField(null=True, blank=True)
    moderated_by = models.CharField(max_length=120, blank=True, default="")

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Visitor Comment"
        verbose_name_plural = "Visitor Comments"
        indexes = [
            models.Index(fields=["is_approved", "-created_at"], name="com_appr_time_idx"),
            models.Index(fields=["status", "-created_at"], name="com_stat_time_idx"),
        ]

    def __str__(self):
        status_label = "Approved" if self.is_approved else "Pending"
        return f"[{status_label}] {self.author_name}: {self.content[:40]}"

    def to_dict(self):
        return {
            "id": self.id,
            "authorName": self.author_name or "Anonymous",
            "content": self.content,
            "reaction": self.reaction or "❤️",
            "status": self.status,
            "isApproved": bool(self.is_approved),
            "createdAt": self.created_at.isoformat() if self.created_at else None,
            "moderatedAt": self.moderated_at.isoformat() if self.moderated_at else None,
            "moderatedBy": self.moderated_by or "",
        }


class WeeklyMVP(models.Model):
    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name="weekly_mvps")
    week_number = models.PositiveIntegerField(default=1)
    week_title = models.CharField(max_length=128, default="Matchweek 1")
    week_ending_date = models.DateField(null=True, blank=True)
    cutoff_datetime = models.DateTimeField(null=True, blank=True)

    player = models.ForeignKey(Player, on_delete=models.CASCADE, null=True, blank=True, related_name="weekly_mvps")
    team = models.ForeignKey(Team, on_delete=models.CASCADE, null=True, blank=True, related_name="weekly_mvps")

    goals = models.PositiveSmallIntegerField(default=0)
    assists = models.PositiveSmallIntegerField(default=0)
    clean_sheets = models.PositiveSmallIntegerField(default=0)
    yellows = models.PositiveSmallIntegerField(default=0)
    reds = models.PositiveSmallIntegerField(default=0)
    motm_awards = models.PositiveSmallIntegerField(default=0)
    points = models.FloatField(default=0.0)
    rationale = models.TextField(blank=True, default="")

    is_finalized = models.BooleanField(default=True)
    is_manual_override = models.BooleanField(default=False)
    computed_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-week_number", "-id"]
        unique_together = ("category", "week_number")
        verbose_name = "Weekly MVP"
        verbose_name_plural = "Weekly MVPs"

    def __str__(self):
        status = "Finalized" if self.is_finalized else ("Provisional" if self.player else "TBA")
        p_name = self.player.name if self.player else "To Be Announced"
        return f"{self.category.label} - Week {self.week_number} MVP: {p_name} ({status})"

    def to_dict(self):
        if not self.player:
            return {
                "id": self.id,
                "category_key": self.category.key,
                "week_number": self.week_number,
                "week_title": self.week_title or f"Matchweek {self.week_number}",
                "week_ending_date": self.week_ending_date.isoformat() if self.week_ending_date else None,
                "cutoff_datetime": self.cutoff_datetime.isoformat() if self.cutoff_datetime else None,
                "is_finalized": False,
                "is_started": False,
                "is_manual_override": bool(self.is_manual_override),
                "player": None,
                "stats": None,
                "rationale": self.rationale or f"Matchweek {self.week_number} fixtures have not yet started. The Weekly MVP will be announced on Saturday at 8:00 PM once matches are underway.",
                "computed_at": self.computed_at.isoformat() if self.computed_at else None,
            }

        raw_first = (self.player.first_name or "").strip()
        raw_user = (self.player.username or "").strip()
        first_name = raw_first if raw_first.lower() != "unrecorded" else ""
        display_name = first_name or raw_user or self.player.name

        return {
            "id": self.id,
            "category_key": self.category.key,
            "week_number": self.week_number,
            "week_title": self.week_title or f"Matchweek {self.week_number}",
            "week_ending_date": self.week_ending_date.isoformat() if self.week_ending_date else None,
            "cutoff_datetime": self.cutoff_datetime.isoformat() if self.cutoff_datetime else None,
            "is_finalized": bool(self.is_finalized),
            "is_started": True,
            "is_manual_override": bool(self.is_manual_override),
            "player": {
                "id": self.player.player_id,
                "name": self.player.name,
                "displayName": display_name,
                "first_name": self.player.first_name,
                "username": self.player.username,
                "position": self.player.position,
                "jersey_number": self.player.jersey_number,
                "team_id": self.team.team_id if self.team else None,
                "team_name": self.team.name if self.team else "",
                "team_color": self.team.color if self.team else "#FF9500",
            },
            "stats": {
                "goals": self.goals,
                "assists": self.assists,
                "yellows": self.yellows,
                "reds": self.reds,
                "clean_sheets": self.clean_sheets,
                "motm_awards": self.motm_awards,
                "points": self.points,
            },
            "rationale": self.rationale,
            "computed_at": self.computed_at.isoformat() if self.computed_at else None,
        }


class TransferRequest(models.Model):
    STATUS_CHOICES = [
        ("pending", "Pending Admin Approval"),
        ("approved", "Approved / Completed"),
        ("rejected", "Rejected"),
    ]
    TRANSFER_TYPE_CHOICES = [
        ("permanent", "Permanent Transfer"),
        ("loan", "Loan Move"),
        ("free", "Free Transfer"),
    ]

    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name="transfers")
    player = models.ForeignKey(Player, on_delete=models.CASCADE, related_name="transfers")
    from_team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="transfers_out", null=True, blank=True)
    to_team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="transfers_in")
    status = models.CharField(max_length=20, default="pending", choices=STATUS_CHOICES)
    transfer_type = models.CharField(max_length=32, default="permanent", choices=TRANSFER_TYPE_CHOICES)
    request_reason = models.TextField(blank=True, default="")
    admin_notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    effective_date = models.DateField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.CharField(max_length=128, blank=True, default="")

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "Transfer Request"
        verbose_name_plural = "Transfer Requests"
        indexes = [
            models.Index(fields=["category", "status"], name="tr_cat_stat_idx"),
            models.Index(fields=["player", "status"], name="tr_player_stat_idx"),
        ]

    def __str__(self):
        from_name = self.from_team.name if self.from_team else "Free Agent"
        return f"{self.player.name}: {from_name} -> {self.to_team.name} [{self.status}]"

    def to_dict(self):
        raw_first = (self.player.first_name or "").strip()
        first_name = raw_first if raw_first.lower() != "unrecorded" else ""
        display_name = first_name or self.player.username or self.player.name

        return {
            "id": self.id,
            "category_key": self.category.key,
            "player": {
                "id": self.player.player_id,
                "name": self.player.name,
                "displayName": display_name,
                "first_name": self.player.first_name,
                "username": self.player.username,
                "position": self.player.position,
                "jersey_number": self.player.jersey_number,
            },
            "from_team": (
                {
                    "id": self.from_team.team_id,
                    "name": self.from_team.name,
                    "color": self.from_team.color,
                }
                if self.from_team
                else {
                    "id": None,
                    "name": "Free Agent",
                    "color": "#8E8E93",
                }
            ),
            "to_team": {
                "id": self.to_team.team_id,
                "name": self.to_team.name,
                "color": self.to_team.color,
            },
            "status": self.status,
            "transfer_type": self.transfer_type,
            "request_reason": self.request_reason,
            "admin_notes": self.admin_notes,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "effective_date": self.effective_date.isoformat() if self.effective_date else (self.approved_at.date().isoformat() if self.approved_at else None),
            "approved_at": self.approved_at.isoformat() if self.approved_at else None,
            "approved_by": self.approved_by,
        }


class PlayerBan(models.Model):
    BAN_TYPE_CHOICES = [
        ("games", "Number of Games"),
        ("period", "Time Period / Weeks / Months"),
    ]

    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name="player_bans")
    player = models.ForeignKey(Player, on_delete=models.CASCADE, related_name="disciplinary_bans")
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="team_bans")
    ban_type = models.CharField(max_length=20, default="games", choices=BAN_TYPE_CHOICES)
    games_banned = models.PositiveSmallIntegerField(default=1)
    period_description = models.CharField(max_length=128, blank=True, default="")
    reason = models.TextField(blank=True, default="")
    start_date = models.DateField(null=True, blank=True)
    return_date = models.DateField(null=True, blank=True)
    expected_fixture_return = models.CharField(max_length=128, blank=True, default="")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    imposed_by = models.CharField(max_length=128, blank=True, default="")

    class Meta:
        ordering = ["-is_active", "-created_at"]
        verbose_name = "Player Disciplinary Ban"
        verbose_name_plural = "Player Disciplinary Bans"
        indexes = [
            models.Index(fields=["category", "is_active"], name="ban_cat_act_idx"),
            models.Index(fields=["player", "is_active"], name="ban_player_act_idx"),
        ]

    def __str__(self):
        duration = f"{self.games_banned} games" if self.ban_type == "games" else (self.period_description or "period")
        return f"{self.player.name} ({self.team.name}) - {duration} [Active: {self.is_active}]"

    def to_dict(self):
        raw_first = (self.player.first_name or "").strip()
        first_name = raw_first if raw_first.lower() != "unrecorded" else ""
        display_name = first_name or self.player.username or self.player.name

        duration_label = (
            f"{self.games_banned} Match{'es' if self.games_banned != 1 else ''}"
            if self.ban_type == "games"
            else (self.period_description or "Period Suspension")
        )
        return {
            "id": self.id,
            "category_key": self.category.key,
            "player": {
                "id": self.player.player_id,
                "name": self.player.name,
                "displayName": display_name,
                "first_name": self.player.first_name,
                "username": self.player.username,
                "position": self.player.position,
                "jersey_number": self.player.jersey_number,
            },
            "team": {
                "id": self.team.team_id,
                "name": self.team.name,
                "color": self.team.color,
            },
            "ban_type": self.ban_type,
            "games_banned": self.games_banned,
            "period_description": self.period_description,
            "duration_label": duration_label,
            "reason": self.reason,
            "start_date": self.start_date.isoformat() if self.start_date else None,
            "return_date": self.return_date.isoformat() if self.return_date else None,
            "expected_fixture_return": self.expected_fixture_return,
            "is_active": bool(self.is_active),
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "imposed_by": self.imposed_by,
        }


CMS_PERMISSION_DEFINITIONS = [
    ("manage_players", "Manage Players & Squads"),
    ("manage_teams", "Manage Teams & Competitions"),
    ("manage_fixtures", "Manage Fixtures & Match Reports"),
    ("manage_tactics", "Access Tactics & Formations Board"),
    ("manage_duty_roster", "Manage Duty Roster & Counts"),
    ("manage_transfers", "Manage Transfers & Bans"),
    ("manage_voting", "Manage Voting & Weekly MVP"),
    ("manage_homepage", "Manage Homepage, Highlights & Comments"),
    ("manage_users", "Add & Manage Users"),
    ("downgrade_admin", "Downgrade an Admin"),
    ("delete_admin", "Delete an Admin"),
    ("block_admin", "Block / Unblock an Admin"),
]

CMS_PERMISSION_KEYS = [k for k, _ in CMS_PERMISSION_DEFINITIONS]

CMS_USER_TYPES = [
    ("superadmin", "Superadmin"),
    ("admin", "Admin"),
    ("match_reporter", "Match Reporter"),
    ("team_manager", "Team Manager"),
    ("duty_coordinator", "Duty Coordinator"),
    ("moderator", "Moderator"),
    ("custom", "Custom User"),
]


def get_default_permissions_for_type(user_type: str) -> dict:
    """Return canonical default permission checkboxes for a given CMS user type."""
    if user_type == "superadmin":
        return {k: True for k in CMS_PERMISSION_KEYS}
    if user_type == "admin":
        return {
            k: (k not in ("downgrade_admin", "delete_admin", "block_admin", "manage_users"))
            for k in CMS_PERMISSION_KEYS
        }
    presets = {
        "match_reporter": {"manage_fixtures", "manage_homepage"},
        "team_manager": {"manage_players", "manage_tactics", "manage_transfers"},
        "duty_coordinator": {"manage_duty_roster"},
        "moderator": {"manage_homepage", "manage_voting"},
        "custom": set(),
    }
    allowed = presets.get(user_type, set())
    return {k: (k in allowed) for k in CMS_PERMISSION_KEYS}


class CMSUserProfile(models.Model):
    """
    Stores role type, granular capability checkboxes, and block status for CMS/staff users.
    """
    user = models.OneToOneField(
        "auth.User",
        on_delete=models.CASCADE,
        related_name="cms_profile",
    )
    user_type = models.CharField(max_length=32, choices=CMS_USER_TYPES, default="admin")
    permissions = models.JSONField(default=dict, blank=True)
    is_blocked = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        "auth.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_cms_profiles",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def get_effective_permissions(self) -> dict:
        if self.user_type == "superadmin":
            return {k: True for k in CMS_PERMISSION_KEYS}
        base = get_default_permissions_for_type(self.user_type)
        stored = self.permissions if isinstance(self.permissions, dict) else {}
        for k in CMS_PERMISSION_KEYS:
            if k in stored:
                base[k] = bool(stored[k])
        return base

    def to_dict(self) -> dict:
        return {
            "id": self.user.id,
            "username": self.user.username,
            "email": self.user.email or "",
            "user_type": self.user_type,
            "is_superadmin": self.user_type == "superadmin",
            "is_blocked": bool(self.is_blocked or not self.user.is_active),
            "is_active": bool(self.user.is_active and not self.is_blocked),
            "permissions": self.get_effective_permissions(),
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


def get_or_create_cms_profile(user):
    """Fetch or lazily initialize a CMSUserProfile for a Django User."""
    profile = getattr(user, "cms_profile", None)
    if profile is not None:
        return profile
    existing = CMSUserProfile.objects.filter(user=user).first()
    if existing:
        return existing
    is_super = bool(user.username.lower() == "admin" or user.is_superuser)
    u_type = "superadmin" if is_super else "admin"
    return CMSUserProfile.objects.create(
        user=user,
        user_type=u_type,
        permissions=get_default_permissions_for_type(u_type),
        is_blocked=not user.is_active,
    )


class GroupRole(models.Model):
    """
    Represents a group role (e.g. Captains, Match Officials, Disciplinary Committee)
    where operational powers and functions can be attached.
    Players assigned to this group inherently assume all of its powers.
    """
    name = models.CharField(max_length=128, unique=True)
    description = models.TextField(blank=True, default="")
    permissions = models.JSONField(default=dict, blank=True)
    players = models.ManyToManyField(
        Player,
        related_name="group_roles",
        blank=True,
    )
    created_by = models.ForeignKey(
        "auth.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_group_roles",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.players.count()} players)"

    def get_effective_permissions(self) -> dict:
        base = {k: False for k in CMS_PERMISSION_KEYS}
        stored = self.permissions if isinstance(self.permissions, dict) else {}
        for k in CMS_PERMISSION_KEYS:
            if k in stored:
                base[k] = bool(stored[k])
        # Guarantee that group roles with 'coach' in their name inherit core coaching & match management functions
        if self.name and "coach" in str(self.name).lower():
            base["manage_fixtures"] = True
            base["manage_duty_roster"] = True
            base["manage_tactics"] = True
        return base

    def to_dict(self, include_members=True) -> dict:
        data = {
            "id": self.id,
            "name": self.name,
            "description": self.description or "",
            "permissions": self.get_effective_permissions(),
            "members_count": self.players.count(),
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        if include_members:
            seen_member_pids = set()
            members_list = []
            for p in self.players.select_related("team", "category", "team__category").all():
                if p.player_id not in seen_member_pids:
                    seen_member_pids.add(p.player_id)
                    members_list.append({
                        "id": p.id,
                        "player_id": p.player_id,
                        "name": p.name,
                        "username": p.username,
                        "position": p.position,
                        "jersey_number": p.jersey_number,
                        "team_name": p.team.name if p.team else "Free Agent",
                        "team_color": p.team.color if p.team else "#8E8E93",
                        "category_name": p.effective_category.label if (p.effective_category and hasattr(p.effective_category, "label")) else "",
                    })
            data["members"] = members_list
            data["members_count"] = len(members_list)
        return data


class AuditLog(models.Model):
    """
    Stores authentication events (logins, failed logins, logouts, password changes)
    and administrative/player activities along with the person who performed them.
    """
    ACTOR_TYPE_CHOICES = [
        ("cms", "CMS / Staff"),
        ("player", "Player"),
        ("visitor", "Visitor"),
        ("system", "System"),
    ]

    actor_type = models.CharField(max_length=20, choices=ACTOR_TYPE_CHOICES, default="cms", db_index=True)
    actor_id = models.CharField(max_length=100, blank=True, default="", db_index=True)
    actor_username = models.CharField(max_length=150, blank=True, default="", db_index=True)
    actor_name = models.CharField(max_length=200, blank=True, default="")
    actor_role = models.CharField(max_length=50, blank=True, default="")
    event_type = models.CharField(max_length=50, default="activity", db_index=True)
    action = models.CharField(max_length=255)
    target = models.CharField(max_length=255, blank=True, default="")
    category_key = models.CharField(max_length=100, blank=True, default="", db_index=True)
    details = models.JSONField(default=dict, blank=True)
    ip_address = models.CharField(max_length=64, blank=True, default="")
    user_agent = models.CharField(max_length=255, blank=True, default="")
    country = models.CharField(max_length=100, blank=True, default="")
    city = models.CharField(max_length=100, blank=True, default="")
    coordinates = models.CharField(max_length=64, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["category_key", "-created_at"], name="audit_cat_time_idx"),
            models.Index(fields=["event_type", "-created_at"], name="audit_type_time_idx"),
            models.Index(fields=["actor_type", "-created_at"], name="audit_actor_time_idx"),
        ]

    def __str__(self):
        who = self.actor_name or self.actor_username or self.actor_type
        return f"[{self.event_type}] {who}: {self.action}"

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "actor_type": self.actor_type,
            "actor_id": self.actor_id,
            "actor_username": self.actor_username,
            "actor_name": self.actor_name,
            "actor_role": self.actor_role,
            "event_type": self.event_type,
            "action": self.action,
            "target": self.target,
            "category_key": self.category_key,
            "details": self.details if isinstance(self.details, dict) else {},
            "ip_address": self.ip_address,
            "user_agent": self.user_agent,
            "country": self.country,
            "city": self.city,
            "coordinates": self.coordinates,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class SeasonPrediction(models.Model):
    """
    Stores preseason, midseason, or model-generated tournament predictions
    so they can be audited and scored against actual standings and top scorers.
    """

    PREDICTION_TYPE_CHOICES = [
        ("preseason", "Preseason"),
        ("midseason", "Midseason"),
        ("ai_model", "AI / Projection Snapshot"),
        ("fan", "Fan / Community"),
    ]

    category = models.ForeignKey(
        Category,
        on_delete=models.CASCADE,
        related_name="season_predictions",
    )
    predictor_name = models.CharField(max_length=128)
    prediction_type = models.CharField(
        max_length=32,
        choices=PREDICTION_TYPE_CHOICES,
        default="preseason",
        db_index=True,
    )
    predicted_standings = models.JSONField(default=list, blank=True)
    predicted_champion = models.CharField(max_length=128, blank=True, default="")
    predicted_top_four = models.JSONField(default=list, blank=True)
    predicted_bottom_two = models.JSONField(default=list, blank=True)
    predicted_top_scorer = models.CharField(max_length=128, blank=True, default="")
    notes = models.TextField(blank=True, default="")
    created_by = models.CharField(max_length=128, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "Season Prediction"
        verbose_name_plural = "Season Predictions"
        indexes = [
            models.Index(fields=["category", "-created_at"], name="season_pred_cat_time_idx"),
        ]

    def __str__(self):
        return f"{self.predictor_name} ({self.prediction_type}) - {self.category.label}"

    def to_dict(self) -> dict:
        standings = self.predicted_standings if isinstance(self.predicted_standings, list) else []
        top_four = self.predicted_top_four if isinstance(self.predicted_top_four, list) else []
        bottom_two = self.predicted_bottom_two if isinstance(self.predicted_bottom_two, list) else []
        return {
            "id": self.id,
            "category_key": self.category.key,
            "category_label": self.category.label,
            "predictor_name": self.predictor_name,
            "prediction_type": self.prediction_type,
            "predicted_standings": standings,
            "predicted_champion": self.predicted_champion or (standings[0] if standings else ""),
            "predicted_top_four": top_four or standings[:4],
            "predicted_bottom_two": bottom_two or (standings[-2:] if len(standings) >= 2 else []),
            "predicted_top_scorer": self.predicted_top_scorer or "",
            "notes": self.notes or "",
            "created_by": self.created_by or "",
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class PracticeMeasurement(models.Model):
    """
    Daily admin-recorded training & practice performance measurements per player.
    Tracks speed, endurance, passing accuracy, positioning, defensive ability, tracking, and coachability.
    """

    ATTENDANCE_CHOICES = [
        ("present", "Present"),
        ("late", "Late"),
        ("light_duty", "Light Duty"),
    ]

    player = models.ForeignKey(
        Player,
        on_delete=models.CASCADE,
        related_name="practice_measurements",
    )
    session_date = models.DateField(db_index=True)
    session_title = models.CharField(max_length=128, blank=True, default="")
    sprint_distance_m = models.FloatField(default=0.0, help_text="Sprint distance in meters")
    sprint_time_s = models.FloatField(default=0.0, help_text="Sprint time spent in seconds")
    top_speed = models.FloatField(default=0.0, help_text="Auto-calculated top sprint speed in km/h")
    endurance = models.FloatField(default=5.0, help_text="Endurance rating on a 1-10 scale")
    passes_attempted = models.PositiveIntegerField(default=0)
    passes_completed = models.PositiveIntegerField(default=0)
    passing_rate = models.FloatField(default=0.0, help_text="Passing accuracy percentage (0-100)")
    positioning = models.FloatField(default=5.0, help_text="Positioning rating on a 1-10 scale")
    defensive_ability = models.FloatField(default=5.0, help_text="Defensive ability rating on a 1-10 scale")
    tracking = models.FloatField(default=5.0, help_text="Tracking rating on a 1-10 scale")
    tackling = models.FloatField(default=5.0, help_text="Tackling rating on a 1-10 scale")
    coachability = models.FloatField(default=5.0, help_text="Coachability rating on a 1-10 scale")
    overall_score = models.FloatField(default=0.0, help_text="Auto-calculated composite score (0-100)")
    attendance_status = models.CharField(
        max_length=20,
        choices=ATTENDANCE_CHOICES,
        default="present",
    )
    notes = models.TextField(blank=True, default="")
    recorded_by = models.CharField(max_length=128, blank=True, default="")
    panel_assessments = models.JSONField(
        default=list,
        blank=True,
        help_text="Individual assessments from 1 to 5 admins averaged into this consolidated record",
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    MAX_PANEL_ASSESSORS = 5

    class Meta:
        ordering = ["-session_date", "-created_at", "-id"]
        verbose_name = "Practice Measurement"
        verbose_name_plural = "Practice Measurements"
        indexes = [
            models.Index(fields=["player", "-session_date"], name="practice_player_date_idx"),
        ]

    def recompute_from_panel(self) -> None:
        """Recalculate all consolidated metrics as the average of panel_assessments (1-5 admins)."""
        from .practices import compute_overall_score, compute_passing_rate, compute_sprint_speed

        entries = self.panel_assessments if isinstance(self.panel_assessments, list) else []
        if not entries:
            return

        n = len(entries)
        normalized_entries = []
        for entry in entries:
            dist = round(max(0.0, float(entry.get("sprint_distance_m") or 0.0)), 2)
            time_s = round(max(0.0, float(entry.get("sprint_time_s") or 0.0)), 2)
            if dist > 0.0 and time_s > 0.0:
                speed = compute_sprint_speed(dist, time_s)
            else:
                speed = round(max(0.0, float(entry.get("top_speed") or 0.0)), 2)

            pa = max(0, int(entry.get("passes_attempted") or 0))
            pc = max(0, int(entry.get("passes_completed") or 0))
            if pa > 0:
                pc = min(pc, pa)
                pr = compute_passing_rate(pa, pc)
            else:
                pr = round(max(0.0, min(100.0, float(entry.get("passing_rate") or 0.0))), 1)

            endurance = round(float(entry.get("endurance", 5.0)), 1)
            positioning = round(float(entry.get("positioning", 5.0)), 1)
            defensive_ability = round(float(entry.get("defensive_ability", 5.0)), 1)
            tracking = round(float(entry.get("tracking", 5.0)), 1)
            tackling = round(float(entry.get("tackling", 5.0)), 1)
            coachability = round(float(entry.get("coachability", 5.0)), 1)

            overall = compute_overall_score(
                top_speed=speed,
                endurance=endurance,
                passing_rate=pr,
                positioning=positioning,
                defensive_ability=defensive_ability,
                tracking=tracking,
                tackling=tackling,
                coachability=coachability,
            )
            normalized_entries.append(
                {
                    "assessor": str(entry.get("assessor") or "admin").strip()[:64] or "admin",
                    "sprint_distance_m": dist,
                    "sprint_time_s": time_s,
                    "top_speed": speed,
                    "endurance": endurance,
                    "passes_attempted": pa,
                    "passes_completed": pc,
                    "passing_rate": pr,
                    "positioning": positioning,
                    "defensive_ability": defensive_ability,
                    "tracking": tracking,
                    "tackling": tackling,
                    "coachability": coachability,
                    "overall_score": overall,
                    "notes": str(entry.get("notes") or "").strip()[:500],
                    "recorded_at": entry.get("recorded_at") or "",
                }
            )

        self.panel_assessments = normalized_entries
        self.sprint_distance_m = round(sum(e["sprint_distance_m"] for e in normalized_entries) / n, 2)
        self.sprint_time_s = round(sum(e["sprint_time_s"] for e in normalized_entries) / n, 2)
        self.top_speed = round(sum(e["top_speed"] for e in normalized_entries) / n, 2)
        self.endurance = round(sum(e["endurance"] for e in normalized_entries) / n, 1)
        self.passes_attempted = round(sum(e["passes_attempted"] for e in normalized_entries) / n)
        self.passes_completed = min(
            self.passes_attempted,
            round(sum(e["passes_completed"] for e in normalized_entries) / n),
        )
        self.passing_rate = round(sum(e["passing_rate"] for e in normalized_entries) / n, 1)
        self.positioning = round(sum(e["positioning"] for e in normalized_entries) / n, 1)
        self.defensive_ability = round(sum(e["defensive_ability"] for e in normalized_entries) / n, 1)
        self.tracking = round(sum(e["tracking"] for e in normalized_entries) / n, 1)
        self.tackling = round(sum(e["tackling"] for e in normalized_entries) / n, 1)
        self.coachability = round(sum(e["coachability"] for e in normalized_entries) / n, 1)

        assessors = [e["assessor"] for e in normalized_entries]
        if n == 1:
            self.recorded_by = assessors[0][:128]
        else:
            self.recorded_by = f"{n} admins ({', '.join(assessors)})"[:128]

        combined_notes = [
            f"{e['assessor']}: {e['notes']}" if n > 1 else e["notes"]
            for e in normalized_entries
            if e["notes"]
        ]
        if combined_notes:
            self.notes = " | ".join(combined_notes)[:2000]

    def save(self, *args, **kwargs):
        from .practices import compute_overall_score, compute_passing_rate, compute_sprint_speed

        has_panel = isinstance(self.panel_assessments, list) and len(self.panel_assessments) > 0
        if has_panel:
            self.recompute_from_panel()
        else:
            if float(self.sprint_distance_m or 0.0) > 0.0 and float(self.sprint_time_s or 0.0) > 0.0:
                self.top_speed = compute_sprint_speed(self.sprint_distance_m, self.sprint_time_s)
            else:
                self.top_speed = round(max(0.0, float(self.top_speed or 0.0)), 2)

            if self.passes_attempted > 0:
                if self.passes_completed > self.passes_attempted:
                    self.passes_completed = self.passes_attempted
                self.passing_rate = compute_passing_rate(self.passes_attempted, self.passes_completed)
            else:
                self.passing_rate = round(max(0.0, min(100.0, float(self.passing_rate or 0.0))), 1)

        self.overall_score = compute_overall_score(
            top_speed=self.top_speed,
            endurance=self.endurance,
            passing_rate=self.passing_rate,
            positioning=self.positioning,
            defensive_ability=self.defensive_ability,
            tracking=self.tracking,
            tackling=self.tackling,
            coachability=self.coachability,
        )
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.player.name} - {self.session_date} ({self.overall_score:.1f}/100)"

    def to_dict(self) -> dict:
        panel = self.panel_assessments if isinstance(self.panel_assessments, list) else []
        assessors_count = len(panel) if panel else 1
        assessors = (
            [str(e.get("assessor") or "admin") for e in panel]
            if panel
            else ([self.recorded_by] if self.recorded_by else ["admin"])
        )
        return {
            "id": self.id,
            "player_pk": self.player_id,
            "player_id": self.player.player_id,
            "player_name": self.player.name,
            "session_date": self.session_date.isoformat() if self.session_date else None,
            "session_title": self.session_title or "",
            "sprint_distance_m": round(float(self.sprint_distance_m or 0.0), 2),
            "sprint_time_s": round(float(self.sprint_time_s or 0.0), 2),
            "top_speed": round(float(self.top_speed), 2),
            "endurance": round(float(self.endurance), 1),
            "passes_attempted": int(self.passes_attempted),
            "passes_completed": int(self.passes_completed),
            "passing_rate": round(float(self.passing_rate), 1),
            "positioning": round(float(self.positioning), 1),
            "defensive_ability": round(float(self.defensive_ability), 1),
            "tracking": round(float(self.tracking), 1),
            "tackling": round(float(self.tackling), 1),
            "coachability": round(float(self.coachability), 1),
            "overall_score": round(float(self.overall_score), 1),
            "attendance_status": self.attendance_status,
            "notes": self.notes or "",
            "recorded_by": self.recorded_by or "",
            "assessors_count": assessors_count,
            "max_assessors": self.MAX_PANEL_ASSESSORS,
            "assessors": assessors,
            "panel_assessments": panel,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class FriendlyFixture(models.Model):
    """
    Standalone Friendly Matches (external opponents or internal club friendlies).
    Kept separate from official league/cup Fixtures so results never affect league standings.
    """

    MATCH_TYPE_CHOICES = [
        ("external", "External Opponent"),
        ("internal", "Internal Club Friendly"),
    ]

    AGE_GROUP_CHOICES = [
        ("all", "Senior / Open"),
        ("u13", "U13 (<14)"),
        ("u15", "U15 (<17)"),
        ("u21", "U21 (<23)"),
        ("wazae", "Wazae (23+)"),
    ]

    STATUS_CHOICES = [
        ("upcoming", "Upcoming"),
        ("completed", "Completed"),
        ("postponed", "Postponed"),
        ("cancelled", "Cancelled"),
    ]

    match_type = models.CharField(max_length=16, choices=MATCH_TYPE_CHOICES, default="external", db_index=True)
    age_group = models.CharField(max_length=16, choices=AGE_GROUP_CHOICES, default="all", db_index=True)
    title = models.CharField(max_length=160, blank=True, default="Club Friendly")
    home_team_name = models.CharField(max_length=128)
    away_team_name = models.CharField(max_length=128)
    home_team_id = models.CharField(max_length=64, blank=True, default="")
    away_team_id = models.CharField(max_length=64, blank=True, default="")
    match_date = models.DateField(db_index=True)
    kickoff_time = models.CharField(max_length=16, blank=True, default="15:00")
    venue = models.CharField(max_length=160, blank=True, default="Thoome Pri.")
    referee = models.CharField(max_length=128, blank=True, default="")
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="upcoming", db_index=True)
    home_score = models.PositiveSmallIntegerField(default=0)
    away_score = models.PositiveSmallIntegerField(default=0)
    events = models.JSONField(default=list, blank=True)
    notes = models.TextField(blank=True, default="")
    created_by = models.CharField(max_length=128, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-match_date", "-id"]
        verbose_name = "Friendly Fixture"
        verbose_name_plural = "Friendly Fixtures"
        indexes = [
            models.Index(fields=["status", "match_date"], name="friendly_status_date_idx"),
        ]

    def __str__(self):
        return f"{self.home_team_name} vs {self.away_team_name} ({self.match_date})"

    def to_dict(self) -> dict:
        age_labels = dict(self.AGE_GROUP_CHOICES)
        type_labels = dict(self.MATCH_TYPE_CHOICES)
        return {
            "id": self.id,
            "match_type": self.match_type,
            "match_type_label": type_labels.get(self.match_type, self.match_type),
            "age_group": self.age_group,
            "age_group_label": age_labels.get(self.age_group, self.age_group),
            "title": self.title or "Club Friendly",
            "home_team_name": self.home_team_name,
            "away_team_name": self.away_team_name,
            "home_team_id": self.home_team_id or "",
            "away_team_id": self.away_team_id or "",
            "match_date": self.match_date.isoformat() if self.match_date else None,
            "kickoff_time": self.kickoff_time or "",
            "venue": self.venue or "Thoome Pri.",
            "referee": self.referee or "",
            "status": self.status,
            "home_score": int(self.home_score or 0),
            "away_score": int(self.away_score or 0),
            "events": self.events if isinstance(self.events, list) else [],
            "notes": self.notes or "",
            "created_by": self.created_by or "",
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }




class AIExecutionLog(models.Model):
    """
    Append-only audit and telemetry record for every AI report execution.
    Correlates with OpenTelemetry traces via `trace_id` and Prometheus metrics.
    """

    ENGINE_CHOICES = [
        ("gemini", "Google Gemini"),
        ("builtin_fallback", "Built-in Deterministic Analytics"),
    ]
    STATUS_CHOICES = [
        ("ok", "OK"),
        ("fallback", "Fallback"),
        ("error", "Error"),
    ]
    GROUNDING_CHOICES = [
        ("pass", "Pass"),
        ("mismatch_corrected", "Mismatch Corrected"),
        ("fallback", "Fallback"),
        ("blocked", "Blocked"),
    ]
    FEEDBACK_CHOICES = [
        ("", "None"),
        ("up", "Thumbs Up"),
        ("down", "Thumbs Down"),
    ]

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    trace_id = models.CharField(max_length=64, db_index=True)
    category_key = models.CharField(max_length=100, blank=True, default="", db_index=True)
    week_number = models.IntegerField(null=True, blank=True)
    output_format = models.CharField(max_length=16, default="pdf")

    actor_type = models.CharField(max_length=20, default="visitor", db_index=True)
    actor_username = models.CharField(max_length=150, blank=True, default="")
    actor_role = models.CharField(max_length=50, blank=True, default="")
    ip_address = models.CharField(max_length=64, blank=True, default="")

    engine_used = models.CharField(max_length=32, choices=ENGINE_CHOICES, default="builtin_fallback", db_index=True)
    model_name = models.CharField(max_length=64, blank=True, default="")
    prompt_version = models.CharField(max_length=64, blank=True, default="")
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    estimated_cost_usd = models.DecimalField(max_digits=10, decimal_places=6, default=0)
    latency_ms = models.PositiveIntegerField(default=0)

    status = models.CharField(max_length=24, choices=STATUS_CHOICES, default="ok", db_index=True)
    grounding_result = models.CharField(max_length=32, choices=GROUNDING_CHOICES, default="pass", db_index=True)
    grounding_details = models.JSONField(default=dict, blank=True)
    error_summary = models.CharField(max_length=255, blank=True, default="")

    feedback_rating = models.CharField(max_length=10, choices=FEEDBACK_CHOICES, blank=True, default="")
    feedback_note = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"[{self.engine_used}/{self.grounding_result}] {self.category_key} W{self.week_number} ({self.trace_id[:8]})"

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "trace_id": self.trace_id,
            "category_key": self.category_key,
            "week_number": self.week_number,
            "output_format": self.output_format,
            "actor_type": self.actor_type,
            "actor_username": self.actor_username,
            "actor_role": self.actor_role,
            "ip_address": self.ip_address,
            "engine_used": self.engine_used,
            "model_name": self.model_name,
            "prompt_version": self.prompt_version,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "estimated_cost_usd": str(self.estimated_cost_usd),
            "latency_ms": self.latency_ms,
            "status": self.status,
            "grounding_result": self.grounding_result,
            "grounding_details": self.grounding_details if isinstance(self.grounding_details, dict) else {},
            "error_summary": self.error_summary,
            "feedback_rating": self.feedback_rating,
            "feedback_note": self.feedback_note,
        }






