"""Season prediction evaluation and accuracy scoring utilities."""

from __future__ import annotations

from typing import Any

from .models import Category, Fixture, MatchEvent, SeasonPrediction


def _norm(value: str | None) -> str:
    return " ".join((value or "").strip().lower().split())


def get_category_actual_summary(category: Category) -> dict[str, Any]:
    """Compute canonical standings, completion state, and top scorers for a category."""
    teams = list(category.teams.all())
    table: dict[str, dict[str, Any]] = {}
    for team in teams:
        table[team.team_id] = {
            "team_id": team.team_id,
            "team_name": team.name,
            "color": team.color,
            "played": 0,
            "won": 0,
            "drawn": 0,
            "lost": 0,
            "goals_for": 0,
            "goals_against": 0,
            "goal_difference": 0,
            "points": 0,
        }

    fixtures = list(
        Fixture.objects.filter(category=category)
        .select_related("home_team", "away_team", "walkover_winner")
        .prefetch_related("events")
    )
    total_fixtures = len(fixtures)
    played_fixtures = 0

    for fixture in fixtures:
        is_completed = bool(fixture.played or fixture.walkover_winner_id)
        if not is_completed:
            continue
        played_fixtures += 1
        if not fixture.home_team or not fixture.away_team:
            continue
        h_id = fixture.home_team.team_id
        a_id = fixture.away_team.team_id
        if h_id not in table or a_id not in table:
            continue

        hs, as_score = fixture.score
        table[h_id]["played"] += 1
        table[a_id]["played"] += 1
        table[h_id]["goals_for"] += hs
        table[h_id]["goals_against"] += as_score
        table[a_id]["goals_for"] += as_score
        table[a_id]["goals_against"] += hs

        if hs > as_score:
            table[h_id]["won"] += 1
            table[h_id]["points"] += 3
            table[a_id]["lost"] += 1
        elif hs < as_score:
            table[a_id]["won"] += 1
            table[a_id]["points"] += 3
            table[h_id]["lost"] += 1
        else:
            table[h_id]["drawn"] += 1
            table[a_id]["drawn"] += 1
            table[h_id]["points"] += 1
            table[a_id]["points"] += 1

    rows = list(table.values())
    for row in rows:
        row["goal_difference"] = row["goals_for"] - row["goals_against"]
    rows.sort(
        key=lambda r: (r["points"], r["goal_difference"], r["goals_for"], r["team_name"].lower()),
        reverse=True,
    )

    standings: list[dict[str, Any]] = []
    for idx, row in enumerate(rows, start=1):
        standings.append({"rank": idx, **row})

    # Compute top scorers
    goal_events = MatchEvent.objects.filter(
        fixture__category=category,
        event_type="goal",
        is_interference=False,
    ).select_related("player", "team")

    scorer_map: dict[str, dict[str, Any]] = {}
    for ev in goal_events:
        if not ev.player:
            continue
        pid = ev.player.player_id
        if pid not in scorer_map:
            scorer_map[pid] = {
                "player_id": pid,
                "player_name": ev.player.name,
                "team_name": ev.team.name if ev.team else (ev.player.team.name if ev.player.team else "Free Agent"),
                "goals": 0,
            }
        scorer_map[pid]["goals"] += 1

    sorted_scorers = sorted(
        scorer_map.values(),
        key=lambda s: (-s["goals"], s["player_name"].lower()),
    )
    max_goals = sorted_scorers[0]["goals"] if sorted_scorers else 0
    top_scorers = [s for s in sorted_scorers if s["goals"] == max_goals and max_goals > 0]

    actual_champion = (
        category.champion_team
        if category.champion_team
        else (standings[0]["team_name"] if standings and played_fixtures > 0 else "")
    )

    return {
        "category_key": category.key,
        "category_label": category.label,
        "mode": category.mode,
        "is_ended": bool(category.is_ended),
        "total_fixtures": total_fixtures,
        "played_fixtures": played_fixtures,
        "all_fixtures_played": total_fixtures > 0 and played_fixtures >= total_fixtures,
        "standings": standings,
        "actual_champion": actual_champion,
        "actual_top_four": [r["team_name"] for r in standings[:4]],
        "actual_bottom_two": [r["team_name"] for r in standings[-2:]] if len(standings) >= 2 else [],
        "actual_top_scorers": top_scorers,
    }


def _resolve_team_entry(
    raw_name: str,
    by_name: dict[str, dict[str, Any]],
    by_id: dict[str, dict[str, Any]],
) -> dict[str, Any] | None:
    key = _norm(raw_name)
    if not key:
        return None
    if key in by_name:
        return by_name[key]
    if key in by_id:
        return by_id[key]
    # Substring fallback when unambiguous
    matches = [row for norm_name, row in by_name.items() if key in norm_name or norm_name in key]
    if len(matches) == 1:
        return matches[0]
    return None


def evaluate_prediction(
    actual_summary: dict[str, Any],
    *,
    predicted_standings: list[str] | None = None,
    predicted_champion: str = "",
    predicted_top_four: list[str] | None = None,
    predicted_bottom_two: list[str] | None = None,
    predicted_top_scorer: str = "",
) -> dict[str, Any]:
    """Score a season prediction against actual standings and top scorers."""
    standings_rows: list[dict[str, Any]] = actual_summary.get("standings", [])
    by_name = {_norm(r["team_name"]): r for r in standings_rows}
    by_id = {_norm(r["team_id"]): r for r in standings_rows}

    clean_standings = [str(t).strip() for t in (predicted_standings or []) if str(t).strip()]
    eff_champion = (predicted_champion or "").strip() or (clean_standings[0] if clean_standings else "")
    eff_top_four = [str(t).strip() for t in (predicted_top_four or []) if str(t).strip()] or clean_standings[:4]
    eff_bottom_two = (
        [str(t).strip() for t in (predicted_bottom_two or []) if str(t).strip()]
        or (clean_standings[-2:] if len(clean_standings) >= 2 else [])
    )
    eff_top_scorer = (predicted_top_scorer or "").strip()

    # 1. Champion evaluation
    actual_champion = actual_summary.get("actual_champion", "")
    champion_correct: bool | None = None
    if eff_champion and actual_champion:
        pred_champ_row = _resolve_team_entry(eff_champion, by_name, by_id)
        pred_champ_norm = _norm(pred_champ_row["team_name"]) if pred_champ_row else _norm(eff_champion)
        champion_correct = pred_champ_norm == _norm(actual_champion)

    # 2. Top-4 evaluation
    actual_top_four: list[str] = actual_summary.get("actual_top_four", [])
    actual_top_four_norms = {_norm(t) for t in actual_top_four}
    top_four_hits: list[str] = []
    if eff_top_four and actual_top_four:
        seen_hits: set[str] = set()
        for pick in eff_top_four:
            resolved = _resolve_team_entry(pick, by_name, by_id)
            canonical = resolved["team_name"] if resolved else pick
            if _norm(canonical) in actual_top_four_norms and _norm(canonical) not in seen_hits:
                top_four_hits.append(canonical)
                seen_hits.add(_norm(canonical))
    top_four_total = len(actual_top_four) if eff_top_four else 0
    top_four_accuracy_pct = (
        round((len(top_four_hits) / top_four_total) * 100.0, 1) if top_four_total > 0 else None
    )

    # 3. Bottom-2 evaluation
    actual_bottom_two: list[str] = actual_summary.get("actual_bottom_two", [])
    actual_bottom_two_norms = {_norm(t) for t in actual_bottom_two}
    bottom_two_hits: list[str] = []
    if eff_bottom_two and actual_bottom_two:
        seen_b2: set[str] = set()
        for pick in eff_bottom_two:
            resolved = _resolve_team_entry(pick, by_name, by_id)
            canonical = resolved["team_name"] if resolved else pick
            if _norm(canonical) in actual_bottom_two_norms and _norm(canonical) not in seen_b2:
                bottom_two_hits.append(canonical)
                seen_b2.add(_norm(canonical))
    bottom_two_total = len(actual_bottom_two) if eff_bottom_two else 0
    bottom_two_accuracy_pct = (
        round((len(bottom_two_hits) / bottom_two_total) * 100.0, 1) if bottom_two_total > 0 else None
    )

    # 4. Top scorer evaluation
    actual_top_scorers: list[dict[str, Any]] = actual_summary.get("actual_top_scorers", [])
    top_scorer_correct: bool | None = None
    if eff_top_scorer and actual_top_scorers:
        pred_s = _norm(eff_top_scorer)
        top_scorer_correct = any(
            pred_s == _norm(s["player_name"])
            or pred_s in _norm(s["player_name"])
            or _norm(s["player_name"]) in pred_s
            for s in actual_top_scorers
        )

    # 5. Position-by-position table comparison
    team_comparisons: list[dict[str, Any]] = []
    abs_errors: list[int] = []
    exact_matches = 0
    unmatched_teams: list[str] = []

    for pred_rank, pick in enumerate(clean_standings, start=1):
        resolved = _resolve_team_entry(pick, by_name, by_id)
        if not resolved:
            unmatched_teams.append(pick)
            team_comparisons.append(
                {
                    "team_name": pick,
                    "predicted_rank": pred_rank,
                    "actual_rank": None,
                    "rank_delta": None,
                    "abs_error": None,
                    "exact_match": False,
                }
            )
            continue
        actual_rank = int(resolved["rank"])
        delta = pred_rank - actual_rank  # positive => finished higher than predicted
        err = abs(delta)
        is_exact = err == 0
        abs_errors.append(err)
        if is_exact:
            exact_matches += 1
        team_comparisons.append(
            {
                "team_name": resolved["team_name"],
                "predicted_rank": pred_rank,
                "actual_rank": actual_rank,
                "rank_delta": delta,
                "abs_error": err,
                "exact_match": is_exact,
            }
        )

    mae = round(sum(abs_errors) / len(abs_errors), 2) if abs_errors else None

    # 6. Weighted overall accuracy score (0-100), normalized across provided components
    weighted_sum = 0.0
    total_weight = 0.0
    if champion_correct is not None:
        weighted_sum += (100.0 if champion_correct else 0.0) * 0.25
        total_weight += 0.25
    if top_four_accuracy_pct is not None:
        weighted_sum += top_four_accuracy_pct * 0.25
        total_weight += 0.25
    if bottom_two_accuracy_pct is not None:
        weighted_sum += bottom_two_accuracy_pct * 0.15
        total_weight += 0.15
    if top_scorer_correct is not None:
        weighted_sum += (100.0 if top_scorer_correct else 0.0) * 0.15
        total_weight += 0.15
    if mae is not None and len(standings_rows) > 1:
        max_avg_err = len(standings_rows) / 2.0
        table_score = max(0.0, 100.0 * (1.0 - (mae / max_avg_err)))
        weighted_sum += table_score * 0.20
        total_weight += 0.20

    overall_accuracy = round(weighted_sum / total_weight, 1) if total_weight > 0 else None

    return {
        "predicted_champion": eff_champion,
        "actual_champion": actual_champion,
        "champion_correct": champion_correct,
        "predicted_top_four": eff_top_four,
        "actual_top_four": actual_top_four,
        "top_four_hits": top_four_hits,
        "top_four_hit_count": len(top_four_hits),
        "top_four_total": top_four_total,
        "top_four_accuracy_pct": top_four_accuracy_pct,
        "predicted_bottom_two": eff_bottom_two,
        "actual_bottom_two": actual_bottom_two,
        "bottom_two_hits": bottom_two_hits,
        "bottom_two_hit_count": len(bottom_two_hits),
        "bottom_two_total": bottom_two_total,
        "bottom_two_accuracy_pct": bottom_two_accuracy_pct,
        "predicted_top_scorer": eff_top_scorer,
        "actual_top_scorers": actual_top_scorers,
        "top_scorer_correct": top_scorer_correct,
        "exact_position_matches": exact_matches,
        "matched_team_count": len(abs_errors),
        "mean_absolute_rank_error": mae,
        "overall_accuracy_score": overall_accuracy,
        "unmatched_teams": unmatched_teams,
        "team_comparisons": team_comparisons,
    }


def evaluate_stored_prediction(
    prediction: SeasonPrediction,
    actual_summary: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Serialize a stored SeasonPrediction together with its live accuracy evaluation."""
    summary = actual_summary or get_category_actual_summary(prediction.category)
    data = prediction.to_dict()
    data["evaluation"] = evaluate_prediction(
        summary,
        predicted_standings=data["predicted_standings"],
        predicted_champion=data["predicted_champion"],
        predicted_top_four=data["predicted_top_four"],
        predicted_bottom_two=data["predicted_bottom_two"],
        predicted_top_scorer=data["predicted_top_scorer"],
    )
    return data
