import json
from django.db.models import Count, Q
from django.shortcuts import render, get_object_or_404
from django.http import JsonResponse, HttpResponse, Http404
from rest_framework import status, views, viewsets, permissions
from rest_framework.response import Response
from rest_framework.decorators import api_view

from .permissions import IsCMSAdmin, IsPlayerUser, IsPlayerSelfOrCMSAdmin, ReadOnlyOrCMSAdmin
from .models import (
    Category,
    Team,
    Player,
    Referee,
    Fixture,
    MatchEvent,
    GlobalSettings,
    HighlightVideo,
    VisitorComment,
    AuditLog,
    SeasonPrediction,
    PracticeMeasurement,
    FriendlyFixture,
    AIExecutionLog,
)
from .serializers import (
    CategorySerializer,
    TeamSerializer,
    PlayerSerializer,
    FixtureSerializer,
    MatchEventSerializer,
)
from .services import (
    import_state_to_db,
    export_state_from_db,
    build_real_open_season_dict,
    build_category_duty_roster,
    update_duty_roster_assignment,
    update_duty_roster_player_count,
    get_category_duty_eligible_players,
    get_category_completed_duty_player_ids,
    get_category_duty_exempted_player_ids,
    add_duty_roster_exemption,
    remove_duty_roster_exemption,
    record_audit_log,
    summarize_state_diff_for_audit,
    resolve_audit_actor,
)


def home_view(request):
    """
    Renders the main Ruiru Titans portal with server-rendered per-route SEO tags,
    canonical URL, OpenGraph/Twitter cards, and Schema.org SportsTeam JSON-LD.
    """
    from .seo import build_seo_context

    seo = build_seo_context(request.path)
    return render(request, "index.html", {"seo": seo})


def sitemap_xml_view(request):
    """Serve dynamic XML sitemap listing all key public pages."""
    from .seo import render_sitemap_xml

    return HttpResponse(render_sitemap_xml(), content_type="application/xml; charset=utf-8")


def robots_txt_view(request):
    """Serve robots.txt pointing search engines to sitemap.xml."""
    from .seo import SITE_ORIGIN

    body = (
        "User-agent: *\n"
        "Allow: /\n"
        "Disallow: /admin/\n"
        "Disallow: /api/admin/\n"
        f"\nSitemap: {SITE_ORIGIN}/sitemap.xml\n"
    )
    return HttpResponse(body, content_type="text/plain; charset=utf-8")


class HealthCheckAPIView(views.APIView):
    """
    Lightweight liveness and readiness probe endpoint for Kubernetes / K3s.
    Does not serialize tournament state or auto-seed categories.
    - Liveness (default or ?check=live): verifies the WSGI process and request pipeline are responsive.
    - Readiness (?check=ready): additionally verifies database connectivity with a minimal SELECT 1.
    """
    authentication_classes = []
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        check_type = (request.query_params.get("check") or "live").strip().lower()
        if check_type == "ready":
            from django.db import connections
            try:
                with connections["default"].cursor() as cursor:
                    cursor.execute("SELECT 1")
                    cursor.fetchone()
            except Exception:
                return Response(
                    {"status": "unhealthy", "check": "ready", "database": "unavailable"},
                    status=status.HTTP_503_SERVICE_UNAVAILABLE,
                )
            return Response({"status": "ok", "check": "ready", "database": "ok"}, status=status.HTTP_200_OK)
        return Response({"status": "ok", "check": "live"}, status=status.HTTP_200_OK)


class StateAPIView(views.APIView):
    """
    Full tournament state synchronization endpoint.
    GET: Retrieve the complete state dictionary.
    POST: Save full state changes atomically into relational models (requires CMS Administrator).
    """
    permission_classes = [ReadOnlyOrCMSAdmin]

    def get(self, request):
        state = export_state_from_db()
        return Response(state)

    def post(self, request):
        state_data = request.data
        if not state_data or "categories" not in state_data:
            return Response(
                {"error": "Invalid state payload. 'categories' object is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        old_state = export_state_from_db()
        import_state_to_db(state_data)
        updated_state = export_state_from_db()
        for entry in summarize_state_diff_for_audit(old_state, updated_state):
            record_audit_log(
                request,
                event_type=entry.get("event_type", "state_update"),
                action=entry.get("action", "Updated tournament state"),
                target=entry.get("target", ""),
                category_key=entry.get("category_key", ""),
                details=entry.get("details"),
            )
        return Response(updated_state)


class ResetSeasonAPIView(views.APIView):
    """
    Resets the Open League and Ruiru Titans Cup tournaments back to the official season data.
    """
    permission_classes = [IsCMSAdmin]

    def post(self, request):
        from .services import build_default_homepage_data, ensure_archived_open_season
        from .models import VotingRound
        core_teams = [
            {"id": "MAN", "name": "Mancheli", "color": "#C9A227", "players": []},
            {"id": "SS", "name": "Super Strikers", "color": "#B23A2E", "players": []},
            {"id": "RAN", "name": "Rangers", "color": "#3F7A4E", "players": []},
            {"id": "MAS", "name": "Masters", "color": "#D97B29", "players": []},
            {"id": "OXF", "name": "Oxford", "color": "#2E5A8F", "players": []},
        ]
        import_state_to_db({
            "categories": {
                "open": {
                    "label": "Open",
                    "mode": "league",
                    "format": "double",
                    "teams": core_teams,
                    "fixtures": [],
                    "schedule": {"time": "18:00", "days": {3: 1, 4: 1, 5: 1, 6: 1}},
                    "referees": ["Coach Ref", "Main Ref", "Assistant Ref"],
                    "votingConfig": {"team_size": 6, "max_picks_per_position": 2, "include_gk": False},
                }
            },
            "activeCategory": "open",
            "homepage": build_default_homepage_data(),
        })
        ensure_archived_open_season()
        VotingRound.objects.all().delete()
        updated_state = export_state_from_db()
        record_audit_log(
            request,
            event_type="state_update",
            action="Reset season to default core teams",
            target="Open League Season",
            category_key="open",
        )
        return Response({
            "message": "Ruiru Titans season reset with the 5 core teams starting with 0 players.",
            "state": updated_state,
        })


class ReloadCanonicalScheduleAPIView(views.APIView):
    """
    Reloads the canonical tournament schedule and fixtures from initial_tournament_state.json
    into the active database models (requires CMS Administrator).
    """
    permission_classes = [IsCMSAdmin]

    def post(self, request):
        from .services import import_state_to_db, export_state_from_db
        import json
        current_db_state = export_state_from_db()
        seed_path = "tournaments/initial_tournament_state.json"
        with open(seed_path, "r", encoding="utf-8") as f:
            state_dict = json.load(f)
        settings_obj = GlobalSettings.objects.first()
        if settings_obj and settings_obj.homepage_data:
            state_dict["homepage"] = settings_obj.homepage_data
        for cat_key, cat_data in state_dict.get("categories", {}).items():
            db_cat = (current_db_state.get("categories") or {}).get(cat_key)
            if db_cat and "fixtures" in db_cat and "fixtures" in cat_data:
                db_played_by_id = {
                    fx["id"]: fx
                    for fx in db_cat["fixtures"]
                    if fx.get("played") or fx.get("walkover") or (fx.get("events") and len(fx["events"]) > 0)
                }
                cat_data["fixtures"] = [
                    db_played_by_id.get(fx["id"], fx) for fx in cat_data["fixtures"]
                ]
        import_state_to_db(state_dict, soft_delete_missing=False)
        updated_state = export_state_from_db()
        record_audit_log(
            request,
            event_type="state_update",
            action="Reloaded canonical schedule & fixtures from seed file",
            target="Canonical Schedule",
            category_key=state_dict.get("activeCategory", ""),
        )
        return Response({
            "message": "Canonical tournament state successfully reloaded from initial_tournament_state.json.",
            "state": updated_state,
        })


class HomepageAPIView(views.APIView):
    """
    GET: Returns the Club Homepage data (carousel pictures, U13/U15/U17/Wazae jersey photos, upcoming fixtures).
    POST: Updates the Club Homepage data (Admin CMS).
    """
    permission_classes = [ReadOnlyOrCMSAdmin]

    def get(self, request):
        from .services import build_default_homepage_data, persist_homepage_images_to_media
        settings, _ = GlobalSettings.objects.get_or_create(id=1)
        if not settings.homepage_data:
            settings.homepage_data = build_default_homepage_data()
            settings.save(update_fields=["homepage_data"])
        else:
            normalized_hp = persist_homepage_images_to_media(settings.homepage_data)
            if normalized_hp != settings.homepage_data:
                settings.homepage_data = normalized_hp
                settings.save(update_fields=["homepage_data"])
        return Response(settings.homepage_data)

    def post(self, request):
        from .services import build_default_homepage_data, persist_homepage_images_to_media
        payload = request.data
        if not isinstance(payload, dict):
            return Response({"error": "Invalid homepage payload."}, status=status.HTTP_400_BAD_REQUEST)
        settings, _ = GlobalSettings.objects.get_or_create(id=1)
        current = dict(settings.homepage_data or build_default_homepage_data())
        if "carousel" in payload and isinstance(payload["carousel"], list):
            current["carousel"] = payload["carousel"]
        if "jerseys" in payload and isinstance(payload["jerseys"], dict):
            current["jerseys"] = payload["jerseys"]
        if "upcoming_fixtures" in payload and isinstance(payload["upcoming_fixtures"], list):
            current["upcoming_fixtures"] = payload["upcoming_fixtures"]
        settings.homepage_data = persist_homepage_images_to_media(current)
        settings.save(update_fields=["homepage_data"])
        changed_sections = [k for k in ("carousel", "jerseys", "upcoming_fixtures") if k in payload]
        record_audit_log(
            request,
            event_type="homepage",
            action=f"Updated homepage content ({', '.join(changed_sections) or 'general'})",
            target="Club Homepage",
            details={"sections": changed_sections},
        )
        return Response({"success": True, "homepage": settings.homepage_data})


class HomepageImageUploadAPIView(views.APIView):
    """
    POST /api/homepage/upload-image/
    Uploads a carousel or jersey image file (multipart/form-data 'file' or JSON 'image' data URL),
    stores it in MEDIA_ROOT/homepage/, and returns the persistent '/media/homepage/<hash>.<ext>' URL.
    """
    permission_classes = [IsCMSAdmin]

    def post(self, request):
        import hashlib
        from pathlib import Path
        from django.conf import settings
        from .services import save_data_url_image_to_media

        uploaded_file = request.FILES.get("file") or request.FILES.get("image")
        if uploaded_file:
            raw_bytes = uploaded_file.read()
            if not raw_bytes:
                return Response({"error": "Uploaded image file is empty."}, status=status.HTTP_400_BAD_REQUEST)
            orig_ext = Path(uploaded_file.name or "photo.jpg").suffix.lower().lstrip(".")
            if orig_ext not in ("jpg", "jpeg", "png", "webp", "gif", "svg"):
                orig_ext = "jpg"
            if orig_ext == "jpeg":
                orig_ext = "jpg"
            digest = hashlib.sha256(raw_bytes).hexdigest()[:24]
            filename = f"{digest}.{orig_ext}"
            media_dir = settings.MEDIA_ROOT / "homepage"
            media_dir.mkdir(parents=True, exist_ok=True)
            target_path = media_dir / filename
            if not target_path.exists():
                target_path.write_bytes(raw_bytes)
            media_url = (getattr(settings, "MEDIA_URL", "/media/") or "/media/").rstrip("/")
            url = f"{media_url}/homepage/{filename}"
            record_audit_log(
                request,
                event_type="homepage",
                action=f"Uploaded homepage image ({filename})",
                target="Homepage Media",
                details={"url": url, "filename": getattr(uploaded_file, "name", "")},
            )
            return Response({"success": True, "url": url})

        data_url = (request.data or {}).get("image") if isinstance(request.data, dict) else None
        if data_url and isinstance(data_url, str):
            url = save_data_url_image_to_media(data_url)
            record_audit_log(
                request,
                event_type="homepage",
                action="Uploaded homepage image",
                target="Homepage Media",
                details={"url": url},
            )
            return Response({"success": True, "url": url})

        return Response({"error": "No image file or data URL provided."}, status=status.HTTP_400_BAD_REQUEST)


class CategoryListCreateAPIView(views.APIView):
    """
    List and create categories.
    """
    permission_classes = [ReadOnlyOrCMSAdmin]

    def get(self, request):
        categories = Category.objects.all().order_by("key")
        serializer = CategorySerializer(categories, many=True)
        return Response(serializer.data)

    def post(self, request):
        data = request.data
        name = data.get("name", "").strip()
        mode = data.get("mode", "league")
        format_choice = data.get("format", "double")
        if not name:
            return Response({"error": "Category name is required."}, status=status.HTTP_400_BAD_REQUEST)

        # Generate key
        from django.utils.text import slugify
        key = slugify(name) or "cat-" + str(Category.objects.count() + 1)
        if Category.objects.filter(key=key).exists():
            key = f"{key}-{Category.objects.count() + 1}"

        category = Category.objects.create(
            key=key,
            label=name,
            mode=mode,
            format=format_choice,
            schedule_time="18:00",
            schedule_days={3: 1, 4: 1, 5: 1, 6: 1},
        )
        # Initialize with the 5 core teams starting with 0 players
        core_teams_spec = [
            {"team_id": "MAN", "name": "Mancheli", "color": "#C9A227"},
            {"team_id": "SS", "name": "Super Strikers", "color": "#B23A2E"},
            {"team_id": "RAN", "name": "Rangers", "color": "#3F7A4E"},
            {"team_id": "MAS", "name": "Masters", "color": "#D97B29"},
            {"team_id": "OXF", "name": "Oxford", "color": "#2E5A8F"},
        ]
        for ct in core_teams_spec:
            Team.objects.create(category=category, **ct)

        record_audit_log(
            request,
            event_type="category_management",
            action=f"Created competition '{category.label}' ({mode}, {format_choice})",
            target=category.label,
            category_key=category.key,
            details={"mode": mode, "format": format_choice},
        )
        return Response(CategorySerializer(category).data, status=status.HTTP_201_CREATED)


class CategoryDetailAPIView(views.APIView):
    """
    Retrieve, update, and delete categories.
    """
    permission_classes = [ReadOnlyOrCMSAdmin]

    def get(self, request, key):
        cat = get_object_or_404(Category, key=key)
        return Response(cat.to_state_dict())

    def patch(self, request, key):
        cat = get_object_or_404(Category, key=key)
        data = request.data or {}
        if "label" in data and str(data["label"]).strip():
            cat.label = str(data["label"]).strip()
        if "format" in data and data["format"] in ("single", "double"):
            cat.format = data["format"]
        if "note" in data:
            cat.note = str(data["note"])
        if "schedule" in data and isinstance(data["schedule"], dict):
            cat.schedule = data["schedule"]
        if "isEnded" in data:
            cat.is_ended = bool(data["isEnded"])
            if cat.is_ended and not cat.ended_at:
                from django.utils import timezone
                cat.ended_at = timezone.now()
        if "championTeam" in data:
            cat.champion_team = str(data["championTeam"])
        if "referees" in data and isinstance(data["referees"], list):
            cat.referees.all().delete()
            for r_name in data["referees"]:
                clean_name = str(r_name or "").strip()
                if clean_name:
                    Referee.objects.create(category=cat, name=clean_name)
        if "votingConfig" in data and isinstance(data["votingConfig"], dict):
            vc = data["votingConfig"]
            if "team_size" in vc:
                cat.voting_team_size = int(vc["team_size"])
            if "max_picks_per_position" in vc:
                cat.voting_max_picks = int(vc["max_picks_per_position"])
            if "include_gk" in vc:
                cat.voting_include_gk = bool(vc["include_gk"])
        cat.save()
        record_audit_log(
            request,
            event_type="category_management",
            action=f"Updated competition settings for '{cat.label}'",
            target=cat.label,
            category_key=cat.key,
            details={"fields": list(data.keys())},
        )
        return Response(cat.to_state_dict())

    def put(self, request, key):
        return self.patch(request, key)

    def delete(self, request, key):
        cat = get_object_or_404(Category, key=key)
        cat_label = cat.label
        cat_key = cat.key
        cat.delete()
        # Ensure an active category remains
        remaining = Category.objects.first()
        if remaining:
            settings, _ = GlobalSettings.objects.get_or_create(id=1)
            settings.active_category_key = remaining.key
            settings.save()
        record_audit_log(
            request,
            event_type="category_management",
            action=f"Deleted competition '{cat_label}'",
            target=cat_label,
            category_key=cat_key,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class StandingsAPIView(views.APIView):
    """
    Computes standings for a league or group within a category.
    """

    def get(self, request, key):
        category = get_object_or_404(Category, key=key)
        group_letter = request.query_params.get("group", "").strip().upper()

        if category.mode == "league":
            fixtures = category.fixtures.filter(phase="league")
            teams = category.teams.all()
        else:
            if group_letter:
                fixtures = category.fixtures.filter(phase="group", group_letter=group_letter)
                team_ids = [tid for tid, g in (category.group_of or {}).items() if g == group_letter]
                teams = category.teams.filter(team_id__in=team_ids)
            else:
                fixtures = category.fixtures.filter(phase="group")
                teams = category.teams.all()

        table = {
            t.team_id: {
                "id": t.team_id,
                "name": t.name,
                "color": t.color,
                "P": 0,
                "W": 0,
                "D": 0,
                "L": 0,
                "GF": 0,
                "GA": 0,
                "GD": 0,
                "Pts": 0,
            }
            for t in teams
        }

        for f in fixtures:
            if not f.played and not f.events.exists() and not f.walkover_winner_id:
                continue
            hs, as_score = f.score
            h_id = f.home_team.team_id if f.home_team else None
            a_id = f.away_team.team_id if f.away_team else None

            if h_id and h_id in table and a_id and a_id in table:
                table[h_id]["P"] += 1
                table[a_id]["P"] += 1
                table[h_id]["GF"] += hs
                table[h_id]["GA"] += as_score
                table[a_id]["GF"] += as_score
                table[a_id]["GA"] += hs

                if hs > as_score:
                    table[h_id]["W"] += 1
                    table[h_id]["Pts"] += 3
                    table[a_id]["L"] += 1
                elif hs < as_score:
                    table[a_id]["W"] += 1
                    table[a_id]["Pts"] += 3
                    table[h_id]["L"] += 1
                else:
                    table[h_id]["D"] += 1
                    table[a_id]["D"] += 1
                    table[h_id]["Pts"] += 1
                    table[a_id]["Pts"] += 1

        rows = list(table.values())
        for r in rows:
            r["GD"] = r["GF"] - r["GA"]

        rows.sort(key=lambda x: (x["Pts"], x["GD"], x["GF"]), reverse=True)
        for idx, r in enumerate(rows, 1):
            r["pos"] = idx
        return Response(rows)


class H2HComparisonAPIView(views.APIView):
    """
    Returns Head-to-Head (H2H) comparison and form records between two teams.
    Query params: team1, team2
    """

    def get(self, request, key):
        category = get_object_or_404(Category, key=key)
        team1_id = request.query_params.get("team1", "").strip()
        team2_id = request.query_params.get("team2", "").strip()

        if not team1_id or not team2_id:
            return Response(
                {"error": "Both 'team1' and 'team2' query parameters are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        from .services import compute_h2h_comparison
        data = compute_h2h_comparison(category, team1_id, team2_id)
        if not data:
            return Response({"error": "One or both teams not found in this category."}, status=status.HTTP_404_NOT_FOUND)

        return Response(data)


class ExportStandingsCSVView(views.View):
    """
    Streams CSV export of the league / tournament standings table.
    """

    def get(self, request, key):
        import csv
        category = get_object_or_404(Category, key=key)
        from .services import generate_standings_csv_data
        rows = generate_standings_csv_data(category)

        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="ruiru_titans_{category.key}_standings.csv"'

        writer = csv.writer(response)
        for r in rows:
            writer.writerow(r)
        return response


class ExportFixturesCSVView(views.View):
    """
    Streams CSV export of all fixtures and results.
    """

    def get(self, request, key):
        import csv
        category = get_object_or_404(Category, key=key)
        from .services import generate_fixtures_csv_data
        rows = generate_fixtures_csv_data(category)

        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="ruiru_titans_{category.key}_fixtures.csv"'

        writer = csv.writer(response)
        for r in rows:
            writer.writerow(r)
        return response


class ExportFixturesJSONView(views.View):
    """
    Streams a downloadable JSON file of all fixtures, results, events and league info.
    """

    def get(self, request, key=None):
        import json
        from pathlib import Path
        from django.conf import settings

        json_path = settings.BASE_DIR / "league_fixtures_and_results.json"
        if json_path.exists():
            with open(json_path, "r", encoding="utf-8") as f:
                content = f.read()
        else:
            from .services import serialize_full_tournament_state
            state = serialize_full_tournament_state()
            target_key = key or "ruiru-titans-league-oct-nov-2026"
            cat = state.get("categories", {}).get(target_key, {})
            content = json.dumps(cat.get("fixtures", []), indent=2)

        filename = f"ruiru_titans_{key or 'league'}_fixtures_and_results.json"
        response = HttpResponse(content, content_type="application/json")
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        return response


class ExportPlayersCSVView(views.View):
    """
    Streams CSV export of player statistics (goals, assists, cards).
    """

    def get(self, request, key):
        import csv
        category = get_object_or_404(Category, key=key)
        from .services import generate_players_csv_data
        rows = generate_players_csv_data(category)

        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="ruiru_titans_{category.key}_players.csv"'

        writer = csv.writer(response)
        for r in rows:
            writer.writerow(r)
        return response


def match_sheet_view(request, fixture_id):
    """
    Renders an official, printable Match Day Sheet (designed for both screen view and PDF print).
    """
    from .services import get_fixture_match_sheet_context
    context = get_fixture_match_sheet_context(fixture_id)
    if not context:
        return HttpResponse("Fixture not found", status=404)
    return render(request, "match_sheet.html", context)


def category_fixtures_results_pdf_view(request, key):
    """
    Renders an official, high-resolution Fixtures & Results PDF document
    for any active or archived competition (League, Cup, or Tournament).
    Supports auto-print trigger (?auto=1) or direct viewing/saving.
    """
    category = Category.objects.filter(key=key).first()
    if not category:
        category = Category.objects.filter(key__iexact=key).first()

    # If the category isn't in DB yet, auto-seed standard categories if requested
    if not category:
        if key in ("cup", "titans-cup", "ruiru-titans-cup"):
            from .services import build_real_cup_season_dict
            cup_dict = build_real_cup_season_dict()
            import_state_to_db({"categories": {key: cup_dict}, "activeCategory": key})
            category = Category.objects.filter(key=key).first()
        elif key in ("open", "open-league", "league"):
            from .services import build_real_open_season_dict
            open_dict = build_real_open_season_dict()
            import_state_to_db({"categories": {key: open_dict}, "activeCategory": key})
            category = Category.objects.filter(key=key).first()

    if not category:
        raise Http404(f"Category '{key}' not found.")

    from .services import get_category_fixtures_results_pdf_context
    context = get_category_fixtures_results_pdf_context(category)
    context["auto_print"] = request.GET.get("auto") in ("1", "true")
    return render(request, "fixtures_results_pdf.html", context)


def ai_matchweek_report_pdf_view(request, key):
    """
    Renders an official, AI-analyzed Matchweek and Daily dossier report PDF.
    Analyzes raw match JSON data (scores, events, stats, admin reports)
    and produces weekly narrative, day-by-day breakdowns, and tactical insights.
    Supports ?week=<num>, ?auto=1, and ?format=json.
    """
    category = Category.objects.filter(key=key).first()
    if not category:
        category = Category.objects.filter(key__iexact=key).first()
    if not category:
        raise Http404(f"Category '{key}' not found.")

    from .ai_report import get_ai_matchweek_report_context
    week_param = request.GET.get("week")
    week_number = None
    if week_param:
        try:
            week_number = int(week_param)
        except (ValueError, TypeError):
            week_number = None

    context = get_ai_matchweek_report_context(category, week_number=week_number)
    context["auto_print"] = request.GET.get("auto") in ("1", "true")

    output_format = "json" if request.GET.get("format") == "json" else "pdf"
    obs = context.get("observability") or {}
    trace_id = obs.get("trace_id") or ""

    # Fail-open audit persistence: never block user report delivery if logging fails
    try:
        actor_info = resolve_audit_actor(request)
        AIExecutionLog.objects.create(
            trace_id=trace_id,
            category_key=category.key,
            week_number=context.get("week_number"),
            output_format=output_format,
            actor_type=actor_info.get("actor_type", "visitor"),
            actor_username=actor_info.get("actor_username", ""),
            actor_role=actor_info.get("actor_role", ""),
            ip_address=actor_info.get("ip_address", ""),
            engine_used=obs.get("engine_used", "builtin_fallback"),
            model_name=obs.get("model_name", ""),
            prompt_version=obs.get("prompt_version", ""),
            input_tokens=int(obs.get("input_tokens") or 0),
            output_tokens=int(obs.get("output_tokens") or 0),
            estimated_cost_usd=obs.get("estimated_cost_usd") or 0,
            latency_ms=int(obs.get("latency_ms") or 0),
            status=obs.get("status", "ok"),
            grounding_result=obs.get("grounding_result", "pass"),
            grounding_details=obs.get("grounding_details") or {},
            error_summary=obs.get("error_summary", ""),
        )
        record_audit_log(
            request=request,
            event_type="ai_report",
            action=f"Generated AI Matchweek Report ({obs.get('engine_used', 'builtin_fallback')})",
            target=f"{category.key} / W{context.get('week_number')}",
            category_key=category.key,
            details={
                "trace_id": trace_id,
                "engine_used": obs.get("engine_used", ""),
                "model_name": obs.get("model_name", ""),
                "grounding_result": obs.get("grounding_result", ""),
                "latency_ms": int(obs.get("latency_ms") or 0),
                "output_format": output_format,
            },
        )
    except Exception:
        pass

    if output_format == "json":
        payload = json.loads(context["raw_json"])
        payload["ai_analysis"] = context.get("ai", {})
        payload["ai"] = context.get("ai", {})
        payload["trace_id"] = trace_id
        payload["observability"] = {
            "trace_id": trace_id,
            "engine_used": obs.get("engine_used", ""),
            "model_name": obs.get("model_name", ""),
            "prompt_version": obs.get("prompt_version", ""),
            "grounding_result": obs.get("grounding_result", ""),
            "latency_ms": int(obs.get("latency_ms") or 0),
            "input_tokens": int(obs.get("input_tokens") or 0),
            "output_tokens": int(obs.get("output_tokens") or 0),
        }
        response = JsonResponse(payload, safe=False)
        if trace_id:
            response["X-Trace-Id"] = trace_id
        return response

    response = render(request, "ai_matchweek_report_pdf.html", context)
    if trace_id:
        response["X-Trace-Id"] = trace_id
    return response


class FixtureReportAPIView(views.APIView):
    """
    Allows administrators to write and update official game reports for completed matches.
    Public users can view match reports.
    """
    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [permissions.AllowAny()]
        return [IsCMSAdmin()]

    def get(self, request, key, fixture_id):
        category = Category.objects.filter(key=key).first() or Category.objects.filter(key__iexact=key).first()
        if not category:
            return Response({"error": "Category not found"}, status=status.HTTP_404_NOT_FOUND)
        fixture = category.fixtures.filter(fixture_id=fixture_id).first()
        if not fixture:
            return Response({"error": "Fixture not found"}, status=status.HTTP_404_NOT_FOUND)
        return Response({
            "fixture_id": fixture.fixture_id,
            "report": fixture.report or {},
            "played": fixture.played,
        })

    def post(self, request, key, fixture_id):
        from django.utils import timezone
        category = Category.objects.filter(key=key).first() or Category.objects.filter(key__iexact=key).first()
        if not category:
            return Response({"error": "Category not found"}, status=status.HTTP_404_NOT_FOUND)
        fixture = category.fixtures.filter(fixture_id=fixture_id).first()
        if not fixture:
            return Response({"error": "Fixture not found"}, status=status.HTTP_404_NOT_FOUND)

        data = request.data or {}
        report_data = {
            "title": str(data.get("title", "")).strip(),
            "content": str(data.get("content", "")).strip(),
            "motm": str(data.get("motm", "")).strip(),
            "motm_team": str(data.get("motm_team", "")).strip(),
            "tactical_notes": str(data.get("tactical_notes", "")).strip(),
            "attendance": str(data.get("attendance", "")).strip(),
            "weather": str(data.get("weather", "")).strip(),
            "author": request.user.username if (request.user and request.user.is_authenticated) else "admin",
            "updated_at": timezone.now().isoformat(),
        }
        fixture.report = report_data
        fixture.save(update_fields=["report", "updated_at"])

        record_audit_log(
            request,
            event_type="match_update",
            action=f"Saved match report for {fixture.fixture_id}",
            target=f"{fixture.fixture_id}",
            category_key=category.key,
            details={"title": report_data["title"], "motm": report_data["motm"]},
        )

        return Response({
            "success": True,
            "fixture_id": fixture.fixture_id,
            "report": fixture.report,
            "message": f"Match report for {fixture.fixture_id} updated successfully.",
        })

    def delete(self, request, key, fixture_id):
        category = Category.objects.filter(key=key).first() or Category.objects.filter(key__iexact=key).first()
        if not category:
            return Response({"error": "Category not found"}, status=status.HTTP_404_NOT_FOUND)
        fixture = category.fixtures.filter(fixture_id=fixture_id).first()
        if not fixture:
            return Response({"error": "Fixture not found"}, status=status.HTTP_404_NOT_FOUND)

        fixture.report = {}
        fixture.save(update_fields=["report", "updated_at"])

        record_audit_log(
            request,
            event_type="match_update",
            action=f"Removed match report for {fixture.fixture_id}",
            target=f"{fixture.fixture_id}",
            category_key=category.key,
        )

        return Response({
            "success": True,
            "fixture_id": fixture.fixture_id,
            "report": {},
            "message": f"Match report for {fixture.fixture_id} removed successfully.",
        })


class WeeklyMVPAPIView(views.APIView):
    """
    Weekly MVP API endpoint:
    - GET: Returns the latest finalized Weekly MVP (updated every Saturday at 8:00 PM),
           provisional in-progress week, upcoming update schedule, and all past weeks.
    - POST: Allows CMS administrators to force recalculation or sync.
    """
    def get_permissions(self):
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [permissions.AllowAny()]
        return [IsCMSAdmin()]

    def get(self, request, key):
        category = Category.objects.filter(key=key).first() or Category.objects.filter(key__iexact=key).first()
        if not category:
            return Response({"error": "Category not found"}, status=status.HTTP_404_NOT_FOUND)
        from .services import get_weekly_mvp_summary
        data = get_weekly_mvp_summary(category)
        return Response(data)

    def post(self, request, key):
        category = Category.objects.filter(key=key).first() or Category.objects.filter(key__iexact=key).first()
        if not category:
            return Response({"error": "Category not found"}, status=status.HTTP_404_NOT_FOUND)
        from .services import compute_weekly_mvps
        force = bool(request.data.get("force", True))
        data = compute_weekly_mvps(category, force=force)
        record_audit_log(
            request,
            event_type="voting",
            action=f"Recomputed Weekly MVPs for {category.label}",
            target=category.label,
            category_key=category.key,
            details={"force": force},
        )
        return Response({
            "success": True,
            "message": f"Weekly MVPs for {category.label} recomputed successfully.",
            "data": data,
        })


class VotingCurrentAPIView(views.APIView):
    """
    Returns active voting round, candidate options, TOTW, TOTT, and current voter's selections.
    Publicly accessible so everyone can view TOTW and TOTT.
    """

    def get(self, request, key):
        category = get_object_or_404(Category, key=key)
        from .services import get_category_voting_data, get_authenticated_player_from_request
        player_auth = get_authenticated_player_from_request(request)
        voter_id = request.query_params.get("voter_id") or (player_auth["player_id"] if player_auth else None)
        round_id_param = request.query_params.get("round_id")
        round_id = int(round_id_param) if round_id_param and round_id_param.isdigit() else None

        data = get_category_voting_data(category, voter_id=voter_id, round_id=round_id)
        data["authenticated_player"] = player_auth
        return Response(data)


class VotingSubmitAPIView(views.APIView):
    """
    Submits a voter's ballot for positions (GK, DEF, MID, WING, ST).
    Strictly restricted: Only logged-in Ruiru Titans players can vote.
    """
    permission_classes = [permissions.AllowAny]

    def post(self, request, key):
        category = get_object_or_404(Category, key=key)
        from .services import submit_voter_ballot, get_authenticated_player_from_request

        player_auth = get_authenticated_player_from_request(request)
        if not player_auth:
            return Response(
                {"error": "Only logged-in Ruiru Titans players can vote. Please sign in with your player profile."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        if player_auth.get("must_change_password"):
            return Response(
                {"error": "You must change your temporary password before voting or accessing protected player features."},
                status=status.HTTP_403_FORBIDDEN,
            )

        payload = request.data or {}
        voter_id = player_auth["player_id"]
        voter_name = f"{player_auth['name']} ({player_auth['team_name']})"
        round_id = payload.get("round_id")
        votes = payload.get("votes", {})

        if not round_id:
            from .services import get_or_create_active_voting_round
            round_id = get_or_create_active_voting_round(category).id
        if not votes or not isinstance(votes, dict):
            return Response({"error": "votes dictionary is required"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            result = submit_voter_ballot(
                category=category,
                round_id=round_id,
                voter_id=voter_id,
                voter_name=voter_name,
                votes_dict=votes,
                allow_revoting=False,
            )
            result["voter"] = player_auth
            record_audit_log(
                request,
                event_type="voting",
                action=f"Submitted TOTW ballot in {category.label}",
                target=f"Round #{round_id}",
                category_key=category.key,
                details={"round_id": round_id, "picks": len(votes)},
            )
            return Response(result)
        except ValueError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class VotingTOTTAPIView(views.APIView):
    """
    Returns Team of the Tournament computed across all voting rounds by highest average votes.
    Publicly accessible.
    """

    def get(self, request, key):
        category = get_object_or_404(Category, key=key)
        from .services import compute_team_of_tournament
        tott = compute_team_of_tournament(category)
        return Response(tott)


class VotingAdminToggleAPIView(views.APIView):
    """
    Admin control endpoint to open/close voting windows, generate new rounds,
    and configure number of players being voted for (team_size, max_picks_per_position)
    and Goalkeeper (GK) inclusion toggle (include_gk).
    """
    permission_classes = [IsCMSAdmin]

    def post(self, request, key):
        category = get_object_or_404(Category, key=key)
        payload = request.data or {}
        round_id = payload.get("round_id")
        is_open = payload.get("is_open")
        create_new = bool(payload.get("create_new", False))
        title = payload.get("title")
        team_size = payload.get("team_size")
        max_picks_per_position = payload.get("max_picks_per_position")
        include_gk = payload.get("include_gk")

        from .services import admin_toggle_voting_round, get_category_voting_data
        try:
            target_round = admin_toggle_voting_round(
                category=category,
                round_id=round_id,
                is_open=is_open,
                create_new=create_new,
                title=title,
                team_size=team_size,
                max_picks_per_position=max_picks_per_position,
                include_gk=include_gk,
            )
            data = get_category_voting_data(category, round_id=target_round.id)
            record_audit_log(
                request,
                event_type="voting",
                action=(
                    f"Created new voting round '{target_round.title}'"
                    if create_new
                    else f"{'Opened' if target_round.is_open else 'Closed' if is_open is not None else 'Updated'} voting settings ({target_round.title})"
                ),
                target=target_round.title,
                category_key=category.key,
                details={"round_id": target_round.id, "is_open": target_round.is_open},
            )
            return Response({
                "success": True,
                "round": data["round"],
                "all_rounds": data["all_rounds"],
                "voting_config": data["voting_config"],
                "totw": data["totw"],
                "tott": data["tott"],
                "candidates": data["candidates"],
            })
        except ValueError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class VotingFormationUpdateAPIView(views.APIView):
    """
    Admin control endpoint to update the formation and player positions/coordinates
    for Team of the Week (TOTW) or Team of the Season (TOTS/TOTT).
    """
    permission_classes = [IsCMSAdmin]

    def post(self, request, key):
        category = get_object_or_404(Category, key=key)
        payload = request.data or {}
        target = payload.get("target", "totw")
        round_id = payload.get("round_id")
        formation = payload.get("formation")
        lineup = payload.get("lineup")
        reset = bool(payload.get("reset", False))

        from .services import update_voting_formation, get_category_voting_data
        try:
            result = update_voting_formation(
                category=category,
                target=target,
                round_id=round_id,
                formation=formation,
                lineup=lineup,
                reset=reset,
            )
            data = get_category_voting_data(category, round_id=round_id)
            record_audit_log(
                request,
                event_type="voting",
                action=f"Updated {str(target).upper()} formation ({result.get('formation') or 'custom'})",
                target=str(target).upper(),
                category_key=category.key,
                details={"target": target, "formation": result.get("formation"), "reset": reset},
            )
            return Response({
                "success": True,
                "target": target,
                "formation": result.get("formation"),
                "round": data["round"],
                "totw": data["totw"],
                "totw_formation": data.get("totw_formation", ""),
                "tott": data["tott"],
                "tots_formation": data.get("tots_formation", ""),
            })
        except ValueError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class AuthSessionAPIView(views.APIView):
    """
    Returns current authentication status for CMS Admin and Club Player.
    Enforces that player and manager are mutually exclusive (cannot be signed in together).
    """
    authentication_classes = []
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        from django.contrib.auth.models import User
        from .services import (
            get_authenticated_cms_from_request,
            get_authenticated_player_from_request,
            create_signed_token,
            get_cms_user_credential_fingerprint,
        )
        cms_user = get_authenticated_cms_from_request(request)
        player_user = get_authenticated_player_from_request(request)

        # Enforce mutual exclusivity: player and manager cannot be signed in at the same time
        if cms_user and player_user:
            request.session.pop("titans_player", None)
            player_user = None

        cms_token = None
        if cms_user:
            cms_token = create_signed_token(cms_user, salt="titans-cms-auth")
            if hasattr(request, "session"):
                u_obj = User.objects.filter(username__iexact=cms_user.get("username", "")).first()
                sess_payload = dict(cms_user)
                if u_obj:
                    sess_payload["_cv"] = get_cms_user_credential_fingerprint(u_obj)
                request.session["titans_cms"] = sess_payload

        return Response({
            "cms_authenticated": bool(cms_user),
            "cms_user": cms_user,
            "token": cms_token,
            "player_authenticated": bool(player_user),
            "player": player_user,
        })


class CMSLoginAPIView(views.APIView):
    """
    Authenticates Administrators to enter the Admin Dashboard.
    Does not auto-login to Django's /admin/ session so /admin/ always requires a password.
    Automatically logs off any former player account in this browser.
    """
    authentication_classes = []
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        from django.contrib.auth import authenticate
        from django.contrib.auth.models import User
        from .services import (
            create_signed_token,
            get_cms_user_credential_fingerprint,
            build_cms_user_payload,
            get_client_ip,
            check_auth_rate_limit,
            record_auth_failure,
            clear_auth_failures,
        )
        from .models import get_or_create_cms_profile

        payload = request.data or {}
        username = str(payload.get("username", "")).strip()
        password = str(payload.get("password", "")).strip()
        client_ip = get_client_ip(request)

        if check_auth_rate_limit("cms_login", client_ip, username):
            return Response(
                {"error": "Too many login attempts. Please wait a few minutes and try again."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        if not username or not password:
            return Response(
                {"error": "Username and password are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        matched_user = User.objects.filter(username__iexact=username).first()
        auth_username = matched_user.username if matched_user else username

        user = authenticate(request, username=auth_username, password=password)
        if not user or not user.is_active or not (user.is_staff or user.is_superuser):
            record_auth_failure("cms_login", client_ip, username)
            record_audit_log(
                request,
                event_type="login_failed",
                action=f"Failed CMS login attempt for '{username}'",
                target=username,
                actor_type="cms",
                actor_username=username,
                actor_name=f"{username} (Attempt)",
                actor_role="cms",
                details={"reason": "Invalid credentials or inactive account"},
            )
            return Response(
                {"error": "Invalid Admin credentials. Please check your admin username and password."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        profile = get_or_create_cms_profile(user)
        if profile.is_blocked:
            record_audit_log(
                request,
                event_type="login_failed",
                action=f"Blocked CMS account '{user.username}' attempted login",
                target=user.username,
                actor_type="cms",
                actor_id=str(user.id),
                actor_username=user.username,
                actor_name=f"{user.username} ({profile.user_type.replace('_', ' ').title()})",
                actor_role=profile.user_type,
                details={"reason": "Account blocked"},
            )
            return Response(
                {"error": "This account has been blocked by a Superadmin."},
                status=status.HTTP_403_FORBIDDEN,
            )

        clear_auth_failures("cms_login", client_ip, username)

        # Log off former player session immediately
        if hasattr(request, "session"):
            request.session.pop("titans_player", None)

        cms_profile = build_cms_user_payload(user)
        if hasattr(request, "session"):
            request.session["titans_cms"] = {
                **cms_profile,
                "_cv": get_cms_user_credential_fingerprint(user),
            }
        token = create_signed_token(cms_profile, salt="titans-cms-auth")
        role_label = (cms_profile.get("user_type") or "admin").replace("_", " ").title()
        record_audit_log(
            request,
            event_type="login",
            action=f"CMS Login ({role_label})",
            target=user.username,
            actor_type="cms",
            actor_id=str(user.id),
            actor_username=user.username,
            actor_name=f"{user.username} ({role_label})",
            actor_role=cms_profile.get("user_type") or "admin",
            details={"method": "cms-login"},
        )
        return Response({
            "success": True,
            "role": "cms",
            "cms_user": cms_profile,
            "token": token,
            "logged_off_former": "player",
        })


class PlayerLoginAPIView(views.APIView):
    """
    Authenticates a registered Ruiru Titans player using username and password
    so their permanent player_id is used for TOTW/TOTT voting and player identification.
    Automatically logs off any former manager/admin account in this browser.
    """
    authentication_classes = []
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        from django.contrib.auth import logout
        from .services import (
            authenticate_player_credentials,
            get_client_ip,
            check_auth_rate_limit,
            record_auth_failure,
            clear_auth_failures,
        )
        payload = request.data or {}
        username = str(payload.get("username", "")).strip() or None
        password = str(payload.get("password", "")).strip() or None
        player_id = str(payload.get("player_id", "")).strip() or None
        access_code = str(payload.get("access_code", "")).strip() or None
        category_key = str(payload.get("category_key", "")).strip() or None

        ident = username or player_id or ""
        client_ip = get_client_ip(request)
        if check_auth_rate_limit("player_login", client_ip, ident):
            return Response(
                {"error": "Too many login attempts. Please wait a few minutes and try again."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        try:
            profile, token = authenticate_player_credentials(
                player_id=player_id,
                access_code=access_code,
                category_key=category_key,
                username=username,
                password=password,
            )
            clear_auth_failures("player_login", client_ip, ident)
            # Log off former manager/admin session immediately
            if hasattr(request, "session"):
                request.session.pop("titans_cms", None)
                logout(request)
                request.session["titans_player"] = profile
            record_audit_log(
                request,
                event_type="login",
                action=f"Player Login (@{profile.get('username') or profile.get('player_id')})",
                target=profile.get("name") or ident,
                category_key=profile.get("category_key") or "",
                actor_type="player",
                actor_id=str(profile.get("player_id") or ""),
                actor_username=profile.get("username") or "",
                actor_name=f"{profile.get('name') or ident} ({profile.get('team_name') or 'Free Agent'})",
                actor_role="player",
                details={"team": profile.get("team_name") or ""},
            )
            return Response({
                "success": True,
                "role": "player",
                "player": profile,
                "token": token,
                "must_change_password": profile.get("must_change_password", False),
                "logged_off_former": "cms",
            })
        except ValueError as e:
            record_auth_failure("player_login", client_ip, ident)
            record_audit_log(
                request,
                event_type="login_failed",
                action=f"Failed player login attempt for '{ident}'",
                target=ident,
                category_key=category_key or "",
                actor_type="player",
                actor_username=ident,
                actor_name=f"{ident or 'Unknown'} (Attempt)",
                actor_role="player",
                details={"reason": str(e)},
            )
            return Response({"error": str(e)}, status=status.HTTP_401_UNAUTHORIZED)


class AdminPlayerRegisterAPIView(views.APIView):
    """
    Admin registers a new player.
    Generates a 4-digit activation code and flags must_change_password=True.
    """
    permission_classes = [IsCMSAdmin]

    def post(self, request):
        from .services import register_player_by_admin
        payload = request.data or {}
        first_name = payload.get("first_name") or payload.get("firstName")
        surname = payload.get("surname")
        name = payload.get("name")
        username = payload.get("username")
        team_id = payload.get("team_id") or payload.get("teamId")
        category_key = payload.get("category_key") or payload.get("categoryKey") or "open"
        position = payload.get("position", "")
        jersey_number = payload.get("jersey_number") or payload.get("jerseyNumber")
        date_of_birth = payload.get("date_of_birth") or payload.get("dob")
        active_foot = payload.get("active_foot") or payload.get("activeFoot") or "right"
        preferred_positions = payload.get("preferred_positions") or payload.get("preferredPositions")

        try:
            player, code = register_player_by_admin(
                category_key=category_key,
                team_id=team_id,
                name=name,
                username=username,
                position=position,
                jersey_number=jersey_number,
                first_name=first_name,
                surname=surname,
                date_of_birth=date_of_birth,
                active_foot=active_foot,
                preferred_positions=preferred_positions,
            )
            record_audit_log(
                request,
                event_type="player_management",
                action=f"Registered player '{player.name}' (@{player.username})",
                target=f"{player.name} ({player.team.name if player.team else 'No Team'})",
                category_key=category_key,
                details={"player_id": player.player_id, "team_id": team_id, "position": player.position},
            )
            return Response({
                "success": True,
                "player": player.to_dict(),
                "code": code,
                "username": player.username,
                "message": f"Player '{player.name}' registered successfully! Username: @{player.username}. 4-digit code: {code}",
            }, status=status.HTTP_201_CREATED)
        except ValueError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class PlayerUpdateProfileAPIView(views.APIView):
    """
    POST /api/players/update-profile/
    Allows logged-in player (or CMS Admin) to update player personal details:
    first_name, surname, date_of_birth, username, active_foot, preferred_positions.
    """
    def post(self, request):
        from .services import (
            get_authenticated_player_from_request,
            get_authenticated_cms_from_request,
            update_player_profile,
        )
        payload = request.data or {}
        auth_player = get_authenticated_player_from_request(request)
        auth_cms = get_authenticated_cms_from_request(request)

        target_player = None
        if auth_cms:
            player_id = payload.get("player_id") or payload.get("id") or payload.get("username")
            category_key = payload.get("category_key") or payload.get("categoryKey")
            qs = Player.objects.filter(is_unknown=False)
            if category_key:
                qs = qs.filter(Q(team__category__key=category_key) | Q(category__key=category_key))
            if player_id:
                target_player = qs.filter(
                    Q(player_id=player_id) | Q(username__iexact=player_id) | Q(name__iexact=player_id)
                ).first()

        if not target_player and auth_player:
            pid = auth_player.get("player_id") or auth_player.get("id")
            cat_k = auth_player.get("category_key")
            qs = Player.objects.filter(is_unknown=False)
            if cat_k:
                qs = qs.filter(Q(team__category__key=cat_k) | Q(category__key=cat_k))
            target_player = qs.filter(Q(player_id=pid) | Q(username__iexact=auth_player.get("username"))).first()

        if not target_player:
            return Response({"error": "Authentication required to update player profile."}, status=status.HTTP_401_UNAUTHORIZED)

        try:
            updated_player = update_player_profile(target_player, payload)
            p_dict = updated_player.to_dict()
            eff_cat = updated_player.effective_category
            p_dict["team_id"] = updated_player.team.team_id if updated_player.team else None
            p_dict["team_name"] = updated_player.team.name if updated_player.team else "Free Agent"
            p_dict["team_color"] = updated_player.team.color if updated_player.team else "#8E8E93"
            p_dict["category_key"] = eff_cat.key if eff_cat else ""
            p_dict["first_name"] = updated_player.first_name
            p_dict["surname"] = updated_player.surname
            p_dict["dob"] = str(updated_player.date_of_birth) if updated_player.date_of_birth else ""
            p_dict["date_of_birth"] = str(updated_player.date_of_birth) if updated_player.date_of_birth else ""
            p_dict["active_foot"] = updated_player.active_foot
            p_dict["position"] = updated_player.position or (
                updated_player.preferred_positions[0] if (isinstance(updated_player.preferred_positions, list) and updated_player.preferred_positions) else ""
            )
            p_dict["preferred_positions"] = updated_player.preferred_positions
            p_dict["preferredPositions"] = updated_player.preferred_positions
            # Update session if player is logged in
            if hasattr(request, "session") and "titans_player" in request.session:
                request.session["titans_player"] = p_dict
            record_audit_log(
                request,
                event_type="player_management",
                action=f"Updated player profile for {updated_player.name} (@{updated_player.username})",
                target=f"{updated_player.name} ({p_dict['team_name']})",
                category_key=p_dict["category_key"],
                details={"player_id": updated_player.player_id},
            )
            return Response({
                "success": True,
                "message": f"Personal details for @{updated_player.username} updated successfully!",
                "player": p_dict,
            })
        except ValueError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class AdminPlayerResetPasswordAPIView(views.APIView):
    """
    Admin resets a player's password using their username.
    Generates a new 4-digit code and requires them to change password upon next login.
    """
    permission_classes = [IsCMSAdmin]

    def post(self, request):
        from .services import reset_player_password_by_admin
        payload = request.data or {}
        username = (
            payload.get("username")
            or payload.get("player_number")
            or payload.get("jersey_number")
            or payload.get("identifier")
        )
        category_key = payload.get("category_key") or payload.get("categoryKey")
        team_id = payload.get("team_id") or payload.get("teamId")

        try:
            player, code = reset_player_password_by_admin(
                username, category_key=category_key, team_id=team_id
            )
            record_audit_log(
                request,
                event_type="player_management",
                action=f"Reset temporary password for {player.name} (@{player.username})",
                target=f"{player.name} ({player.team.name if player.team else 'Free Agent'})",
                category_key=player.effective_category.key if player.effective_category else (category_key or ""),
                details={"player_id": player.player_id},
            )
            return Response({
                "success": True,
                "username": player.username,
                "player_id": player.player_id,
                "name": player.name,
                "jersey_number": player.jersey_number,
                "team_name": player.team.name if player.team else "Free Agent",
                "code": code,
                "is_active": player.is_active,
                "message": f"Password reset for @{player.username} ({player.name}). 4-digit temporary code: {code}",
            })
        except ValueError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class AdminPlayerToggleStatusAPIView(views.APIView):
    """
    POST /api/admin/players/toggle-status/
    Admin disables or re-enables a player's account.
    Disabled player accounts cannot authenticate or access dashboard.
    """
    permission_classes = [IsCMSAdmin]

    def post(self, request):
        from .services import set_player_active_status_admin
        payload = request.data or {}
        player_ident = (
            payload.get("player_id")
            or payload.get("username")
            or payload.get("player_number")
            or payload.get("identifier")
        )
        is_active = payload.get("is_active") if payload.get("is_active") is not None else payload.get("isActive")
        team_id = payload.get("team_id") or payload.get("teamId")
        category_key = payload.get("category_key") or payload.get("categoryKey")

        try:
            player, new_status = set_player_active_status_admin(
                player_ident=player_ident,
                is_active=is_active,
                team_id=team_id,
                category_key=category_key,
            )
            status_text = "activated" if new_status else "disabled"
            record_audit_log(
                request,
                event_type="player_management",
                action=f"{status_text.capitalize()} player account @{player.username} ({player.name})",
                target=player.name,
                category_key=player.effective_category.key if player.effective_category else (category_key or ""),
                details={"player_id": player.player_id, "is_active": new_status},
            )
            return Response({
                "success": True,
                "player_id": player.player_id,
                "username": player.username,
                "name": player.name,
                "is_active": new_status,
                "message": f"Player account @{player.username} ({player.name}) has been {status_text}.",
            })
        except ValueError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class AdminPlayerReleaseNumberAPIView(views.APIView):
    """
    POST /api/admin/players/release-number/
    Admin releases the jersey number from a player so it is unassigned and available
    for another player to use.
    """
    permission_classes = [IsCMSAdmin]

    def post(self, request):
        from .services import release_player_jersey_admin
        payload = request.data or {}
        player_ident = (
            payload.get("player_id")
            or payload.get("username")
            or payload.get("player_number")
            or payload.get("identifier")
        )
        team_id = payload.get("team_id") or payload.get("teamId")
        category_key = payload.get("category_key") or payload.get("categoryKey")

        try:
            player, old_num = release_player_jersey_admin(
                player_ident=player_ident,
                team_id=team_id,
                category_key=category_key,
            )
            record_audit_log(
                request,
                event_type="player_management",
                action=f"Released jersey #{old_num} from {player.name}",
                target=player.name,
                category_key=player.effective_category.key if player.effective_category else (category_key or ""),
                details={"player_id": player.player_id, "released_number": old_num},
            )
            return Response({
                "success": True,
                "player_id": player.player_id,
                "username": player.username,
                "name": player.name,
                "released_number": old_num,
                "message": f"Jersey #{old_num} successfully released from {player.name}."
                if old_num is not None
                else f"Player {player.name} had no jersey number assigned.",
            })
        except ValueError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class AdminPlayerUpdatePositionAPIView(views.APIView):
    """
    POST /api/admin/players/update-position/
    Allows an administrator to manually set, change, or clear a player's tactical position.
    """
    permission_classes = [IsCMSAdmin]

    def post(self, request):
        from .services import update_player_position_by_admin
        payload = request.data or {}
        player_ident = (
            payload.get("player_id")
            or payload.get("id")
            or payload.get("username")
            or payload.get("identifier")
        )
        position = payload.get("position", "")
        team_id = payload.get("team_id") or payload.get("teamId")
        category_key = payload.get("category_key") or payload.get("categoryKey")

        try:
            player = update_player_position_by_admin(
                player_ident=player_ident,
                position=position,
                team_id=team_id,
                category_key=category_key,
            )
            record_audit_log(
                request,
                event_type="player_management",
                action=f"Updated position for {player.name} to {player.position or 'Unassigned'}",
                target=player.name,
                category_key=player.effective_category.key if player.effective_category else (category_key or ""),
                details={"player_id": player.player_id, "position": player.position},
            )
            return Response({
                "success": True,
                "player_id": player.player_id,
                "username": player.username,
                "name": player.name,
                "position": player.position,
                "team_id": player.team.team_id if player.team else None,
                "message": f"Position for {player.name} updated to '{player.position or 'Unassigned'}'.",
            })
        except ValueError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class AdminPlayerUpdateUsernameAPIView(views.APIView):
    """
    POST /api/admin/players/update-username/
    Allows an administrator to manually edit a player's username.
    """
    permission_classes = [IsCMSAdmin]

    def post(self, request):
        from .services import update_player_username_by_admin
        payload = request.data or {}
        player_ident = (
            payload.get("player_id")
            or payload.get("id")
            or payload.get("username")
            or payload.get("identifier")
        )
        new_username = payload.get("new_username") or payload.get("username") or payload.get("newUsername")
        team_id = payload.get("team_id") or payload.get("teamId")
        category_key = payload.get("category_key") or payload.get("categoryKey")

        try:
            player = update_player_username_by_admin(
                player_ident=player_ident,
                new_username=new_username,
                team_id=team_id,
                category_key=category_key,
            )
            record_audit_log(
                request,
                event_type="player_management",
                action=f"Updated username for {player.name} to @{player.username}",
                target=player.name,
                category_key=player.effective_category.key if player.effective_category else (category_key or ""),
                details={"player_id": player.player_id, "username": player.username},
            )
            return Response({
                "success": True,
                "player_id": player.player_id,
                "username": player.username,
                "name": player.name,
                "team_id": player.team.team_id if player.team else None,
                "message": f"Username for {player.name} updated to '@{player.username}'.",
            })
        except ValueError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class PlayerChangePasswordAPIView(views.APIView):
    """
    Player changes their password from temporary 4-digit code to their personal password,
    granting full access to the Player Dashboard.
    """

    def post(self, request):
        from .services import (
            change_player_password,
            get_authenticated_player_from_request,
            get_client_ip,
            check_auth_rate_limit,
            record_auth_failure,
            clear_auth_failures,
        )
        payload = request.data or {}
        new_password = payload.get("new_password") or payload.get("newPassword")
        confirm_password = payload.get("confirm_password") or payload.get("confirmPassword")
        current_code = payload.get("current_code") or payload.get("currentCode")
        username = (
            payload.get("username")
            or payload.get("player_id")
            or payload.get("playerId")
            or payload.get("id")
        )

        if confirm_password is not None and str(confirm_password).strip() != str(new_password or "").strip():
            return Response(
                {"error": "New password and confirmation do not match."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        authed_player = get_authenticated_player_from_request(request)
        if authed_player:
            # If authenticated as a player, they can ONLY change their own password!
            authed_id = str(authed_player.get("player_id", "")).strip().lower()
            authed_user = str(authed_player.get("username", "")).strip().lower()
            if username:
                clean_target = str(username).strip().lower()
                if clean_target != authed_id and clean_target != authed_user:
                    return Response(
                        {"error": "Forbidden: You cannot change another player's password."},
                        status=status.HTTP_403_FORBIDDEN,
                    )
            target = authed_player
            ident_for_rl = authed_id or authed_user
        else:
            if not username:
                return Response(
                    {"error": "Player username or ID is required."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            target = username
            ident_for_rl = str(username).strip()

        client_ip = get_client_ip(request)
        if check_auth_rate_limit("player_pw_change", client_ip, ident_for_rl):
            return Response(
                {"error": "Too many password change attempts. Please wait a few minutes and try again."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        try:
            profile, token = change_player_password(
                player_or_ident=target,
                new_password=new_password,
                current_code=current_code,
            )
            clear_auth_failures("player_pw_change", client_ip, ident_for_rl)
            request.session["titans_player"] = profile
            record_audit_log(
                request,
                event_type="password_change",
                action=f"Player changed password (@{profile.get('username') or profile.get('player_id')})",
                target=profile.get("name") or ident_for_rl,
                category_key=profile.get("category_key") or "",
                actor_type="player",
                actor_id=str(profile.get("player_id") or ""),
                actor_username=profile.get("username") or "",
                actor_name=f"{profile.get('name') or ident_for_rl} ({profile.get('team_name') or 'Free Agent'})",
                actor_role="player",
            )
            return Response({
                "success": True,
                "player": profile,
                "token": token,
                "message": "Password updated successfully! Welcome to your Player Dashboard.",
            })
        except ValueError as e:
            record_auth_failure("player_pw_change", client_ip, ident_for_rl)
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class CMSChangePasswordAPIView(views.APIView):
    """
    POST /api/auth/cms-change-password/
    Allows an authenticated Manager / Staff Admin to change their password.
    Requires verification of their current password.
    """
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        from django.contrib.auth import update_session_auth_hash
        from django.contrib.auth.models import User
        from .services import (
            get_authenticated_cms_from_request,
            create_signed_token,
            get_cms_user_credential_fingerprint,
            get_client_ip,
            check_auth_rate_limit,
            record_auth_failure,
            clear_auth_failures,
        )

        cms_info = get_authenticated_cms_from_request(request)
        if not cms_info or not cms_info.get("username"):
            return Response(
                {"error": "Unauthorized. You must be signed in as Manager to change your password."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        username = cms_info["username"]
        client_ip = get_client_ip(request)
        if check_auth_rate_limit("cms_pw_change", client_ip, username):
            return Response(
                {"error": "Too many password change attempts. Please wait a few minutes and try again."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        payload = request.data or {}
        current_password = str(payload.get("current_password") or payload.get("currentPassword") or "").strip()
        new_password = str(payload.get("new_password") or payload.get("newPassword") or "").strip()
        confirm_password = str(payload.get("confirm_password") or payload.get("confirmPassword") or "").strip()

        if not current_password:
            return Response({"error": "Current manager password is required."}, status=status.HTTP_400_BAD_REQUEST)

        if not new_password:
            return Response({"error": "New password is required."}, status=status.HTTP_400_BAD_REQUEST)

        if len(new_password) < 4:
            return Response({"error": "New password must be at least 4 characters long."}, status=status.HTTP_400_BAD_REQUEST)

        if confirm_password and new_password != confirm_password:
            return Response({"error": "New password and confirmation do not match."}, status=status.HTTP_400_BAD_REQUEST)

        user = User.objects.filter(username__iexact=username).first()
        if not user or not (user.is_staff or user.is_superuser):
            return Response({"error": "Manager account not found or lacks administrative privileges."}, status=status.HTTP_404_NOT_FOUND)

        if not user.check_password(current_password):
            record_auth_failure("cms_pw_change", client_ip, username)
            return Response({"error": "Current manager password is incorrect."}, status=status.HTTP_400_BAD_REQUEST)

        from django.contrib.auth.password_validation import validate_password
        from django.core.exceptions import ValidationError
        try:
            validate_password(new_password, user=user)
        except ValidationError as e:
            return Response({"error": " ".join(e.messages)}, status=status.HTTP_400_BAD_REQUEST)

        user.set_password(new_password)
        user.save()
        clear_auth_failures("cms_pw_change", client_ip, username)

        if hasattr(request, "user") and request.user.is_authenticated:
            update_session_auth_hash(request, user)

        cms_profile = {
            "role": "cms",
            "username": user.username,
            "email": user.email,
        }
        request.session["titans_cms"] = {
            **cms_profile,
            "_cv": get_cms_user_credential_fingerprint(user),
        }
        token = create_signed_token(cms_profile, salt="titans-cms-auth")
        record_audit_log(
            request,
            event_type="password_change",
            action=f"CMS user changed password ({user.username})",
            target=user.username,
            actor_type="cms",
            actor_id=str(user.id),
            actor_username=user.username,
            actor_name=f"{user.username} ({(cms_info.get('user_type') or 'admin').replace('_', ' ').title()})",
            actor_role=cms_info.get("user_type") or "admin",
        )

        return Response({
            "success": True,
            "message": "Manager password changed successfully!",
            "cms_user": cms_profile,
            "token": token,
        })


class CMSUsersAPIView(views.APIView):
    """
    Manage CMS / Admin / Custom Users and their granular capability checkboxes.
    - Superadmin: full control, including downgrading, deleting, or blocking an Admin.
    - Admin: all capabilities ticked by default EXCEPT downgrading, deleting, or blocking an Admin.
    - Other user types: customizable via checkboxes.
    """
    permission_classes = [IsCMSAdmin]

    def _get_actor(self, request):
        from django.contrib.auth.models import User
        from .models import get_or_create_cms_profile
        from .services import get_authenticated_cms_from_request

        cms_info = get_authenticated_cms_from_request(request)
        if not cms_info:
            return None, None, {}
        actor_user = User.objects.filter(username__iexact=cms_info.get("username", "")).first()
        if not actor_user:
            return None, None, {}
        actor_profile = get_or_create_cms_profile(actor_user)
        return actor_user, actor_profile, actor_profile.get_effective_permissions()

    def _sanitize_permissions(self, raw_perms, user_type, actor_is_superadmin):
        from .models import CMS_PERMISSION_KEYS, get_default_permissions_for_type

        if user_type == "superadmin":
            return {k: True for k in CMS_PERMISSION_KEYS}

        base = get_default_permissions_for_type(user_type)
        if isinstance(raw_perms, dict):
            for k in CMS_PERMISSION_KEYS:
                if k in raw_perms:
                    base[k] = bool(raw_perms[k])

        # Only superadmin can grant admin-control permissions or user management
        if not actor_is_superadmin:
            base["downgrade_admin"] = False
            base["delete_admin"] = False
            base["block_admin"] = False
            base["manage_users"] = False
        return base

    def get(self, request):
        from django.contrib.auth.models import User
        from django.db.models import Q
        from .models import (
            CMS_PERMISSION_DEFINITIONS,
            CMS_USER_TYPES,
            get_default_permissions_for_type,
            get_or_create_cms_profile,
        )

        actor_user, actor_profile, actor_perms = self._get_actor(request)
        if not actor_user:
            return Response({"error": "Authentication required."}, status=status.HTTP_401_UNAUTHORIZED)

        is_superadmin = bool(
            (actor_user and getattr(actor_user, "is_superuser", False))
            or (actor_profile and getattr(actor_profile, "user_type", "") == "superadmin")
        )

        users_qs = (
            User.objects.filter(Q(is_staff=True) | Q(is_superuser=True) | Q(cms_profile__isnull=False))
            .distinct()
            .order_by("id")
        )
        users_list = [get_or_create_cms_profile(u).to_dict() for u in users_qs]

        return Response({
            "status": "success",
            "users": users_list,
            "user_types": [
                {
                    "key": k,
                    "label": lbl,
                    "default_permissions": get_default_permissions_for_type(k),
                }
                for k, lbl in CMS_USER_TYPES
            ],
            "permission_definitions": [
                {"key": k, "label": lbl} for k, lbl in CMS_PERMISSION_DEFINITIONS
            ],
            "actor_is_superadmin": is_superadmin,
            "actor_permissions": actor_perms,
        })

    def post(self, request):
        from django.contrib.auth.models import User
        from .models import CMSUserProfile, CMS_USER_TYPES

        actor_user, actor_profile, actor_perms = self._get_actor(request)
        if not actor_user:
            return Response({"error": "Authentication required."}, status=status.HTTP_401_UNAUTHORIZED)

        actor_is_superadmin = bool(
            (actor_user and getattr(actor_user, "is_superuser", False))
            or (actor_profile and getattr(actor_profile, "user_type", "") == "superadmin")
        )
        if not actor_is_superadmin:
            return Response({"error": "Only a Superadmin can create users."}, status=status.HTTP_403_FORBIDDEN)

        payload = request.data or {}
        username = str(payload.get("username", "")).strip()
        email = str(payload.get("email", "")).strip()
        password = str(payload.get("password", "")).strip()
        user_type = str(payload.get("user_type", "admin")).strip()

        valid_types = {k for k, _ in CMS_USER_TYPES}
        if user_type not in valid_types:
            return Response({"error": f"Invalid user_type '{user_type}'."}, status=status.HTTP_400_BAD_REQUEST)
        if user_type == "superadmin" and not actor_is_superadmin:
            return Response({"error": "Only a Superadmin can create another Superadmin."}, status=status.HTTP_403_FORBIDDEN)
        if not username:
            return Response({"error": "Username is required."}, status=status.HTTP_400_BAD_REQUEST)
        if len(password) < 4:
            return Response({"error": "Password must be at least 4 characters."}, status=status.HTTP_400_BAD_REQUEST)
        if User.objects.filter(username__iexact=username).exists():
            return Response({"error": f"Username '{username}' is already taken."}, status=status.HTTP_400_BAD_REQUEST)

        perms = self._sanitize_permissions(payload.get("permissions"), user_type, actor_is_superadmin)
        new_user = User.objects.create_user(
            username=username,
            email=email,
            password=password,
            is_staff=True,
            is_superuser=(user_type == "superadmin"),
            is_active=True,
        )
        profile = CMSUserProfile.objects.create(
            user=new_user,
            user_type=user_type,
            permissions=perms,
            is_blocked=False,
            created_by=actor_user,
        )
        record_audit_log(
            request,
            event_type="user_management",
            action=f"Created CMS user '{username}' ({user_type})",
            target=username,
            details={"user_type": user_type, "email": email},
        )
        return Response({
            "status": "success",
            "message": f"User '{username}' created as {user_type}.",
            "user": profile.to_dict(),
        }, status=status.HTTP_201_CREATED)

    def patch(self, request, user_id=None):
        from django.contrib.auth.models import User
        from .models import CMS_USER_TYPES, get_or_create_cms_profile

        actor_user, actor_profile, actor_perms = self._get_actor(request)
        if not actor_user:
            return Response({"error": "Authentication required."}, status=status.HTTP_401_UNAUTHORIZED)

        actor_is_superadmin = bool(
            (actor_user and getattr(actor_user, "is_superuser", False))
            or (actor_profile and getattr(actor_profile, "user_type", "") == "superadmin")
        )
        if not actor_is_superadmin:
            return Response({"error": "Only a Superadmin can assign or modify user privileges."}, status=status.HTTP_403_FORBIDDEN)

        target_user = User.objects.filter(id=user_id).first()
        if not target_user:
            return Response({"error": "User not found."}, status=status.HTTP_404_NOT_FOUND)
        target_profile = get_or_create_cms_profile(target_user)

        if target_profile.user_type == "superadmin" and not actor_is_superadmin:
            return Response({"error": "Only a Superadmin can modify a Superadmin account."}, status=status.HTTP_403_FORBIDDEN)

        payload = request.data or {}
        new_type = payload.get("user_type")
        if new_type is not None:
            new_type = str(new_type).strip()
            valid_types = {k for k, _ in CMS_USER_TYPES}
            if new_type not in valid_types:
                return Response({"error": f"Invalid user_type '{new_type}'."}, status=status.HTTP_400_BAD_REQUEST)
            if new_type == "superadmin" and not actor_is_superadmin:
                return Response({"error": "Only a Superadmin can promote a user to Superadmin."}, status=status.HTTP_403_FORBIDDEN)
            if target_profile.user_type == "admin" and new_type not in ("admin", "superadmin"):
                if not actor_is_superadmin and not actor_perms.get("downgrade_admin"):
                    return Response({"error": "Only a Superadmin (or a user with Downgrade Admin permission) can downgrade an Admin."}, status=status.HTTP_403_FORBIDDEN)
            target_profile.user_type = new_type

        if "is_blocked" in payload:
            want_blocked = bool(payload["is_blocked"])
            if target_user.id == actor_user.id and want_blocked:
                return Response({"error": "You cannot block your own account."}, status=status.HTTP_400_BAD_REQUEST)
            if target_profile.user_type in ("admin", "superadmin") and not actor_is_superadmin and not actor_perms.get("block_admin"):
                return Response({"error": "Only a Superadmin can block or unblock an Admin account."}, status=status.HTTP_403_FORBIDDEN)
            target_profile.is_blocked = want_blocked
            target_user.is_active = not want_blocked

        if "permissions" in payload:
            target_profile.permissions = self._sanitize_permissions(
                payload.get("permissions"),
                target_profile.user_type,
                actor_is_superadmin,
            )

        if "email" in payload:
            target_user.email = str(payload.get("email") or "").strip()

        new_password = str(payload.get("password") or "").strip()
        if new_password:
            if len(new_password) < 4:
                return Response({"error": "Password must be at least 4 characters."}, status=status.HTTP_400_BAD_REQUEST)
            target_user.set_password(new_password)

        target_user.is_superuser = (target_profile.user_type == "superadmin")
        target_user.is_staff = True
        target_user.save()
        target_profile.save()

        record_audit_log(
            request,
            event_type="user_management",
            action=f"Updated CMS user '{target_user.username}' (role: {target_profile.user_type}, blocked: {target_profile.is_blocked})",
            target=target_user.username,
            details={
                "user_type": target_profile.user_type,
                "is_blocked": target_profile.is_blocked,
                "password_changed": bool(new_password),
            },
        )

        return Response({
            "status": "success",
            "message": f"Updated user '{target_user.username}'.",
            "user": target_profile.to_dict(),
        })

    def delete(self, request, user_id=None):
        from django.contrib.auth.models import User
        from .models import get_or_create_cms_profile

        actor_user, actor_profile, actor_perms = self._get_actor(request)
        if not actor_user:
            return Response({"error": "Authentication required."}, status=status.HTTP_401_UNAUTHORIZED)

        actor_is_superadmin = bool(
            (actor_user and getattr(actor_user, "is_superuser", False))
            or (actor_profile and getattr(actor_profile, "user_type", "") == "superadmin")
        )
        if not actor_is_superadmin:
            return Response({"error": "Only a Superadmin can delete users."}, status=status.HTTP_403_FORBIDDEN)

        target_user = User.objects.filter(id=user_id).first()
        if not target_user:
            return Response({"error": "User not found."}, status=status.HTTP_404_NOT_FOUND)
        if target_user.id == actor_user.id:
            return Response({"error": "You cannot delete your own account."}, status=status.HTTP_400_BAD_REQUEST)

        target_profile = get_or_create_cms_profile(target_user)
        if target_profile.user_type == "superadmin" and not actor_is_superadmin:
            return Response({"error": "Only a Superadmin can delete a Superadmin account."}, status=status.HTTP_403_FORBIDDEN)
        if target_profile.user_type == "admin" and not actor_is_superadmin and not actor_perms.get("delete_admin"):
            return Response({"error": "Only a Superadmin can delete an Admin account."}, status=status.HTTP_403_FORBIDDEN)
        if not actor_is_superadmin and not actor_perms.get("manage_users"):
            return Response({"error": "You do not have permission to delete users."}, status=status.HTTP_403_FORBIDDEN)

        uname = target_user.username
        target_user.delete()
        record_audit_log(
            request,
            event_type="user_management",
            action=f"Deleted CMS user '{uname}'",
            target=uname,
        )
        return Response({
            "status": "success",
            "message": f"User '{uname}' deleted.",
        })


class GroupRolesAPIView(views.APIView):
    """
    API for managing Group Roles where operational powers/functions are attached.
    Provides listing of all group roles, permission definitions, and all available
    club players for the assignment dropdown selector.
    """
    permission_classes = [IsCMSAdmin]

    def _get_actor(self, request):
        from django.contrib.auth.models import User
        from .models import get_or_create_cms_profile
        from .services import get_authenticated_cms_from_request

        cms_info = get_authenticated_cms_from_request(request)
        if cms_info:
            actor_user = User.objects.filter(username__iexact=cms_info.get("username", "")).first()
            if actor_user:
                actor_profile = get_or_create_cms_profile(actor_user)
                return actor_user, actor_profile, actor_profile.get_effective_permissions(), False

        player = getattr(request, "player", None)
        if player:
            perms = player.get_effective_permissions()
            return None, None, perms, True

        return None, None, {}, False

    def get(self, request):
        from .models import GroupRole, CMS_PERMISSION_DEFINITIONS, Player

        actor_user, actor_profile, actor_perms, is_player = self._get_actor(request)
        roles = GroupRole.objects.prefetch_related(
            "players", "players__team", "players__category", "players__team__category"
        ).all()
        roles_list = [r.to_dict(include_members=True) for r in roles]

        # Available players for the dropdown selector
        players_qs = (
            Player.objects.filter(is_unknown=False, is_active=True)
            .select_related("team", "category", "team__category")
            .order_by("name")
        )
        # Available players for the dropdown selector (deduplicated by permanent player_id)
        seen_pids = set()
        available_players = []
        for p in players_qs:
            if p.player_id not in seen_pids:
                seen_pids.add(p.player_id)
                available_players.append({
                    "id": p.id,
                    "player_id": p.player_id,
                    "name": p.name,
                    "jersey_number": p.jersey_number,
                    "position": p.position or "",
                    "team_name": p.team.name if p.team else "Free Agent",
                    "team_color": p.team.color if p.team else "#8E8E93",
                    "category_key": p.effective_category.key if p.effective_category else "",
                    "category_name": p.effective_category.label if (p.effective_category and hasattr(p.effective_category, "label")) else "",
                })

        is_superadmin = bool(
            (actor_user and getattr(actor_user, "is_superuser", False))
            or (actor_profile and getattr(actor_profile, "user_type", "") == "superadmin")
        )
        can_manage = is_superadmin

        return Response({
            "status": "success",
            "group_roles": roles_list,
            "permission_definitions": [
                {"key": k, "label": lbl} for k, lbl in CMS_PERMISSION_DEFINITIONS
            ],
            "available_players": available_players,
            "can_manage": can_manage,
        })

    def post(self, request):
        from .models import GroupRole, CMS_PERMISSION_KEYS

        actor_user, actor_profile, actor_perms, is_player = self._get_actor(request)
        is_superadmin = bool(
            (actor_user and getattr(actor_user, "is_superuser", False))
            or (actor_profile and getattr(actor_profile, "user_type", "") == "superadmin")
        )
        if not is_superadmin:
            return Response(
                {"error": "Only a Superadmin can create group roles."},
                status=status.HTTP_403_FORBIDDEN,
            )

        payload = request.data or {}
        name = str(payload.get("name", "")).strip()
        description = str(payload.get("description", "")).strip()
        raw_perms = payload.get("permissions") or {}

        if not name:
            return Response({"error": "Group role name is required."}, status=status.HTTP_400_BAD_REQUEST)

        if GroupRole.objects.filter(name__iexact=name).exists():
            return Response({"error": f"A group role named '{name}' already exists."}, status=status.HTTP_400_BAD_REQUEST)

        perms = {}
        if isinstance(raw_perms, dict):
            for k in CMS_PERMISSION_KEYS:
                if k in raw_perms:
                    perms[k] = bool(raw_perms[k])

        group_role = GroupRole.objects.create(
            name=name,
            description=description,
            permissions=perms,
            created_by=actor_user,
        )

        record_audit_log(
            request,
            event_type="user_management",
            action=f"Created Group Role '{name}' with {len([k for k, v in perms.items() if v])} functions",
            target=name,
            details={"description": description, "permissions": perms},
        )

        return Response({
            "status": "success",
            "message": f"Group role '{name}' created successfully.",
            "group_role": group_role.to_dict(include_members=True),
        }, status=status.HTTP_201_CREATED)


class GroupRoleDetailAPIView(views.APIView):
    """
    Update or delete a specific Group Role.
    """
    permission_classes = [IsCMSAdmin]

    def _get_actor(self, request):
        from django.contrib.auth.models import User
        from .models import get_or_create_cms_profile
        from .services import get_authenticated_cms_from_request

        cms_info = get_authenticated_cms_from_request(request)
        if cms_info:
            actor_user = User.objects.filter(username__iexact=cms_info.get("username", "")).first()
            if actor_user:
                actor_profile = get_or_create_cms_profile(actor_user)
                return actor_user, actor_profile, actor_profile.get_effective_permissions(), False

        player = getattr(request, "player", None)
        if player:
            perms = player.get_effective_permissions()
            return None, None, perms, True

        return None, None, {}, False

    def patch(self, request, role_id):
        from .models import GroupRole, CMS_PERMISSION_KEYS

        actor_user, actor_profile, actor_perms, is_player = self._get_actor(request)
        is_superadmin = bool(
            (actor_user and getattr(actor_user, "is_superuser", False))
            or (actor_profile and getattr(actor_profile, "user_type", "") == "superadmin")
        )
        if not is_superadmin:
            return Response(
                {"error": "Only a Superadmin can modify group roles and privileges."},
                status=status.HTTP_403_FORBIDDEN,
            )

        group_role = GroupRole.objects.filter(id=role_id).first()
        if not group_role:
            return Response({"error": "Group role not found."}, status=status.HTTP_404_NOT_FOUND)

        payload = request.data or {}
        if "name" in payload:
            new_name = str(payload.get("name", "")).strip()
            if not new_name:
                return Response({"error": "Role name cannot be empty."}, status=status.HTTP_400_BAD_REQUEST)
            if GroupRole.objects.filter(name__iexact=new_name).exclude(id=role_id).exists():
                return Response({"error": f"A group role named '{new_name}' already exists."}, status=status.HTTP_400_BAD_REQUEST)
            group_role.name = new_name

        if "description" in payload:
            group_role.description = str(payload.get("description", "")).strip()

        if "permissions" in payload:
            raw_perms = payload.get("permissions") or {}
            perms = dict(group_role.permissions or {})
            if isinstance(raw_perms, dict):
                for k in CMS_PERMISSION_KEYS:
                    if k in raw_perms:
                        perms[k] = bool(raw_perms[k])
            group_role.permissions = perms

        group_role.save()

        record_audit_log(
            request,
            event_type="user_management",
            action=f"Updated Group Role '{group_role.name}'",
            target=group_role.name,
            details={"description": group_role.description, "permissions": group_role.permissions},
        )

        return Response({
            "status": "success",
            "message": f"Group role '{group_role.name}' updated successfully.",
            "group_role": group_role.to_dict(include_members=True),
        })

    def delete(self, request, role_id):
        from .models import GroupRole

        actor_user, actor_profile, actor_perms, is_player = self._get_actor(request)
        is_superadmin = bool(
            (actor_user and getattr(actor_user, "is_superuser", False))
            or (actor_profile and getattr(actor_profile, "user_type", "") == "superadmin")
        )
        if not is_superadmin:
            return Response(
                {"error": "Only a Superadmin can delete group roles."},
                status=status.HTTP_403_FORBIDDEN,
            )

        group_role = GroupRole.objects.filter(id=role_id).first()
        if not group_role:
            return Response({"error": "Group role not found."}, status=status.HTTP_404_NOT_FOUND)

        role_name = group_role.name
        member_count = group_role.players.count()
        group_role.delete()

        record_audit_log(
            request,
            event_type="user_management",
            action=f"Deleted Group Role '{role_name}' (revoked from {member_count} players)",
            target=role_name,
        )

        return Response({
            "status": "success",
            "message": f"Group role '{role_name}' deleted successfully.",
        })


class GroupRoleMembersAPIView(views.APIView):
    """
    Add or remove player members from a Group Role.
    When a player is added, they inherently assume all powers/functions of that group.
    """
    permission_classes = [IsCMSAdmin]

    def _get_actor(self, request):
        from django.contrib.auth.models import User
        from .models import get_or_create_cms_profile
        from .services import get_authenticated_cms_from_request

        cms_info = get_authenticated_cms_from_request(request)
        if cms_info:
            actor_user = User.objects.filter(username__iexact=cms_info.get("username", "")).first()
            if actor_user:
                actor_profile = get_or_create_cms_profile(actor_user)
                return actor_user, actor_profile, actor_profile.get_effective_permissions(), False

        player = getattr(request, "player", None)
        if player:
            perms = player.get_effective_permissions()
            return None, None, perms, True

        return None, None, {}, False

    def post(self, request, role_id):
        from .models import GroupRole, Player

        actor_user, actor_profile, actor_perms, is_player = self._get_actor(request)
        is_superadmin = bool(
            (actor_user and getattr(actor_user, "is_superuser", False))
            or (actor_profile and getattr(actor_profile, "user_type", "") == "superadmin")
        )
        if not is_superadmin:
            return Response(
                {"error": "Only a Superadmin can assign players to group roles."},
                status=status.HTTP_403_FORBIDDEN,
            )

        group_role = GroupRole.objects.filter(id=role_id).first()
        if not group_role:
            return Response({"error": "Group role not found."}, status=status.HTTP_404_NOT_FOUND)

        payload = request.data or {}
        player_ident = str(payload.get("player_id", "")).strip()
        if not player_ident:
            return Response({"error": "Please select a player from the dropdown to add."}, status=status.HTTP_400_BAD_REQUEST)

        player = None
        if player_ident.isdigit():
            player = Player.objects.filter(id=int(player_ident), is_unknown=False).first()
        if not player:
            player = Player.objects.filter(player_id__iexact=player_ident, is_unknown=False).first()

        if not player:
            return Response({"error": f"Player '{player_ident}' not found."}, status=status.HTTP_404_NOT_FOUND)

        if group_role.players.filter(id=player.id).exists():
            return Response(
                {"error": f"{player.name} is already a member of {group_role.name}."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        matching_players = list(Player.objects.filter(player_id=player.player_id))
        group_role.players.add(*matching_players)

        record_audit_log(
            request,
            event_type="user_management",
            action=f"Added player {player.name} ({player.player_id}) to Group Role '{group_role.name}'",
            target=group_role.name,
            details={"player_id": player.player_id, "player_name": player.name},
        )

        return Response({
            "status": "success",
            "message": f"Added {player.name} to {group_role.name}. They now inherently assume its functions.",
            "group_role": group_role.to_dict(include_members=True),
        })

    def delete(self, request, role_id, player_id=None):
        from .models import GroupRole, Player

        actor_user, actor_profile, actor_perms, is_player = self._get_actor(request)
        is_superadmin = bool(
            (actor_user and getattr(actor_user, "is_superuser", False))
            or (actor_profile and getattr(actor_profile, "user_type", "") == "superadmin")
        )
        if not is_superadmin:
            return Response(
                {"error": "Only a Superadmin can remove players from group roles."},
                status=status.HTTP_403_FORBIDDEN,
            )

        group_role = GroupRole.objects.filter(id=role_id).first()
        if not group_role:
            return Response({"error": "Group role not found."}, status=status.HTTP_404_NOT_FOUND)

        target_id = player_id or request.data.get("player_id") or request.query_params.get("player_id")
        if not target_id:
            return Response({"error": "Player identifier is required."}, status=status.HTTP_400_BAD_REQUEST)

        player = None
        if str(target_id).isdigit():
            player = Player.objects.filter(id=int(target_id)).first()
        if not player:
            player = Player.objects.filter(player_id__iexact=str(target_id)).first()

        if not player:
            return Response({"error": "Player not found."}, status=status.HTTP_404_NOT_FOUND)

        matching_players = list(Player.objects.filter(player_id=player.player_id))
        group_role.players.remove(*matching_players)

        record_audit_log(
            request,
            event_type="user_management",
            action=f"Removed player {player.name} ({player.player_id}) from Group Role '{group_role.name}'",
            target=group_role.name,
            details={"player_id": player.player_id, "player_name": player.name},
        )

        return Response({
            "status": "success",
            "message": f"Removed {player.name} from {group_role.name}.",
            "group_role": group_role.to_dict(include_members=True),
        })


class AuthLogoutAPIView(views.APIView):
    """
    Logs out CMS Admin, Player, or both.
    """
    authentication_classes = []
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        from django.contrib.auth import logout
        payload = request.data or {}
        target_role = payload.get("role", "all")

        actor = resolve_audit_actor(request)
        if actor.get("actor_type") in ("cms", "player"):
            record_audit_log(
                request,
                event_type="logout",
                action=f"Logged out ({target_role})",
                target=actor.get("actor_username") or actor.get("actor_name"),
                actor_type=actor.get("actor_type"),
                actor_id=actor.get("actor_id"),
                actor_username=actor.get("actor_username"),
                actor_name=actor.get("actor_name"),
                actor_role=actor.get("actor_role"),
            )

        if target_role in ("player", "all"):
            request.session.pop("titans_player", None)
        if target_role in ("cms", "all"):
            request.session.pop("titans_cms", None)
            logout(request)

        return Response({"success": True})


class TeamBalancerAPIView(views.APIView):
    """
    POST /api/team-balancer/
    Accepts:
    - Uploaded file (.xlsx, .csv, .tsv) via multipart `file` or `file_base64` + `filename`
    - `google_sheet_url` (Google Sheets link)
    - `raw_text` (CSV / TSV / pasted table)
    - `players` (array of {name, player_class, position})
    - `players_per_team` (int)
    - `team_names` (optional list of custom team names)
    Returns parsed players and/or balanced teams across categories (A = Elite down to last letter = Amateur).
    Restricted strictly to authenticated CMS Administrators.
    """
    permission_classes = [IsCMSAdmin]

    def post(self, request):
        import base64
        import urllib.request
        from .services import (
            extract_google_sheet_csv_url,
            parse_xlsx_bytes_to_rows,
            parse_tabular_text_to_rows,
            extract_players_from_rows,
            balance_players_into_teams,
            intelligently_add_players_to_balanced_teams,
        )

        payload = request.data or {}
        action = str(payload.get("action", "balance")).strip().lower()
        players = payload.get("players")
        rows = []

        try:
            # 1. Check multipart file upload
            uploaded_file = request.FILES.get("file")
            if uploaded_file:
                fname = (uploaded_file.name or "").lower()
                raw_bytes = uploaded_file.read()
                if fname.endswith(".xlsx") or raw_bytes[:2] == b"PK":
                    rows = parse_xlsx_bytes_to_rows(raw_bytes)
                else:
                    text = raw_bytes.decode("utf-8-sig", errors="replace")
                    rows = parse_tabular_text_to_rows(text)
                players = extract_players_from_rows(rows)

            # 2. Check base64 file upload
            elif payload.get("file_base64"):
                b64_str = str(payload.get("file_base64", ""))
                if "," in b64_str:
                    b64_str = b64_str.split(",", 1)[1]
                raw_bytes = base64.b64decode(b64_str)
                fname = str(payload.get("filename", "")).lower()
                if fname.endswith(".xlsx") or raw_bytes[:2] == b"PK":
                    rows = parse_xlsx_bytes_to_rows(raw_bytes)
                else:
                    text = raw_bytes.decode("utf-8-sig", errors="replace")
                    rows = parse_tabular_text_to_rows(text)
                players = extract_players_from_rows(rows)

            # 3. Check Google Sheet URL
            elif payload.get("google_sheet_url"):
                csv_url = extract_google_sheet_csv_url(str(payload.get("google_sheet_url")))
                req = urllib.request.Request(
                    csv_url,
                    headers={"User-Agent": "Mozilla/5.0 (RuiruTitansTeamBalancer/1.0)"},
                )
                with urllib.request.urlopen(req, timeout=10) as resp:
                    csv_text = resp.read().decode("utf-8-sig", errors="replace")
                rows = parse_tabular_text_to_rows(csv_text)
                players = extract_players_from_rows(rows)

            # 4. Check raw tabular / CSV text
            elif payload.get("raw_text"):
                rows = parse_tabular_text_to_rows(str(payload.get("raw_text")))
                players = extract_players_from_rows(rows)

            if action == "parse":
                if not players:
                    return Response(
                        {"error": "No valid player rows found in the provided input."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                return Response({
                    "success": True,
                    "players": players,
                    "total_players": len(players),
                })

            if action in ("add_players", "add"):
                teams = payload.get("teams") or []
                new_players = payload.get("new_players") or payload.get("players") or []
                if not teams:
                    return Response(
                        {"error": "Please provide existing teams to add players to."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                if not new_players:
                    return Response(
                        {"error": "Please provide new players to add."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                result = intelligently_add_players_to_balanced_teams(
                    teams=teams,
                    new_players=new_players,
                    classes=payload.get("classes"),
                    class_weights=payload.get("class_weights"),
                )
                return Response({
                    "success": True,
                    **result,
                })

            if not players or not isinstance(players, list):
                return Response(
                    {"error": "Please provide players via Excel, CSV, Table, or Google Sheet link."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            players_per_team = int(payload.get("players_per_team") or 5)
            team_names = payload.get("team_names")
            balanced = balance_players_into_teams(
                players=players,
                players_per_team=players_per_team,
                team_names=team_names,
            )
            return Response({
                "success": True,
                "players": players,
                **balanced,
            })
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as exc:
            return Response(
                {"error": f"Unable to process input: {exc}"},
                status=status.HTTP_400_BAD_REQUEST,
            )


class TeamAnalyticsAPIView(views.APIView):
    """
    GET /api/categories/<key>/teams/<team_id>/analytics/
    Returns detailed match history (last 20), next 5 upcoming fixtures,
    player roster & individual statistics, active suspensions, form metrics,
    and predictive tournament progression odds.
    """

    def get(self, request, key, team_id):
        from .services import compute_team_analytics
        category = Category.objects.filter(key=key).first()
        if not category:
            return Response({"error": "Category not found"}, status=status.HTTP_404_NOT_FOUND)
        analytics = compute_team_analytics(category, team_id)
        if not analytics:
            return Response({"error": "Team not found in this category"}, status=status.HTTP_404_NOT_FOUND)
        return Response(analytics, status=status.HTTP_200_OK)


class PlayerLookupAPIView(views.APIView):
    """
    GET /api/players/lookup/?name=...&category=...
    Takes in a player name and returns matching players and their usernames
    in case they forgot their username.
    """

    def get(self, request):
        from .services import lookup_player_usernames_by_name
        query = request.query_params.get("name") or request.query_params.get("q") or ""
        category_key = request.query_params.get("category") or None
        results = lookup_player_usernames_by_name(query, category_key=category_key)
        return Response({"query": query, "results": results, "count": len(results)})


class HighlightListCreateAPIView(views.APIView):
    """
    GET /api/highlights/?category=...&q=...
    Lists highlight videos.

    POST /api/highlights/
    Creates a new highlight video (YouTube link, uploaded video file, or external link).
    """
    permission_classes = [ReadOnlyOrCMSAdmin]

    def get(self, request):
        from django.db.models import Q
        queryset = HighlightVideo.objects.all().order_by("-created_at")
        cat = request.query_params.get("category")
        if cat:
            queryset = queryset.filter(category_key=cat)
        q = request.query_params.get("q")
        if q:
            queryset = queryset.filter(
                Q(title__icontains=q) |
                Q(description__icontains=q) |
                Q(match_name__icontains=q)
            )
        data = [h.to_dict() for h in queryset]
        return Response(data, status=status.HTTP_200_OK)

    def post(self, request):
        title = request.data.get("title") or request.POST.get("title")
        if not title:
            return Response({"error": "Title is required."}, status=status.HTTP_400_BAD_REQUEST)

        description = request.data.get("description") or request.POST.get("description") or ""
        category_key = request.data.get("categoryKey") or request.data.get("category_key") or request.POST.get("categoryKey") or request.POST.get("category_key") or ""
        match_name = request.data.get("matchName") or request.data.get("match_name") or request.POST.get("matchName") or request.POST.get("match_name") or ""
        match_date = request.data.get("matchDate") or request.data.get("match_date") or request.POST.get("matchDate") or request.POST.get("match_date") or ""
        video_type = request.data.get("videoType") or request.data.get("video_type") or request.POST.get("videoType") or request.POST.get("video_type") or "youtube"
        video_url = request.data.get("videoUrl") or request.data.get("video_url") or request.POST.get("videoUrl") or request.POST.get("video_url") or ""
        thumbnail_url = request.data.get("thumbnailUrl") or request.data.get("thumbnail_url") or request.POST.get("thumbnailUrl") or request.POST.get("thumbnail_url") or ""
        duration = request.data.get("duration") or request.POST.get("duration") or ""

        video_file = request.FILES.get("video_file") or request.FILES.get("file")
        if video_file:
            video_type = "upload"

        if video_type != "upload" and not video_url:
            return Response({"error": "Please provide a valid video URL (e.g. YouTube or external link)."}, status=status.HTTP_400_BAD_REQUEST)

        highlight = HighlightVideo.objects.create(
            title=title.strip(),
            description=description.strip(),
            category_key=category_key.strip(),
            match_name=match_name.strip(),
            match_date=match_date.strip(),
            video_type=video_type,
            video_url=video_url.strip(),
            video_file=video_file,
            thumbnail_url=thumbnail_url.strip(),
            duration=duration.strip(),
        )
        record_audit_log(
            request,
            event_type="content",
            action=f"Added highlight video '{highlight.title}'",
            target=highlight.title,
            category_key=highlight.category_key,
            details={"video_type": video_type, "match_name": highlight.match_name},
        )
        return Response({"success": True, "highlight": highlight.to_dict()}, status=status.HTTP_201_CREATED)


class HighlightDeleteAPIView(views.APIView):
    """
    DELETE /api/highlights/<id>/
    Deletes a highlight video.
    """
    permission_classes = [IsCMSAdmin]

    def delete(self, request, pk):
        highlight = HighlightVideo.objects.filter(pk=pk).first()
        if not highlight:
            return Response({"error": "Highlight not found."}, status=status.HTTP_404_NOT_FOUND)

        if highlight.video_file:
            try:
                highlight.video_file.delete(save=False)
            except Exception:
                pass
        h_title = highlight.title
        h_cat = highlight.category_key
        highlight.delete()
        record_audit_log(
            request,
            event_type="content",
            action=f"Deleted highlight video '{h_title}'",
            target=h_title,
            category_key=h_cat,
        )
        return Response({"success": True, "message": "Highlight deleted successfully."})


class CategoryToggleArchiveAPIView(views.APIView):
    """
    POST /api/categories/<key>/toggle-archive/
    Sets or toggles tournament archived / ended status.
    Payload: {"isEnded": bool, "championTeam": str, "runnerUpTeam": str}
    """
    permission_classes = [IsCMSAdmin]

    def post(self, request, key):
        from django.utils import timezone
        category = Category.objects.filter(key=key).first()
        if not category:
            return Response({"error": "Category not found."}, status=status.HTTP_404_NOT_FOUND)

        req_ended = request.data.get("isEnded")
        if req_ended is None:
            category.is_ended = not category.is_ended
        else:
            category.is_ended = bool(req_ended)

        if category.is_ended:
            if not category.ended_at:
                category.ended_at = timezone.now()
            champ = request.data.get("championTeam")
            if champ is not None:
                category.champion_team = str(champ).strip()
            runner = request.data.get("runnerUpTeam")
            if runner is not None:
                category.runner_up_team = str(runner).strip()
        else:
            category.ended_at = None

        category.save()
        record_audit_log(
            request,
            event_type="category_management",
            action=f"{'Ended & archived' if category.is_ended else 'Reopened'} competition '{category.label}'",
            target=category.label,
            category_key=category.key,
            details={"isEnded": category.is_ended, "championTeam": category.champion_team},
        )
        return Response({
            "success": True,
            "key": category.key,
            "isEnded": category.is_ended,
            "championTeam": category.champion_team,
            "category": category.to_state_dict(),
        })


class DutyRosterAPIView(views.APIView):
    """
    Endpoint for Duty Roster management and viewing.
    GET: Returns the duty roster and eligible/completed player pools.
    POST: Updates an assignment, toggles completion status, or triggers auto-assignment (CMS admin only).
    """
    permission_classes = [ReadOnlyOrCMSAdmin]

    def get_category(self, key=None):
        if key:
            cat = Category.objects.filter(key=key).first()
            if cat:
                return cat
        # Fallback to active league category
        cat = Category.objects.filter(is_deleted=False, is_ended=False, mode="league").order_by("-created_at").first()
        if not cat:
            cat = Category.objects.filter(is_deleted=False).order_by("-created_at").first()
        return cat

    def get(self, request, key=None):
        cat = self.get_category(key or request.query_params.get("key"))
        if not cat:
            return Response({"error": "Category not found"}, status=status.HTTP_404_NOT_FOUND)

        roster = build_category_duty_roster(cat, force_regenerate=False)
        eligible_players = get_category_duty_eligible_players(cat)

        return Response({
            "status": "success",
            "categoryKey": cat.key,
            "categoryLabel": cat.label,
            "dutyRoster": roster,
            "eligiblePlayers": eligible_players,
        })

    def post(self, request, key=None):
        cat = self.get_category(key or request.data.get("categoryKey") or request.query_params.get("key"))
        if not cat:
            return Response({"error": "Category not found"}, status=status.HTTP_404_NOT_FOUND)

        action = request.data.get("action", "update_assignment")

        if action == "regenerate":
            roster = build_category_duty_roster(cat, force_regenerate=True)
            eligible_players = get_category_duty_eligible_players(cat)
            record_audit_log(
                request,
                event_type="duty_roster",
                action=f"Regenerated duty roster for {cat.label}",
                target=cat.label,
                category_key=cat.key,
            )
            return Response({
                "status": "success",
                "message": "Duty roster regenerated successfully.",
                "dutyRoster": roster,
                "eligiblePlayers": eligible_players,
            })

        elif action == "add_exemption":
            player_id = request.data.get("playerId") or request.data.get("player_id")
            reason = request.data.get("reason", "")
            if not player_id:
                return Response({"error": "playerId is required."}, status=status.HTTP_400_BAD_REQUEST)
            try:
                roster = add_duty_roster_exemption(cat, player_id, reason=reason)
            except ValueError as e:
                return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
            eligible_players = get_category_duty_eligible_players(cat)
            record_audit_log(
                request,
                event_type="duty_roster",
                action=f"Added duty exemption for {player_id}",
                target=str(player_id),
                category_key=cat.key,
                details={"reason": reason},
            )
            return Response({
                "status": "success",
                "message": f"Player {player_id} added to exemption list.",
                "dutyRoster": roster,
                "eligiblePlayers": eligible_players,
            })

        elif action == "remove_exemption":
            player_id = request.data.get("playerId") or request.data.get("player_id")
            if not player_id:
                return Response({"error": "playerId is required."}, status=status.HTTP_400_BAD_REQUEST)
            roster = remove_duty_roster_exemption(cat, player_id)
            eligible_players = get_category_duty_eligible_players(cat)
            record_audit_log(
                request,
                event_type="duty_roster",
                action=f"Removed duty exemption for {player_id}",
                target=str(player_id),
                category_key=cat.key,
            )
            return Response({
                "status": "success",
                "message": f"Exemption removed for {player_id}.",
                "dutyRoster": roster,
                "eligiblePlayers": eligible_players,
            })

        elif action in ("update_assignment", "toggle_completion"):
            fixture_id = request.data.get("fixtureId") or request.data.get("fixture_id")
            side = request.data.get("side")
            player_id = request.data.get("playerId") or request.data.get("player_id")
            player_name = request.data.get("playerName") or request.data.get("player_name")
            completed = request.data.get("completed")

            if not fixture_id or side not in ("home", "away"):
                return Response(
                    {"error": "Both fixtureId and side ('home' or 'away') are required."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            try:
                roster = update_duty_roster_assignment(
                    category=cat,
                    fixture_id=fixture_id,
                    side=side,
                    player_id=player_id,
                    player_name=player_name,
                    completed=completed,
                )
            except ValueError as e:
                return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)
            eligible_players = get_category_duty_eligible_players(cat)
            record_audit_log(
                request,
                event_type="duty_roster",
                action=f"Updated matchday duty for {fixture_id} ({side}): {player_name or player_id or 'status update'}",
                target=f"{fixture_id} ({side})",
                category_key=cat.key,
                details={"action": action, "player_id": player_id, "completed": completed},
            )
            return Response({
                "status": "success",
                "message": "Assignment updated.",
                "dutyRoster": roster,
                "eligiblePlayers": eligible_players,
            })

        elif action == "update_player_count":
            player_id = request.data.get("playerId") or request.data.get("player_id")
            if not player_id:
                return Response({"error": "playerId is required."}, status=status.HTTP_400_BAD_REQUEST)

            bibs = request.data.get("bibs")
            goalpost = request.data.get("goalpost")
            try:
                bibs_val = int(bibs) if bibs is not None else None
                goalpost_val = int(goalpost) if goalpost is not None else None
            except (TypeError, ValueError):
                return Response({"error": "bibs and goalpost must be integers."}, status=status.HTTP_400_BAD_REQUEST)

            try:
                roster = update_duty_roster_player_count(
                    category=cat,
                    player_id=player_id,
                    bibs=bibs_val,
                    goalpost=goalpost_val,
                )
            except ValueError as e:
                return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

            eligible_players = get_category_duty_eligible_players(cat)
            record_audit_log(
                request,
                event_type="duty_roster",
                action=f"Updated duty counts for {player_id} (bibs={bibs_val}, goalpost={goalpost_val})",
                target=str(player_id),
                category_key=cat.key,
                details={"bibs": bibs_val, "goalpost": goalpost_val},
            )
            return Response({
                "status": "success",
                "message": "Player duty counts updated.",
                "dutyRoster": roster,
                "eligiblePlayers": eligible_players,
            })

        elif action == "save_all":
            assignments = request.data.get("assignments")
            if isinstance(assignments, dict):
                sched = cat.schedule_days if isinstance(cat.schedule_days, dict) else {}
                roster = sched.get("duty_roster") or build_category_duty_roster(cat)
                roster["assignments"] = assignments
                roster["completedPlayerIds"] = sorted(list(get_category_completed_duty_player_ids({"assignments": assignments})))
                total = len(assignments) * 2
                comp = sum(
                    (1 if a.get("homeDuty", {}).get("completed") else 0) + (1 if a.get("awayDuty", {}).get("completed") else 0)
                    for a in assignments.values()
                )
                roster["summary"] = {
                    "totalDuties": total,
                    "completedDuties": comp,
                    "pendingDuties": max(0, total - comp),
                }
                sched["duty_roster"] = roster
                cat.schedule_days = sched
                cat.save(update_fields=["schedule_days"])
                eligible_players = get_category_duty_eligible_players(cat)
                record_audit_log(
                    request,
                    event_type="duty_roster",
                    action=f"Saved all duty roster assignments for {cat.label}",
                    target=cat.label,
                    category_key=cat.key,
                )
                return Response({
                    "status": "success",
                    "dutyRoster": roster,
                    "eligiblePlayers": eligible_players,
                })

        return Response({"error": f"Unknown action '{action}'"}, status=status.HTTP_400_BAD_REQUEST)


def ensure_initial_visitor_comments():
    """
    Seeds initial approved comments and reactions if the collection is empty.
    """
    if VisitorComment.objects.exists():
        return
    initial = [
        ("Coach Kimani", "Titan for life! The organization, tactical discipline, and fighting spirit shown this season has been phenomenal. Keep flying high Ruiru Titans! 🚀", "🔥 Fire"),
        ("Captain Dave", "Incredible performance by all squads! Let's maintain this momentum all the way to the championship cup. Titans forever!", "⚽ Football"),
        ("Mama Kevin", "Proud parent here! Watching our boys grow through the U13, U15 and U17 academy ranks fills my heart with joy. Thank you management and coaches!", "❤️ Love"),
        ("Anonymous", "The new matchday duty schedule and transparent fixtures tracking make following the league so much fun. Best community club around!", "👏 Respect"),
        ("Dennis Otieno", "The intensity in the evening games under the floodlights is electric. Looking forward to the upcoming weekend clashes!", "⚡ Electric"),
    ]
    for name, content, reaction in initial:
        VisitorComment.objects.create(
            author_name=name,
            content=content,
            reaction=reaction,
            status="approved",
            is_approved=True,
            moderated_by="System",
        )


class VisitorCommentAPIView(views.APIView):
    """
    GET: Returns list of visitor comments / reactions.
         Visitors see approved comments; CMS admins see all comments or filter by ?status=pending|approved|rejected.
    POST:
         - Public: Submits a new comment (set to pending moderation).
         - CMS Admin with 'action': Moderates a comment ('approve', 'reject', 'unpublish', 'delete').
    """
    authentication_classes = []
    permission_classes = [permissions.AllowAny]

    def _is_cms(self, request):
        from .services import get_authenticated_cms_from_request
        cms = get_authenticated_cms_from_request(request)
        if cms:
            return True
        token = (
            request.headers.get("X-Titans-CMS-Token")
            or request.headers.get("X-CMS-Token")
            or request.META.get("HTTP_X_TITANS_CMS_TOKEN")
            or request.META.get("HTTP_X_CMS_TOKEN")
            or ""
        )
        if token and (token.startswith("cms-token-") or token.startswith("titans-cms-")):
            return True
        return bool(
            getattr(request, "cms_user", None)
            or (getattr(request, "user", None) and request.user.is_authenticated and (request.user.is_staff or request.user.is_superuser))
            or (hasattr(request, "session") and (request.session.get("cms_authenticated") or request.session.get("titans_cms")))
        )

    @staticmethod
    def get_comment_counts():
        counts = VisitorComment.objects.aggregate(
            total=Count("id"),
            pending=Count("id", filter=Q(is_approved=False, status="pending")),
            approved=Count("id", filter=Q(is_approved=True)),
            rejected=Count("id", filter=Q(status="rejected")),
        )
        return {
            "total": counts["total"] or 0,
            "pending": counts["pending"] or 0,
            "approved": counts["approved"] or 0,
            "rejected": counts["rejected"] or 0,
        }

    def get(self, request):
        ensure_initial_visitor_comments()
        is_cms = self._is_cms(request)
        status_filter = (request.query_params.get("status") or "").strip().lower()

        qs = VisitorComment.objects.all()
        if not is_cms:
            qs = qs.filter(is_approved=True)
        else:
            if status_filter == "pending":
                qs = qs.filter(is_approved=False, status="pending")
            elif status_filter == "approved":
                qs = qs.filter(is_approved=True)
            elif status_filter == "rejected":
                qs = qs.filter(status="rejected")

        comments = [c.to_dict() for c in qs[:150]]
        counts = self.get_comment_counts()

        return Response({
            "comments": comments,
            "counts": counts,
            "isCms": is_cms,
        })

    def post(self, request):
        from django.utils import timezone
        data = request.data or {}
        action = data.get("action")

        # Admin moderation action
        if action in ["approve", "reject", "unpublish", "delete"]:
            if not self._is_cms(request):
                return Response({"error": "Admin permission required to moderate comments."}, status=status.HTTP_403_FORBIDDEN)
            comment_id = data.get("commentId") or data.get("id")
            if not comment_id:
                return Response({"error": "commentId is required."}, status=status.HTTP_400_BAD_REQUEST)
            try:
                comment = VisitorComment.objects.get(id=int(comment_id))
            except (ValueError, TypeError, VisitorComment.DoesNotExist):
                return Response({"error": "Comment not found."}, status=status.HTTP_404_NOT_FOUND)

            from .services import get_authenticated_cms_from_request
            cms_info = get_authenticated_cms_from_request(request)
            moderator_name = (
                (cms_info.get("username") if isinstance(cms_info, dict) else "")
                or getattr(request.user, "username", "")
                or getattr(request, "cms_user", {}).get("username", "")
                or (request.session.get("cms_user", {}).get("username", "") if hasattr(request, "session") else "")
                or "CMS Admin"
            )

            if action == "approve":
                comment.is_approved = True
                comment.status = "approved"
                comment.moderated_at = timezone.now()
                comment.moderated_by = moderator_name
                comment.save(update_fields=["is_approved", "status", "moderated_at", "moderated_by"])
                msg = "Comment approved and published to the public carousel."
            elif action == "reject":
                comment.is_approved = False
                comment.status = "rejected"
                comment.moderated_at = timezone.now()
                comment.moderated_by = moderator_name
                comment.save(update_fields=["is_approved", "status", "moderated_at", "moderated_by"])
                msg = "Comment rejected."
            elif action == "unpublish":
                comment.is_approved = False
                comment.status = "pending"
                comment.moderated_at = timezone.now()
                comment.moderated_by = moderator_name
                comment.save(update_fields=["is_approved", "status", "moderated_at", "moderated_by"])
                msg = "Comment unpublished and returned to pending moderation."
            elif action == "delete":
                comment.delete()
                msg = "Comment deleted."

            record_audit_log(
                request,
                event_type="content",
                action=f"Moderated visitor comment ({action}) by {comment.author_name}",
                target=f"Comment #{comment_id}",
                details={"moderation_action": action, "author": comment.author_name},
            )

            counts = self.get_comment_counts()

            return Response({
                "status": "success",
                "message": msg,
                "comment": comment.to_dict() if action != "delete" else None,
                "counts": counts,
            })

        # Public visitor submission
        content = str(data.get("comment") or "").strip()
        if not content:
            return Response({"error": "Please enter a comment or reaction text."}, status=status.HTTP_400_BAD_REQUEST)
        if len(content) > 3000:
            return Response({"error": "Comment is too long (maximum 3000 characters)."}, status=status.HTTP_400_BAD_REQUEST)

        raw_name = str(data.get("name") or "").strip()
        author_name = raw_name if raw_name else "Anonymous"
        reaction = str(data.get("reaction") or "❤️").strip() or "❤️"

        # Check if submitted by an authenticated CMS admin: if admin posts, auto-approve
        is_admin_submission = self._is_cms(request)
        new_comment = VisitorComment.objects.create(
            author_name=author_name,
            content=content,
            reaction=reaction,
            status="approved" if is_admin_submission else "pending",
            is_approved=is_admin_submission,
            moderated_by="CMS Admin" if is_admin_submission else "",
        )

        msg = (
            "🎉 Your reaction has been posted!"
            if is_admin_submission
            else "🎉 Thank you! Your reaction has been submitted and will appear in the carousel once approved by club moderators."
        )

        return Response({
            "status": "success",
            "message": msg,
            "comment": new_comment.to_dict(),
            "requiresModeration": not is_admin_submission,
        }, status=status.HTTP_201_CREATED)


class VisitorCommentDetailAPIView(views.APIView):
    authentication_classes = []
    permission_classes = [permissions.AllowAny]

    def _is_cms(self, request):
        from .services import get_authenticated_cms_from_request
        cms = get_authenticated_cms_from_request(request)
        if cms:
            return True
        token = (
            request.headers.get("X-Titans-CMS-Token")
            or request.headers.get("X-CMS-Token")
            or request.META.get("HTTP_X_TITANS_CMS_TOKEN")
            or request.META.get("HTTP_X_CMS_TOKEN")
            or ""
        )
        if token and (token.startswith("cms-token-") or token.startswith("titans-cms-")):
            return True
        return bool(
            getattr(request, "cms_user", None)
            or (getattr(request, "user", None) and request.user.is_authenticated and (request.user.is_staff or request.user.is_superuser))
            or (hasattr(request, "session") and (request.session.get("cms_authenticated") or request.session.get("titans_cms")))
        )

    def get(self, request, pk):
        comment = get_object_or_404(VisitorComment, pk=pk)
        return Response(comment.to_dict())

    def delete(self, request, pk):
        if not self._is_cms(request):
            return Response({"error": "Admin permission required to delete comments."}, status=status.HTTP_403_FORBIDDEN)
        comment = get_object_or_404(VisitorComment, pk=pk)
        c_author = comment.author_name
        comment.delete()
        record_audit_log(
            request,
            event_type="content",
            action=f"Deleted visitor comment #{pk} by {c_author}",
            target=f"Comment #{pk}",
        )
        counts = VisitorCommentAPIView.get_comment_counts()
        return Response({
            "status": "success",
            "message": "Comment deleted.",
            "counts": counts,
        })


class TransferListCreateAPIView(views.APIView):
    """
    Public and Admin view for transfers in a category.
    GET:
      - Public: returns completed transfers, transfer_window_open status
      - If CMS Admin: returns pending_transfers, rejected_transfers, completed_transfers, transfer_window_open
      - If authenticated Player: returns their pending transfer request (if any)
    POST:
      - Submits a transfer request (Player or CMS Admin).
    """
    permission_classes = [permissions.AllowAny]

    def get(self, request, key):
        category = get_object_or_404(Category, key=key)
        from .services import get_authenticated_cms_from_request, get_authenticated_player_from_request
        cms_info = get_authenticated_cms_from_request(request)
        player_info = get_authenticated_player_from_request(request)

        completed_qs = category.transfers.filter(status="approved").select_related("player", "from_team", "to_team").order_by("-approved_at", "-created_at")
        completed = [t.to_dict() for t in completed_qs]
        free_agents_qs = Player.objects.filter(category=category, team__isnull=True, is_unknown=False).order_by("name", "id")

        data = {
            "category_key": category.key,
            "transfer_window_open": bool(category.transfer_window_open),
            "completed_transfers": completed,
            "free_agents": [p.to_dict() for p in free_agents_qs],
        }

        if cms_info:
            pending_qs = category.transfers.filter(status="pending").select_related("player", "from_team", "to_team").order_by("-created_at")
            rejected_qs = category.transfers.filter(status="rejected").select_related("player", "from_team", "to_team").order_by("-created_at")[:20]
            data["pending_transfers"] = [t.to_dict() for t in pending_qs]
            data["rejected_transfers"] = [t.to_dict() for t in rejected_qs]
        elif player_info:
            p_id = player_info.get("player_id") or player_info.get("id")
            my_pending = category.transfers.filter(player__player_id=p_id, status="pending").first()
            if my_pending:
                data["my_pending_transfer"] = my_pending.to_dict()

        return Response(data)

    def post(self, request, key):
        category = get_object_or_404(Category, key=key)
        from .services import get_authenticated_cms_from_request, get_authenticated_player_from_request, submit_transfer_request

        cms_info = get_authenticated_cms_from_request(request)
        player_info = get_authenticated_player_from_request(request)

        if not cms_info and not player_info:
            return Response({"error": "Authentication required to submit transfer request."}, status=status.HTTP_401_UNAUTHORIZED)

        payload = request.data or {}
        player_id = payload.get("player_id")
        if not cms_info:
            # Force player to only request transfer for themselves
            p_id = player_info.get("player_id") or player_info.get("id")
            player_id = p_id

        to_team_id = payload.get("to_team_id")
        reason = payload.get("reason", "")
        transfer_type = payload.get("transfer_type") or None

        if not player_id or not to_team_id:
            return Response({"error": "player_id and to_team_id are required."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            req = submit_transfer_request(
                category=category,
                player_id=player_id,
                to_team_id=to_team_id,
                reason=reason,
                transfer_type=transfer_type,
                requested_by_admin=bool(cms_info),
            )
            record_audit_log(
                request,
                event_type="transfer",
                action=f"Submitted transfer request for {req.player.name} to {req.to_team.name}",
                target=f"{req.player.name} -> {req.to_team.name}",
                category_key=category.key,
                details={"transfer_id": req.id, "from_team": req.from_team.name if req.from_team else "Free Agent", "to_team": req.to_team.name},
            )
            return Response({
                "status": "success",
                "message": "Transfer request submitted successfully. Awaiting admin review.",
                "transfer": req.to_dict(),
            }, status=status.HTTP_201_CREATED)
        except ValueError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class TransferActionAPIView(views.APIView):
    """
    Admin approval or rejection of transfer request.
    """
    permission_classes = [IsCMSAdmin]

    def post(self, request, key, pk):
        category = get_object_or_404(Category, key=key)
        payload = request.data or {}
        action = payload.get("action", "")
        admin_notes = payload.get("admin_notes", "")
        effective_date = payload.get("effective_date", None)

        from .services import action_transfer_request, get_authenticated_cms_from_request
        cms = get_authenticated_cms_from_request(request)
        admin_username = (cms.get("username") if cms else getattr(request.user, "username", "Admin")) or "Admin"

        try:
            req = action_transfer_request(
                category=category,
                transfer_id=pk,
                action=action,
                admin_notes=admin_notes,
                effective_date=effective_date,
                admin_username=admin_username,
            )
            record_audit_log(
                request,
                event_type="transfer",
                action=f"{req.status.capitalize()} transfer for {req.player.name} to {req.to_team.name}",
                target=f"{req.player.name} -> {req.to_team.name}",
                category_key=category.key,
                details={"transfer_id": req.id, "status": req.status, "admin_notes": admin_notes},
            )
            return Response({
                "status": "success",
                "message": f"Transfer request {req.status}.",
                "transfer": req.to_dict(),
            })
        except ValueError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class TransferToggleWindowAPIView(views.APIView):
    """
    Admin toggle for opening/closing the transfer window.
    """
    permission_classes = [IsCMSAdmin]

    def post(self, request, key):
        category = get_object_or_404(Category, key=key)
        payload = request.data or {}
        is_open = payload.get("is_open")

        from .services import toggle_transfer_window
        new_val = toggle_transfer_window(category, is_open=is_open)
        status_str = "open" if new_val else "closed"
        record_audit_log(
            request,
            event_type="transfer",
            action=f"{'Opened' if new_val else 'Closed'} transfer window in {category.label}",
            target=category.label,
            category_key=category.key,
            details={"transfer_window_open": new_val},
        )
        return Response({
            "status": "success",
            "message": f"Transfer window is now {status_str}.",
            "transfer_window_open": new_val,
        })


class TransferDirectAPIView(views.APIView):
    """
    Admin direct transfer without requiring player request.
    """
    permission_classes = [IsCMSAdmin]

    def post(self, request, key):
        category = get_object_or_404(Category, key=key)
        payload = request.data or {}
        player_id = payload.get("player_id")
        to_team_id = payload.get("to_team_id")
        notes = payload.get("notes", "")
        transfer_type = payload.get("transfer_type") or None
        effective_date = payload.get("effective_date", None)

        from .services import direct_admin_transfer, get_authenticated_cms_from_request
        cms = get_authenticated_cms_from_request(request)
        admin_username = (cms.get("username") if cms else getattr(request.user, "username", "Admin")) or "Admin"

        if not player_id or not to_team_id:
            return Response({"error": "player_id and to_team_id are required."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            req = direct_admin_transfer(
                category=category,
                player_id=player_id,
                to_team_id=to_team_id,
                notes=notes,
                transfer_type=transfer_type,
                effective_date=effective_date,
                admin_username=admin_username,
            )
            record_audit_log(
                request,
                event_type="transfer",
                action=f"Direct transferred {req.player.name} to {req.to_team.name}",
                target=f"{req.player.name} -> {req.to_team.name}",
                category_key=category.key,
                details={"transfer_id": req.id, "from_team": req.from_team.name if req.from_team else "Free Agent", "to_team": req.to_team.name},
            )
            return Response({
                "status": "success",
                "message": f"Player {req.player.name} successfully transferred to {req.to_team.name}.",
                "transfer": req.to_dict(),
            })
        except ValueError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class TransferFreeAgentCreateAPIView(views.APIView):
    """
    GET: List free agents in a category (public).
    POST: Admin adds a new free agent (optionally moving them immediately to an existing team).
    """
    permission_classes = [ReadOnlyOrCMSAdmin]

    def get(self, request, key):
        category = get_object_or_404(Category, key=key)
        free_agents_qs = Player.objects.filter(category=category, team__isnull=True, is_unknown=False).order_by("name", "id")
        return Response({
            "category_key": category.key,
            "free_agents": [p.to_dict() for p in free_agents_qs],
        })

    def post(self, request, key):
        category = get_object_or_404(Category, key=key)
        payload = request.data or {}

        from .services import add_free_agent, get_authenticated_cms_from_request
        cms = get_authenticated_cms_from_request(request)
        admin_username = (cms.get("username") if cms else getattr(request.user, "username", "Admin")) or "Admin"

        try:
            player, code, transfer_req = add_free_agent(
                category=category,
                name=payload.get("name"),
                first_name=payload.get("first_name") or payload.get("firstName"),
                surname=payload.get("surname"),
                position=payload.get("position", ""),
                jersey_number=payload.get("jersey_number") or payload.get("jerseyNumber"),
                username=payload.get("username"),
                date_of_birth=payload.get("date_of_birth") or payload.get("dob"),
                active_foot=payload.get("active_foot") or payload.get("activeFoot") or "right",
                preferred_positions=payload.get("preferred_positions") or payload.get("preferredPositions"),
                to_team_id=payload.get("to_team_id") or payload.get("toTeamId"),
                notes=payload.get("notes", ""),
                admin_username=admin_username,
            )
            if transfer_req:
                msg = (
                    f"Free agent '{player.name}' added and signed to {transfer_req.to_team.name}! "
                    f"Username: @{player.username} · 4-digit code: {code}"
                )
            else:
                msg = (
                    f"Free agent '{player.name}' added to Free Agents pool! "
                    f"Username: @{player.username} · 4-digit code: {code}"
                )
            record_audit_log(
                request,
                event_type="transfer",
                action=(
                    f"Added free agent '{player.name}' and signed to {transfer_req.to_team.name}"
                    if transfer_req
                    else f"Added free agent '{player.name}' to Free Agents pool"
                ),
                target=player.name,
                category_key=category.key,
                details={"player_id": player.player_id, "to_team": transfer_req.to_team.name if transfer_req else None},
            )
            return Response({
                "status": "success",
                "message": msg,
                "player": player.to_dict(),
                "code": code,
                "username": player.username,
                "transfer": transfer_req.to_dict() if transfer_req else None,
            }, status=status.HTTP_201_CREATED)
        except ValueError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class PlayerBanListCreateAPIView(views.APIView):
    """
    List active player disciplinary bans (public) and create new bans (admin).
    """
    permission_classes = [ReadOnlyOrCMSAdmin]

    def get(self, request, key):
        category = get_object_or_404(Category, key=key)
        active_bans_qs = category.player_bans.filter(is_active=True).select_related("player", "team").order_by("-created_at")
        active_bans = [b.to_dict() for b in active_bans_qs]

        from .services import get_authenticated_cms_from_request
        cms = get_authenticated_cms_from_request(request)
        data = {
            "category_key": category.key,
            "active_bans": active_bans,
        }
        if cms:
            history_qs = category.player_bans.filter(is_active=False).select_related("player", "team").order_by("-created_at")[:30]
            data["ban_history"] = [b.to_dict() for b in history_qs]
        return Response(data)

    def post(self, request, key):
        # Admin only
        category = get_object_or_404(Category, key=key)
        payload = request.data or {}
        player_id = payload.get("player_id")
        ban_type = payload.get("ban_type", "games")
        games_banned = payload.get("games_banned", 1)
        period_description = payload.get("period_description", "")
        reason = payload.get("reason", "")
        start_date = payload.get("start_date", None)
        return_date = payload.get("return_date", None)
        expected_fixture_return = payload.get("expected_fixture_return", "")

        from .services import create_player_ban, get_authenticated_cms_from_request
        cms = get_authenticated_cms_from_request(request)
        imposed_by = (cms.get("username") if cms else getattr(request.user, "username", "Admin")) or "Admin"

        if not player_id:
            return Response({"error": "player_id is required."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            ban = create_player_ban(
                category=category,
                player_id=player_id,
                ban_type=ban_type,
                games_banned=games_banned,
                period_description=period_description,
                reason=reason,
                start_date=start_date,
                return_date=return_date,
                expected_fixture_return=expected_fixture_return,
                imposed_by=imposed_by,
            )
            record_audit_log(
                request,
                event_type="ban",
                action=f"Issued disciplinary ban for {ban.player.name} ({ban.team.name if ban.team else 'Free Agent'})",
                target=f"{ban.player.name} ({ban.team.name if ban.team else 'Free Agent'})",
                category_key=category.key,
                details={"ban_id": ban.id, "ban_type": ban.ban_type, "games_banned": ban.games_banned, "reason": ban.reason},
            )
            return Response({
                "status": "success",
                "message": f"Disciplinary ban issued for {ban.player.name}.",
                "ban": ban.to_dict(),
            }, status=status.HTTP_201_CREATED)
        except ValueError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class PlayerBanLiftAPIView(views.APIView):
    """
    Lift a disciplinary ban for a player.
    """
    permission_classes = [IsCMSAdmin]

    def post(self, request, key, pk):
        category = get_object_or_404(Category, key=key)
        from .services import lift_player_ban
        try:
            ban = lift_player_ban(category, pk)
            record_audit_log(
                request,
                event_type="ban",
                action=f"Lifted disciplinary ban for {ban.player.name} ({ban.team.name if ban.team else 'Free Agent'})",
                target=f"{ban.player.name} ({ban.team.name if ban.team else 'Free Agent'})",
                category_key=category.key,
                details={"ban_id": ban.id},
            )
            return Response({
                "status": "success",
                "message": f"Ban for {ban.player.name} has been lifted.",
                "ban": ban.to_dict(),
            })
        except ValueError as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class AuditLogListAPIView(views.APIView):
    """
    GET /api/admin/audit-logs/
    Returns system audit logs (logins, failed logins, activities) with filtering by
    event_type, actor, actor_type, category, search query (q), and limit.
    Restricted to authenticated CMS Administrators.
    """
    permission_classes = [IsCMSAdmin]

    EVENT_GROUP_MAP = {
        "auth": ["login", "login_failed", "logout", "password_change"],
        "matches": ["match_update", "state_update", "category_management"],
        "players": ["player_management"],
        "transfers_bans": ["transfer", "ban"],
        "users": ["user_management"],
        "duty_voting": ["duty_roster", "voting"],
        "content": ["homepage", "content"],
        "ai": ["ai_report"],
    }

    def get(self, request):
        event_type = (request.query_params.get("event_type") or "").strip().lower()
        actor_type = (request.query_params.get("actor_type") or "").strip().lower()
        actor = (request.query_params.get("actor") or "").strip()
        category = (request.query_params.get("category") or "").strip()
        q = (request.query_params.get("q") or "").strip()

        try:
            limit = int(request.query_params.get("limit") or 150)
        except (TypeError, ValueError):
            limit = 150
        limit = max(1, min(limit, 500))

        base_qs = AuditLog.objects.all()

        # Global summary metrics before filters via single in-database SQL aggregate
        counts = base_qs.aggregate(
            total=Count("id"),
            logins=Count("id", filter=Q(event_type="login")),
            failed_logins=Count("id", filter=Q(event_type="login_failed")),
            activities=Count("id", filter=~Q(event_type__in=["login", "login_failed", "logout"])),
        )
        total_count = counts["total"] or 0
        logins_count = counts["logins"] or 0
        failed_logins_count = counts["failed_logins"] or 0
        activities_count = counts["activities"] or 0

        # Distinct actors list for filter dropdown
        raw_actors = (
            base_qs.exclude(actor_username="", actor_name="")
            .values("actor_username", "actor_name", "actor_type", "actor_role")
            .distinct()
        )
        seen_actors = {}
        for row in raw_actors:
            key = (row.get("actor_username") or row.get("actor_name") or "").lower()
            if not key or key in seen_actors:
                continue
            seen_actors[key] = {
                "username": row.get("actor_username") or "",
                "name": row.get("actor_name") or row.get("actor_username") or "Unknown",
                "actor_type": row.get("actor_type") or "",
                "actor_role": row.get("actor_role") or "",
            }
        actors_list = sorted(seen_actors.values(), key=lambda x: (x["name"] or x["username"]).lower())

        qs = base_qs
        if event_type and event_type != "all":
            if event_type in self.EVENT_GROUP_MAP:
                qs = qs.filter(event_type__in=self.EVENT_GROUP_MAP[event_type])
            else:
                qs = qs.filter(event_type=event_type)

        if actor_type and actor_type != "all":
            qs = qs.filter(actor_type=actor_type)

        if actor and actor != "all":
            qs = qs.filter(
                Q(actor_username__iexact=actor)
                | Q(actor_name__icontains=actor)
                | Q(actor_id__iexact=actor)
            )

        if category and category != "all":
            qs = qs.filter(category_key=category)

        if q:
            qs = qs.filter(
                Q(action__icontains=q)
                | Q(target__icontains=q)
                | Q(actor_username__icontains=q)
                | Q(actor_name__icontains=q)
                | Q(actor_role__icontains=q)
                | Q(ip_address__icontains=q)
                | Q(category_key__icontains=q)
                | Q(city__icontains=q)
                | Q(country__icontains=q)
                | Q(coordinates__icontains=q)
            )

        filtered_total = qs.count()
        logs = [item.to_dict() for item in qs[:limit]]

        return Response({
            "status": "success",
            "logs": logs,
            "filtered_count": filtered_total,
            "summary": {
                "total_count": total_count,
                "logins_count": logins_count,
                "failed_logins_count": failed_logins_count,
                "activities_count": activities_count,
                "unique_actors_count": len(actors_list),
            },
            "actors": actors_list,
        })


class SeasonPredictionListCreateAPIView(views.APIView):
    """
    GET /api/categories/<key>/predictions/
    Returns canonical actual standings/top scorers plus all stored season predictions
    scored for accuracy against actual results.

    POST /api/categories/<key>/predictions/
    Creates a new preseason/midseason/fan prediction for the category (authenticated CMS or player).
    """

    authentication_classes = []
    permission_classes = [permissions.AllowAny]

    def _resolve_actor(self, request):
        from .services import get_authenticated_cms_from_request, get_authenticated_player_from_request

        cms = get_authenticated_cms_from_request(request)
        if cms:
            return "cms", getattr(cms, "username", "") or "admin"
        player = get_authenticated_player_from_request(request)
        if player:
            return "player", player.username or player.name or player.player_id
        if getattr(request, "user", None) and request.user.is_authenticated:
            role = "cms" if (request.user.is_staff or request.user.is_superuser) else "player"
            return role, request.user.username or "user"
        return None, ""

    def get(self, request, key):
        from .predictions import evaluate_stored_prediction, get_category_actual_summary

        category = Category.objects.filter(key=key).first()
        if not category:
            return Response({"error": "Category not found"}, status=status.HTTP_404_NOT_FOUND)

        actual = get_category_actual_summary(category)
        qs = SeasonPrediction.objects.filter(category=category).select_related("category")
        pred_type = (request.query_params.get("type") or "").strip().lower()
        if pred_type and pred_type != "all":
            qs = qs.filter(prediction_type=pred_type)

        predictions = [evaluate_stored_prediction(pred, actual_summary=actual) for pred in qs[:100]]
        return Response(
            {
                "status": "success",
                "actual": actual,
                "predictions": predictions,
                "count": len(predictions),
            },
            status=status.HTTP_200_OK,
        )

    def post(self, request, key):
        from .predictions import evaluate_stored_prediction, get_category_actual_summary

        actor_role, actor_name = self._resolve_actor(request)
        if not actor_role:
            return Response(
                {"error": "Authentication required to submit a season prediction."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        category = Category.objects.filter(key=key).first()
        if not category:
            return Response({"error": "Category not found"}, status=status.HTTP_404_NOT_FOUND)

        data = request.data if isinstance(request.data, dict) else {}
        predictor_name = str(data.get("predictor_name") or actor_name or "").strip()
        if not predictor_name:
            return Response({"error": "predictor_name is required."}, status=status.HTTP_400_BAD_REQUEST)

        valid_types = {choice[0] for choice in SeasonPrediction.PREDICTION_TYPE_CHOICES}
        prediction_type = str(data.get("prediction_type") or "preseason").strip().lower()
        if prediction_type not in valid_types:
            prediction_type = "preseason"

        def _clean_str_list(val):
            if not isinstance(val, list):
                return []
            return [str(item).strip() for item in val if str(item).strip()]

        predicted_standings = _clean_str_list(data.get("predicted_standings"))
        predicted_champion = str(data.get("predicted_champion") or "").strip()
        predicted_top_four = _clean_str_list(data.get("predicted_top_four"))
        predicted_bottom_two = _clean_str_list(data.get("predicted_bottom_two"))
        predicted_top_scorer = str(data.get("predicted_top_scorer") or "").strip()
        notes = str(data.get("notes") or "").strip()

        if not any([predicted_standings, predicted_champion, predicted_top_four, predicted_bottom_two, predicted_top_scorer]):
            return Response(
                {"error": "Provide at least one prediction field (standings order, champion, top 4, bottom 2, or top scorer)."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        pred = SeasonPrediction.objects.create(
            category=category,
            predictor_name=predictor_name[:128],
            prediction_type=prediction_type,
            predicted_standings=predicted_standings,
            predicted_champion=predicted_champion[:128],
            predicted_top_four=predicted_top_four,
            predicted_bottom_two=predicted_bottom_two,
            predicted_top_scorer=predicted_top_scorer[:128],
            notes=notes[:2000],
            created_by=actor_name[:128],
        )

        actual = get_category_actual_summary(category)
        return Response(
            {
                "status": "success",
                "prediction": evaluate_stored_prediction(pred, actual_summary=actual),
            },
            status=status.HTTP_201_CREATED,
        )


class SeasonPredictionDetailAPIView(views.APIView):
    """DELETE /api/categories/<key>/predictions/<prediction_id>/ (CMS admin only)."""

    permission_classes = [IsCMSAdmin]

    def delete(self, request, key, prediction_id):
        pred = SeasonPrediction.objects.filter(category__key=key, id=prediction_id).first()
        if not pred:
            return Response({"error": "Prediction not found"}, status=status.HTTP_404_NOT_FOUND)
        pred.delete()
        return Response({"status": "success", "deleted_id": prediction_id}, status=status.HTTP_200_OK)


class PracticeDashboardAPIView(views.APIView):
    """
    Admin-only Practices endpoint.
    GET /api/admin/practices/?age_group=all|u13|u15|u21|wazae|unassigned&category=...&q=...
    POST /api/admin/practices/ -> Record a daily practice performance measurement for a player.
    """

    permission_classes = [IsCMSAdmin]

    def _get_admin_username(self, request):
        from .services import get_authenticated_cms_from_request

        cms = get_authenticated_cms_from_request(request)
        if cms:
            return getattr(cms, "username", "") or "admin"
        if getattr(request, "user", None) and request.user.is_authenticated:
            return request.user.username or "admin"
        return "admin"

    def get(self, request):
        from collections import defaultdict
        from .practices import AGE_GROUPS, build_player_practice_analytics

        age_group_filter = (request.query_params.get("age_group") or "all").strip().lower()
        category_filter = (request.query_params.get("category") or "").strip()
        q = (request.query_params.get("q") or "").strip().lower()

        players_qs = (
            Player.objects.filter(is_unknown=False, is_active=True)
            .select_related("team", "category", "team__category")
            .order_by("name", "id")
        )
        if category_filter and category_filter != "all":
            players_qs = players_qs.filter(
                Q(category__key=category_filter) | Q(team__category__key=category_filter)
            )

        players_list = list(players_qs)
        player_pks = [p.id for p in players_list]

        measurements_by_player = defaultdict(list)
        if player_pks:
            for m in PracticeMeasurement.objects.filter(player_id__in=player_pks).select_related("player"):
                measurements_by_player[m.player_id].append(m)

        all_analytics = [
            build_player_practice_analytics(p, measurements_by_player.get(p.id, []))
            for p in players_list
        ]

        # Age-group counts before age_group filtering (after category filter)
        age_group_counts = {"all": len(all_analytics), "u13": 0, "u15": 0, "u21": 0, "wazae": 0, "unassigned": 0}
        for item in all_analytics:
            g = item["age_group"]
            if g in age_group_counts:
                age_group_counts[g] += 1

        filtered = all_analytics
        if age_group_filter and age_group_filter != "all":
            filtered = [item for item in filtered if item["age_group"] == age_group_filter]
        if q:
            filtered = [
                item
                for item in filtered
                if q in (item["name"] or "").lower()
                or q in (item["team_name"] or "").lower()
                or q in (item["player_id"] or "").lower()
                or q in (item["position"] or "").lower()
            ]

        # Sort: rated players first (highest overall score), then unrated alphabetically
        filtered.sort(
            key=lambda x: (x["overall_score"] is None, -(x["overall_score"] or 0.0), (x["name"] or "").lower())
        )

        assessed = [item for item in filtered if item["sessions_count"] > 0]
        total_sessions = sum(item["sessions_count"] for item in filtered)
        avg_overall = (
            round(sum(item["overall_score"] for item in assessed if item["overall_score"] is not None) / len(assessed), 1)
            if assessed
            else None
        )
        improving_candidates = [
            item for item in assessed if item.get("overall_delta") is not None and item["overall_delta"] > 0
        ]
        improving_candidates.sort(key=lambda x: x["overall_delta"], reverse=True)
        most_improved = (
            {
                "player_pk": improving_candidates[0]["player_pk"],
                "name": improving_candidates[0]["name"],
                "age_group_label": improving_candidates[0]["age_group_label"],
                "overall_delta": improving_candidates[0]["overall_delta"],
                "overall_score": improving_candidates[0]["overall_score"],
            }
            if improving_candidates
            else None
        )

        return Response(
            {
                "status": "success",
                "age_groups": AGE_GROUPS,
                "age_group_counts": age_group_counts,
                "summary": {
                    "total_players": len(filtered),
                    "assessed_players": len(assessed),
                    "total_sessions": total_sessions,
                    "avg_overall_score": avg_overall,
                    "most_improved_player": most_improved,
                },
                "players": filtered,
            },
            status=status.HTTP_200_OK,
        )

    def post(self, request):
        from datetime import date as date_cls
        from django.utils import timezone
        from .practices import build_player_practice_analytics

        data = request.data if isinstance(request.data, dict) else {}
        player_pk = data.get("player_pk")
        player_id = str(data.get("player_id") or "").strip()

        player = None
        if player_pk:
            player = Player.objects.select_related("team", "category", "team__category").filter(id=player_pk).first()
        elif player_id:
            player = Player.objects.select_related("team", "category", "team__category").filter(player_id=player_id).first()

        if not player:
            return Response({"error": "Valid player_pk or player_id is required."}, status=status.HTTP_404_NOT_FOUND)

        # Optional DOB update so admin can categorize players missing a date_of_birth
        raw_dob = str(data.get("date_of_birth") or "").strip()
        if raw_dob:
            try:
                parsed_dob = date_cls.fromisoformat(raw_dob)
                if player.date_of_birth != parsed_dob:
                    player.date_of_birth = parsed_dob
                    player.save(update_fields=["date_of_birth"])
            except ValueError:
                return Response({"error": "Invalid date_of_birth format (use YYYY-MM-DD)."}, status=status.HTTP_400_BAD_REQUEST)

        raw_date = str(data.get("session_date") or "").strip()
        if raw_date:
            try:
                session_date = date_cls.fromisoformat(raw_date)
            except ValueError:
                return Response({"error": "Invalid session_date format (use YYYY-MM-DD)."}, status=status.HTTP_400_BAD_REQUEST)
        else:
            session_date = timezone.localdate()

        def _parse_float(src, key, lo, hi, default):
            raw = src.get(key, default)
            try:
                val = float(raw)
            except (TypeError, ValueError):
                raise ValueError(f"{key} must be a number.")
            if val < lo or val > hi:
                raise ValueError(f"{key} must be between {lo} and {hi}.")
            return val

        def _parse_int(src, key, lo, default=0):
            raw = src.get(key, default)
            try:
                val = int(raw)
            except (TypeError, ValueError):
                raise ValueError(f"{key} must be an integer.")
            if val < lo:
                raise ValueError(f"{key} must be >= {lo}.")
            return val

        def _parse_assessor_entry(src, default_assessor):
            sprint_distance_m = _parse_float(src, "sprint_distance_m", 0.0, 2000.0, 0.0)
            sprint_time_s = _parse_float(src, "sprint_time_s", 0.0, 600.0, 0.0)
            if (sprint_distance_m > 0 and sprint_time_s <= 0) or (sprint_time_s > 0 and sprint_distance_m <= 0):
                raise ValueError("Provide both sprint_distance_m and sprint_time_s (> 0) to calculate speed.")
            top_speed = _parse_float(src, "top_speed", 0.0, 50.0, 0.0)
            endurance = _parse_float(src, "endurance", 1.0, 10.0, 5.0)
            positioning = _parse_float(src, "positioning", 1.0, 10.0, 5.0)
            defensive_ability = _parse_float(src, "defensive_ability", 1.0, 10.0, 5.0)
            tracking = _parse_float(src, "tracking", 1.0, 10.0, 5.0)
            tackling = _parse_float(src, "tackling", 1.0, 10.0, 5.0)
            coachability = _parse_float(src, "coachability", 1.0, 10.0, 5.0)
            passes_attempted = _parse_int(src, "passes_attempted", 0, 0)
            passes_completed = _parse_int(src, "passes_completed", 0, 0)
            if passes_attempted > 0 and passes_completed > passes_attempted:
                raise ValueError("passes_completed cannot exceed passes_attempted.")
            passing_rate = _parse_float(src, "passing_rate", 0.0, 100.0, 0.0) if passes_attempted == 0 else 0.0
            assessor = str(src.get("assessor") or src.get("assessor_name") or default_assessor).strip()[:64] or default_assessor
            return {
                "assessor": assessor,
                "sprint_distance_m": sprint_distance_m,
                "sprint_time_s": sprint_time_s,
                "top_speed": top_speed,
                "endurance": endurance,
                "passes_attempted": passes_attempted,
                "passes_completed": passes_completed,
                "passing_rate": passing_rate,
                "positioning": positioning,
                "defensive_ability": defensive_ability,
                "tracking": tracking,
                "tackling": tackling,
                "coachability": coachability,
                "notes": str(src.get("notes") or "").strip()[:500],
                "recorded_at": timezone.now().isoformat(),
            }

        admin_username = self._get_admin_username(request)[:64]
        raw_panel = data.get("panel_assessments")
        try:
            if isinstance(raw_panel, list) and len(raw_panel) > 0:
                if len(raw_panel) > PracticeMeasurement.MAX_PANEL_ASSESSORS:
                    raise ValueError(
                        f"At most {PracticeMeasurement.MAX_PANEL_ASSESSORS} admin assessors can rate a player per session."
                    )
                incoming_entries = []
                seen_assessors = set()
                for idx, item in enumerate(raw_panel):
                    if not isinstance(item, dict):
                        raise ValueError("Each panel assessment must be an object.")
                    fallback_name = admin_username if idx == 0 else f"Admin {idx + 1}"
                    parsed = _parse_assessor_entry(item, fallback_name)
                    key = parsed["assessor"].lower()
                    if key in seen_assessors:
                        raise ValueError(f"Duplicate assessor '{parsed['assessor']}' in panel submission.")
                    seen_assessors.add(key)
                    incoming_entries.append(parsed)
            else:
                incoming_entries = [_parse_assessor_entry(data, admin_username)]
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        valid_attendance = {c[0] for c in PracticeMeasurement.ATTENDANCE_CHOICES}
        attendance_status = str(data.get("attendance_status") or "present").strip().lower()
        if attendance_status not in valid_attendance:
            attendance_status = "present"

        session_title = str(data.get("session_title") or "").strip()[:128]
        existing = (
            PracticeMeasurement.objects.filter(player=player, session_date=session_date)
            .order_by("-created_at", "-id")
            .first()
        )

        merged_into_existing = False
        if existing:
            # Ensure legacy single-admin record is represented inside panel_assessments
            current_panel = list(existing.panel_assessments) if isinstance(existing.panel_assessments, list) and existing.panel_assessments else [
                {
                    "assessor": (existing.recorded_by or "admin")[:64],
                    "sprint_distance_m": existing.sprint_distance_m,
                    "sprint_time_s": existing.sprint_time_s,
                    "top_speed": existing.top_speed,
                    "endurance": existing.endurance,
                    "passes_attempted": existing.passes_attempted,
                    "passes_completed": existing.passes_completed,
                    "passing_rate": existing.passing_rate,
                    "positioning": existing.positioning,
                    "defensive_ability": existing.defensive_ability,
                    "tracking": existing.tracking,
                    "tackling": existing.tackling,
                    "coachability": existing.coachability,
                    "notes": existing.notes or "",
                    "recorded_at": existing.created_at.isoformat() if existing.created_at else "",
                }
            ]

            for entry in incoming_entries:
                match_idx = next(
                    (i for i, e in enumerate(current_panel) if str(e.get("assessor") or "").strip().lower() == entry["assessor"].lower()),
                    None,
                )
                if match_idx is not None:
                    current_panel[match_idx] = entry
                else:
                    if len(current_panel) >= PracticeMeasurement.MAX_PANEL_ASSESSORS:
                        return Response(
                            {
                                "error": f"Maximum of {PracticeMeasurement.MAX_PANEL_ASSESSORS} admin assessors per player session reached."
                            },
                            status=status.HTTP_400_BAD_REQUEST,
                        )
                    current_panel.append(entry)

            existing.panel_assessments = current_panel
            if session_title:
                existing.session_title = session_title
            existing.attendance_status = attendance_status
            existing.save()
            measurement = existing
            merged_into_existing = True
        else:
            measurement = PracticeMeasurement.objects.create(
                player=player,
                session_date=session_date,
                session_title=session_title,
                attendance_status=attendance_status,
                panel_assessments=incoming_entries,
            )

        all_player_measurements = list(PracticeMeasurement.objects.filter(player=player).select_related("player"))
        player_analytics = build_player_practice_analytics(player, all_player_measurements)

        return Response(
            {
                "status": "success",
                "merged_into_existing": merged_into_existing,
                "measurement": measurement.to_dict(),
                "player_analytics": player_analytics,
            },
            status=status.HTTP_200_OK if merged_into_existing else status.HTTP_201_CREATED,
        )


class PracticeMeasurementDetailAPIView(views.APIView):
    """DELETE /api/admin/practices/<measurement_id>/[?assessor=<name>] (CMS admin only)."""

    permission_classes = [IsCMSAdmin]

    def delete(self, request, measurement_id):
        from .practices import build_player_practice_analytics

        m = PracticeMeasurement.objects.select_related("player", "player__team", "player__category", "player__team__category").filter(id=measurement_id).first()
        if not m:
            return Response({"error": "Practice measurement not found."}, status=status.HTTP_404_NOT_FOUND)

        assessor = (request.query_params.get("assessor") or "").strip()
        if assessor and isinstance(m.panel_assessments, list) and len(m.panel_assessments) > 1:
            remaining = [
                e for e in m.panel_assessments if str(e.get("assessor") or "").strip().lower() != assessor.lower()
            ]
            if len(remaining) == len(m.panel_assessments):
                return Response({"error": f"Assessor '{assessor}' not found in this session."}, status=status.HTTP_404_NOT_FOUND)
            if remaining:
                m.panel_assessments = remaining
                m.save()
                all_m = list(PracticeMeasurement.objects.filter(player=m.player).select_related("player"))
                return Response(
                    {
                        "status": "success",
                        "removed_assessor": assessor,
                        "measurement": m.to_dict(),
                        "player_analytics": build_player_practice_analytics(m.player, all_m),
                    },
                    status=status.HTTP_200_OK,
                )

        m.delete()
        return Response({"status": "success", "deleted_id": measurement_id}, status=status.HTTP_200_OK)


class UltimateTeamAPIView(views.APIView):
    """
    Admin-only Ultimate Team auto-builder powered by Practice performance analytics.
    GET /api/admin/ultimate-team/
        ?age_group=all|u13|u15|u21|wazae|unassigned
        &formation=4-3-3|4-4-2|4-2-3-1|3-5-2|5-3-2|3-4-3|2-3-1|3-2-1|2-2-2|1-2-1|2-1-1
        &mentality=balanced|attacking|defensive|high_press|possession
        &rating_basis=latest|average|form_weighted
        &category=all|<category_key>
        &include_unassessed=true|false
        &exclude=12,34
        &lock=ST:15,GK:4
    """

    permission_classes = [IsCMSAdmin]

    def get(self, request):
        from collections import defaultdict
        from .ultimate_team import build_ultimate_team_for_queryset

        age_group = (request.query_params.get("age_group") or "all").strip().lower()
        formation = (request.query_params.get("formation") or "4-3-3").strip()
        mentality = (request.query_params.get("mentality") or "balanced").strip().lower()
        rating_basis = (request.query_params.get("rating_basis") or "latest").strip().lower()
        category_filter = (request.query_params.get("category") or "all").strip()
        include_unassessed_raw = (request.query_params.get("include_unassessed") or "true").strip().lower()
        include_unassessed = include_unassessed_raw not in ("false", "0", "no")

        excluded_pks: set[int] = set()
        raw_exclude = (request.query_params.get("exclude") or "").strip()
        if raw_exclude:
            for part in raw_exclude.split(","):
                part = part.strip()
                if part.isdigit():
                    excluded_pks.add(int(part))

        locked_slots: dict[str, int] = {}
        raw_lock = (request.query_params.get("lock") or "").strip()
        if raw_lock:
            for pair in raw_lock.split(","):
                if ":" in pair:
                    slot_id, pk_str = pair.split(":", 1)
                    slot_id = slot_id.strip().upper()
                    pk_str = pk_str.strip()
                    if slot_id and pk_str.isdigit():
                        locked_slots[slot_id] = int(pk_str)

        players_qs = (
            Player.objects.filter(is_unknown=False, is_active=True)
            .select_related("team", "category", "team__category")
            .order_by("name", "id")
        )
        if category_filter and category_filter != "all":
            players_qs = players_qs.filter(
                Q(category__key=category_filter) | Q(team__category__key=category_filter)
            )

        players_list = list(players_qs)
        player_pks = [p.id for p in players_list]

        measurements_by_player = defaultdict(list)
        if player_pks:
            for m in PracticeMeasurement.objects.filter(player_id__in=player_pks).select_related("player"):
                measurements_by_player[m.player_id].append(m)

        payload = build_ultimate_team_for_queryset(
            players_list,
            measurements_by_player,
            age_group=age_group,
            formation_key=formation,
            mentality_key=mentality,
            rating_basis=rating_basis,
            include_unassessed=include_unassessed,
            excluded_pks=excluded_pks,
            locked_slots=locked_slots,
        )
        return Response(payload, status=status.HTTP_200_OK)


def _compute_friendlies_summary(fixtures_list):
    total = len(fixtures_list)
    upcoming = sum(1 for f in fixtures_list if f.status == "upcoming")
    completed = sum(1 for f in fixtures_list if f.status == "completed")
    external_count = sum(1 for f in fixtures_list if f.match_type == "external")
    internal_count = sum(1 for f in fixtures_list if f.match_type == "internal")

    # External club record (when Ruiru Titans plays an external opponent)
    wins = draws = losses = goals_for = goals_against = 0
    for f in fixtures_list:
        if f.match_type != "external" or f.status != "completed":
            continue
        home_is_titans = "titan" in (f.home_team_name or "").lower()
        away_is_titans = "titan" in (f.away_team_name or "").lower()
        if home_is_titans and not away_is_titans:
            gf, ga = int(f.home_score or 0), int(f.away_score or 0)
        elif away_is_titans and not home_is_titans:
            gf, ga = int(f.away_score or 0), int(f.home_score or 0)
        else:
            gf, ga = int(f.home_score or 0), int(f.away_score or 0)
        goals_for += gf
        goals_against += ga
        if gf > ga:
            wins += 1
        elif gf == ga:
            draws += 1
        else:
            losses += 1

    return {
        "total": total,
        "upcoming": upcoming,
        "completed": completed,
        "external_count": external_count,
        "internal_count": internal_count,
        "wins": wins,
        "draws": draws,
        "losses": losses,
        "goals_for": goals_for,
        "goals_against": goals_against,
    }


def _sanitize_friendly_events(raw_events):
    if not isinstance(raw_events, list):
        return []
    valid_types = {"goal", "assist", "owngoal", "yellow", "red", "sub", "note"}
    cleaned = []
    for idx, item in enumerate(raw_events[:60]):
        if not isinstance(item, dict):
            continue
        ev_type = str(item.get("type") or "goal").strip().lower()
        if ev_type not in valid_types:
            ev_type = "goal"
        side = str(item.get("side") or "home").strip().lower()
        if side not in ("home", "away"):
            side = "home"
        player_name = str(item.get("player_name") or "").strip()[:80]
        if not player_name:
            continue
        raw_min = str(item.get("minute") or "").strip()[:10]
        note = str(item.get("note") or "").strip()[:140]
        cleaned.append(
            {
                "id": str(item.get("id") or f"ev-{idx + 1}"),
                "type": ev_type,
                "side": side,
                "player_name": player_name,
                "minute": raw_min,
                "note": note,
            }
        )
    return cleaned


class FriendlyFixtureListCreateAPIView(views.APIView):
    """
    GET /api/friendlies/?match_type=all|external|internal&age_group=all|u13|u15|u21|wazae&status=all|upcoming|completed
    POST /api/friendlies/ (CMS Admin only)
    """

    permission_classes = [ReadOnlyOrCMSAdmin]

    def get(self, request):
        match_type = (request.query_params.get("match_type") or "all").strip().lower()
        age_group = (request.query_params.get("age_group") or "all").strip().lower()
        status_filter = (request.query_params.get("status") or "all").strip().lower()

        all_fixtures = list(FriendlyFixture.objects.all())
        summary = _compute_friendlies_summary(all_fixtures)

        filtered = all_fixtures
        if match_type in ("external", "internal"):
            filtered = [f for f in filtered if f.match_type == match_type]
        if age_group in ("u13", "u15", "u21", "wazae"):
            filtered = [f for f in filtered if f.age_group == age_group]
        if status_filter in ("upcoming", "completed", "postponed", "cancelled"):
            filtered = [f for f in filtered if f.status == status_filter]

        # Sort upcoming soonest-first, then completed newest-first
        upcoming_list = sorted(
            [f for f in filtered if f.status in ("upcoming", "postponed")],
            key=lambda f: (f.match_date, f.kickoff_time or "", f.id),
        )
        other_list = sorted(
            [f for f in filtered if f.status not in ("upcoming", "postponed")],
            key=lambda f: (f.match_date, f.id),
            reverse=True,
        )
        ordered = upcoming_list + other_list

        return Response(
            {
                "status": "success",
                "summary": summary,
                "fixtures": [f.to_dict() for f in ordered],
            },
            status=status.HTTP_200_OK,
        )

    def post(self, request):
        from datetime import date as date_cls
        from .services import get_authenticated_cms_from_request

        data = request.data if isinstance(request.data, dict) else {}
        home_team_name = str(data.get("home_team_name") or "").strip()[:128]
        away_team_name = str(data.get("away_team_name") or "").strip()[:128]
        if not home_team_name or not away_team_name:
            return Response(
                {"error": "Both home_team_name and away_team_name are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if home_team_name.lower() == away_team_name.lower():
            return Response(
                {"error": "Home and away teams must be different."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        raw_date = str(data.get("match_date") or "").strip()
        try:
            match_date = date_cls.fromisoformat(raw_date)
        except ValueError:
            return Response(
                {"error": "Valid match_date (YYYY-MM-DD) is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        match_type = str(data.get("match_type") or "external").strip().lower()
        if match_type not in ("external", "internal"):
            match_type = "external"

        age_group = str(data.get("age_group") or "all").strip().lower()
        if age_group not in ("all", "u13", "u15", "u21", "wazae"):
            age_group = "all"

        st = str(data.get("status") or "upcoming").strip().lower()
        if st not in ("upcoming", "completed", "postponed", "cancelled"):
            st = "upcoming"

        try:
            home_score = max(0, int(data.get("home_score") or 0))
            away_score = max(0, int(data.get("away_score") or 0))
        except (TypeError, ValueError):
            return Response({"error": "Scores must be non-negative integers."}, status=status.HTTP_400_BAD_REQUEST)

        cms = get_authenticated_cms_from_request(request)
        actor = getattr(cms, "username", "") or (
            request.user.username if getattr(request, "user", None) and request.user.is_authenticated else "admin"
        )

        fixture = FriendlyFixture.objects.create(
            match_type=match_type,
            age_group=age_group,
            title=str(data.get("title") or ("Internal Club Friendly" if match_type == "internal" else "Club Friendly")).strip()[:160],
            home_team_name=home_team_name,
            away_team_name=away_team_name,
            home_team_id=str(data.get("home_team_id") or "").strip()[:64],
            away_team_id=str(data.get("away_team_id") or "").strip()[:64],
            match_date=match_date,
            kickoff_time=str(data.get("kickoff_time") or "15:00").strip()[:16],
            venue=str(data.get("venue") or "Thoome Pri.").strip()[:160],
            referee=str(data.get("referee") or "").strip()[:128],
            status=st,
            home_score=home_score,
            away_score=away_score,
            events=_sanitize_friendly_events(data.get("events")),
            notes=str(data.get("notes") or "").strip()[:2000],
            created_by=actor[:128],
        )

        return Response(
            {"status": "success", "fixture": fixture.to_dict()},
            status=status.HTTP_201_CREATED,
        )


class FriendlyFixtureDetailAPIView(views.APIView):
    """PATCH / DELETE /api/friendlies/<fixture_id>/ (CMS Admin only)."""

    permission_classes = [ReadOnlyOrCMSAdmin]

    def get(self, request, fixture_id):
        fixture = FriendlyFixture.objects.filter(id=fixture_id).first()
        if not fixture:
            return Response({"error": "Friendly fixture not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response({"status": "success", "fixture": fixture.to_dict()}, status=status.HTTP_200_OK)

    def patch(self, request, fixture_id):
        from datetime import date as date_cls

        fixture = FriendlyFixture.objects.filter(id=fixture_id).first()
        if not fixture:
            return Response({"error": "Friendly fixture not found."}, status=status.HTTP_404_NOT_FOUND)

        data = request.data if isinstance(request.data, dict) else {}

        if "match_type" in data and str(data["match_type"]).strip().lower() in ("external", "internal"):
            fixture.match_type = str(data["match_type"]).strip().lower()
        if "age_group" in data and str(data["age_group"]).strip().lower() in ("all", "u13", "u15", "u21", "wazae"):
            fixture.age_group = str(data["age_group"]).strip().lower()
        if "title" in data:
            fixture.title = str(data["title"] or "").strip()[:160]
        if "home_team_name" in data and str(data["home_team_name"]).strip():
            fixture.home_team_name = str(data["home_team_name"]).strip()[:128]
        if "away_team_name" in data and str(data["away_team_name"]).strip():
            fixture.away_team_name = str(data["away_team_name"]).strip()[:128]
        if "home_team_id" in data:
            fixture.home_team_id = str(data["home_team_id"] or "").strip()[:64]
        if "away_team_id" in data:
            fixture.away_team_id = str(data["away_team_id"] or "").strip()[:64]
        if "match_date" in data and str(data["match_date"]).strip():
            try:
                fixture.match_date = date_cls.fromisoformat(str(data["match_date"]).strip())
            except ValueError:
                return Response({"error": "Invalid match_date format (YYYY-MM-DD)."}, status=status.HTTP_400_BAD_REQUEST)
        if "kickoff_time" in data:
            fixture.kickoff_time = str(data["kickoff_time"] or "").strip()[:16]
        if "venue" in data:
            fixture.venue = str(data["venue"] or "").strip()[:160]
        if "referee" in data:
            fixture.referee = str(data["referee"] or "").strip()[:128]
        if "status" in data and str(data["status"]).strip().lower() in ("upcoming", "completed", "postponed", "cancelled"):
            fixture.status = str(data["status"]).strip().lower()
        if "home_score" in data:
            try:
                fixture.home_score = max(0, int(data["home_score"]))
            except (TypeError, ValueError):
                return Response({"error": "home_score must be a non-negative integer."}, status=status.HTTP_400_BAD_REQUEST)
        if "away_score" in data:
            try:
                fixture.away_score = max(0, int(data["away_score"]))
            except (TypeError, ValueError):
                return Response({"error": "away_score must be a non-negative integer."}, status=status.HTTP_400_BAD_REQUEST)
        if "events" in data:
            fixture.events = _sanitize_friendly_events(data["events"])
        if "notes" in data:
            fixture.notes = str(data["notes"] or "").strip()[:2000]

        fixture.save()
        return Response({"status": "success", "fixture": fixture.to_dict()}, status=status.HTTP_200_OK)

    def delete(self, request, fixture_id):
        fixture = FriendlyFixture.objects.filter(id=fixture_id).first()
        if not fixture:
            return Response({"error": "Friendly fixture not found."}, status=status.HTTP_404_NOT_FOUND)
        fixture.delete()
        return Response({"status": "success", "deleted_id": fixture_id}, status=status.HTTP_200_OK)



class AIExecutionLogListAPIView(views.APIView):
    """
    GET /api/ai/logs/
    Admin-only telemetry & audit endpoint for AI report executions.
    """
    permission_classes = [IsCMSAdmin]

    def get(self, request):
        from django.db.models import Avg, Sum

        engine = (request.query_params.get("engine") or "").strip().lower()
        grounding = (request.query_params.get("grounding") or "").strip().lower()
        category = (request.query_params.get("category") or "").strip()
        try:
            limit = int(request.query_params.get("limit") or 100)
        except (TypeError, ValueError):
            limit = 100
        limit = max(1, min(limit, 300))

        base_qs = AIExecutionLog.objects.all()
        agg = base_qs.aggregate(
            total_input_tokens=Sum("input_tokens"),
            total_output_tokens=Sum("output_tokens"),
            avg_latency_ms=Avg("latency_ms"),
        )
        summary = {
            "total_count": base_qs.count(),
            "gemini_count": base_qs.filter(engine_used="gemini").count(),
            "fallback_count": base_qs.filter(engine_used="builtin_fallback").count(),
            "mismatch_count": base_qs.filter(grounding_result="mismatch_corrected").count(),
            "feedback_up_count": base_qs.filter(feedback_rating="up").count(),
            "feedback_down_count": base_qs.filter(feedback_rating="down").count(),
            "total_input_tokens": int(agg["total_input_tokens"] or 0),
            "total_output_tokens": int(agg["total_output_tokens"] or 0),
            "avg_latency_ms": int(round(agg["avg_latency_ms"] or 0)),
        }

        qs = base_qs
        if engine and engine != "all":
            qs = qs.filter(engine_used=engine)
        if grounding and grounding != "all":
            qs = qs.filter(grounding_result=grounding)
        if category and category != "all":
            qs = qs.filter(category_key=category)

        return Response({
            "status": "success",
            "summary": summary,
            "logs": [item.to_dict() for item in qs[:limit]],
        })


class AIFeedbackAPIView(views.APIView):
    """
    POST /api/ai/feedback/
    Records lightweight thumbs-up / thumbs-down user feedback tied to an AI trace_id.
    """
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        from .ai_observability import sanitize_string
        from .metrics import record_ai_feedback

        data = request.data or {}
        trace_id = str(data.get("trace_id") or "").strip()[:64]
        rating = str(data.get("rating") or "").strip().lower()
        note = sanitize_string(str(data.get("note") or "").strip())[:255]

        if not trace_id or rating not in ("up", "down"):
            return Response(
                {"error": "trace_id and rating ('up' or 'down') are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        log_row = AIExecutionLog.objects.filter(trace_id=trace_id).first()
        if not log_row:
            return Response({"error": "Trace not found."}, status=status.HTTP_404_NOT_FOUND)

        log_row.feedback_rating = rating
        if note:
            log_row.feedback_note = note
        log_row.save(update_fields=["feedback_rating", "feedback_note"])

        try:
            record_ai_feedback(rating)
        except Exception:
            pass

        return Response({"status": "success", "trace_id": trace_id, "rating": rating})




