"""Practice performance scoring, age-group categorization, and progression analytics."""

from __future__ import annotations

from datetime import date
from typing import Any

from django.utils import timezone

TOP_SPEED_BENCHMARK_KMH = 35.0

AGE_GROUPS = [
    {"key": "u13", "label": "U13 (<14)", "description": "Under 14 years"},
    {"key": "u15", "label": "U15 (<17)", "description": "14 to 16 years"},
    {"key": "u21", "label": "U21 (<23)", "description": "17 to 22 years"},
    {"key": "wazae", "label": "Wazae (23+)", "description": "23 years and above"},
    {"key": "unassigned", "label": "Age Unset", "description": "Date of birth not recorded"},
]

METRIC_META = {
    "top_speed": {
        "label": "Top Speed",
        "unit": "km/h",
        "advice": "Add short-burst 10m–30m acceleration sprints and plyometric drills.",
    },
    "endurance": {
        "label": "Endurance",
        "unit": "/10",
        "advice": "Incorporate high-intensity interval runs (HIIT) and box-to-box conditioning.",
    },
    "passing_rate": {
        "label": "Passing Rate",
        "unit": "%",
        "advice": "Focus on first-touch control, rondo triangles, and quick pass-and-move under pressure.",
    },
    "positioning": {
        "label": "Positioning",
        "unit": "/10",
        "advice": "Work on tactical shape walkthroughs, scanning before receiving, and half-space movement.",
    },
    "defensive_ability": {
        "label": "Defensive Ability",
        "unit": "/10",
        "advice": "Drill 1v1 jockeying/containment, recovery runs, and defensive compactness.",
    },
    "tracking": {
        "label": "Tracking",
        "unit": "/10",
        "advice": "Focus on off-the-ball awareness, tracking runners into the box, and immediate defensive transition.",
    },
    "tackling": {
        "label": "Tackling",
        "unit": "/10",
        "advice": "Practice 1v1 timing, standing tackles, body positioning, and clean ball-winning challenges.",
    },
    "coachability": {
        "label": "Coachability",
        "unit": "/10",
        "advice": "Set clear session micro-goals and reinforce feedback implementation during scrimmages.",
    },
}


def compute_sprint_speed(sprint_distance_m: float, sprint_time_s: float) -> float:
    """Calculate sprint speed in km/h from distance (meters) and time (seconds)."""
    dist = float(sprint_distance_m or 0.0)
    time_s = float(sprint_time_s or 0.0)
    if dist <= 0.0 or time_s <= 0.0:
        return 0.0
    return round((dist / time_s) * 3.6, 2)


def compute_passing_rate(passes_attempted: int, passes_completed: int) -> float:
    """Calculate passing accuracy percentage (completed / attempted * 100)."""
    attempted = max(0, int(passes_attempted or 0))
    completed = max(0, int(passes_completed or 0))
    if attempted == 0:
        return 0.0
    completed = min(completed, attempted)
    return round((completed / attempted) * 100.0, 1)


def normalize_metric(metric_key: str, value: float) -> float:
    """Normalize any practice metric to a 0-100 scale."""
    val = float(value or 0.0)
    if metric_key == "top_speed":
        return round(min(max(val, 0.0) / TOP_SPEED_BENCHMARK_KMH, 1.0) * 100.0, 1)
    if metric_key == "passing_rate":
        return round(min(max(val, 0.0), 100.0), 1)
    # 1-10 scale metrics
    return round(min(max(val, 0.0), 10.0) * 10.0, 1)


def compute_overall_score(
    *,
    top_speed: float,
    endurance: float,
    passing_rate: float,
    positioning: float,
    defensive_ability: float,
    tracking: float = 5.0,
    tackling: float = 5.0,
    coachability: float,
) -> float:
    """Compute a 0-100 composite performance score across all eight practice metrics."""
    components = [
        normalize_metric("top_speed", top_speed),
        normalize_metric("endurance", endurance),
        normalize_metric("passing_rate", passing_rate),
        normalize_metric("positioning", positioning),
        normalize_metric("defensive_ability", defensive_ability),
        normalize_metric("tracking", tracking),
        normalize_metric("tackling", tackling),
        normalize_metric("coachability", coachability),
    ]
    return round(sum(components) / len(components), 1)


def calculate_player_age(dob: date | None, reference_date: date | None = None) -> int | None:
    """Compute exact age in full years from date_of_birth."""
    if not dob:
        return None
    today = reference_date or timezone.localdate()
    age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
    return max(0, age)


def categorize_age_group(age: int | None) -> dict[str, str]:
    """Categorize player into U13 (<14), U15 (<17), U21 (<23), or Wazae (23+)."""
    if age is None:
        return {"key": "unassigned", "label": "Age Unset"}
    if age < 14:
        return {"key": "u13", "label": "U13 (<14)"}
    if age < 17:
        return {"key": "u15", "label": "U15 (<17)"}
    if age < 23:
        return {"key": "u21", "label": "U21 (<23)"}
    return {"key": "wazae", "label": "Wazae (23+)"}


def get_performance_tier(score: float | None) -> str:
    if score is None:
        return "Unrated"
    if score >= 85.0:
        return "Elite"
    if score >= 70.0:
        return "Strong"
    if score >= 55.0:
        return "Developing"
    return "Needs Focus"


def _format_delta(metric_key: str, delta: float) -> str:
    sign = "+" if delta > 0 else ""
    unit = METRIC_META[metric_key]["unit"]
    if unit == "km/h":
        return f"{sign}{delta:.1f} km/h"
    if unit == "%":
        return f"{sign}{delta:.1f}%"
    return f"{sign}{delta:.1f}"


def build_player_practice_analytics(
    player: Any,
    measurements: list[Any],
    *,
    reference_date: date | None = None,
) -> dict[str, Any]:
    """Build complete age-group classification, performance summary, and progression analytics for a player."""
    age = calculate_player_age(player.date_of_birth, reference_date=reference_date)
    age_group = categorize_age_group(age)

    # Sort chronologically (oldest -> newest)
    ordered = sorted(
        measurements,
        key=lambda m: (m.session_date, m.created_at or timezone.now(), m.id or 0),
    )
    history = [m.to_dict() for m in ordered]
    session_count = len(history)

    latest = history[-1] if session_count >= 1 else None
    previous = history[-2] if session_count >= 2 else None
    baseline = history[0] if session_count >= 1 else None

    metric_keys = (
        "top_speed",
        "endurance",
        "passing_rate",
        "positioning",
        "defensive_ability",
        "tracking",
        "tackling",
        "coachability",
    )

    averages: dict[str, float] = {}
    if session_count > 0:
        for k in (*metric_keys, "overall_score"):
            averages[k] = round(sum(float(m[k]) for m in history) / session_count, 1)

    deltas_vs_previous: dict[str, float] = {}
    deltas_vs_baseline: dict[str, float] = {}
    improvements: list[dict[str, Any]] = []
    declines: list[dict[str, Any]] = []

    if latest and previous:
        for k in (*metric_keys, "overall_score"):
            deltas_vs_previous[k] = round(float(latest[k]) - float(previous[k]), 2)
        for k in metric_keys:
            d = deltas_vs_previous[k]
            if d > 0.05:
                improvements.append(
                    {
                        "metric": k,
                        "label": METRIC_META[k]["label"],
                        "delta": d,
                        "display": f"{METRIC_META[k]['label']} ({_format_delta(k, d)})",
                    }
                )
            elif d < -0.05:
                declines.append(
                    {
                        "metric": k,
                        "label": METRIC_META[k]["label"],
                        "delta": d,
                        "display": f"{METRIC_META[k]['label']} ({_format_delta(k, d)})",
                    }
                )
        improvements.sort(key=lambda x: x["delta"], reverse=True)
        declines.sort(key=lambda x: x["delta"])

    if latest and baseline and session_count >= 2:
        for k in (*metric_keys, "overall_score"):
            deltas_vs_baseline[k] = round(float(latest[k]) - float(baseline[k]), 2)

    # Trend classification
    if session_count == 0:
        trend = "unrated"
    elif session_count == 1:
        trend = "baseline"
    else:
        overall_delta = deltas_vs_previous.get("overall_score", 0.0)
        if overall_delta > 0.5:
            trend = "improving"
        elif overall_delta < -0.5:
            trend = "declining"
        else:
            trend = "steady"

    # Strengths & Areas of Improvement
    strengths: list[dict[str, Any]] = []
    areas_of_improvement: list[dict[str, Any]] = []
    if latest:
        scored_metrics = []
        for k in metric_keys:
            norm = normalize_metric(k, latest[k])
            scored_metrics.append((k, latest[k], norm))
        scored_metrics.sort(key=lambda x: x[2], reverse=True)

        for k, raw_val, norm in scored_metrics:
            if norm >= 75.0:
                strengths.append(
                    {
                        "metric": k,
                        "label": METRIC_META[k]["label"],
                        "value": raw_val,
                        "normalized_score": norm,
                    }
                )

        # Weakest metrics (< 65 normalized) or declining metrics, always at least bottom 2 if below 80
        weak_keys: set[str] = set()
        for k, raw_val, norm in reversed(scored_metrics):
            delta_prev = deltas_vs_previous.get(k, 0.0)
            if norm < 65.0 or delta_prev < -0.5 or (len(areas_of_improvement) < 2 and norm < 80.0):
                if k in weak_keys:
                    continue
                weak_keys.add(k)
                reason = "Below target benchmark" if norm < 65.0 else (
                    "Declined since last session" if delta_prev < -0.5 else "Opportunity to reach elite level"
                )
                areas_of_improvement.append(
                    {
                        "metric": k,
                        "label": METRIC_META[k]["label"],
                        "value": raw_val,
                        "normalized_score": norm,
                        "delta_vs_previous": delta_prev if previous else None,
                        "reason": reason,
                        "recommendation": METRIC_META[k]["advice"],
                    }
                )

    eff_cat = player.effective_category
    raw_pref = getattr(player, "preferred_positions", None)
    preferred_positions = [str(p).strip().upper() for p in raw_pref if str(p).strip()] if isinstance(raw_pref, list) else []
    active_foot = str(getattr(player, "active_foot", "") or "right").strip().lower()
    return {
        "player_pk": player.id,
        "player_id": player.player_id,
        "name": player.name,
        "position": player.position or "",
        "preferred_positions": preferred_positions,
        "active_foot": active_foot,
        "jersey_number": player.jersey_number,
        "team_id": player.team.team_id if player.team else None,
        "team_name": player.team.name if player.team else "Free Agent",
        "category_key": eff_cat.key if eff_cat else "",
        "category_label": eff_cat.label if eff_cat else "",
        "date_of_birth": player.date_of_birth.isoformat() if player.date_of_birth else None,
        "age": age,
        "age_group": age_group["key"],
        "age_group_label": age_group["label"],
        "sessions_count": session_count,
        "latest": latest,
        "previous": previous,
        "averages": averages,
        "overall_score": latest["overall_score"] if latest else None,
        "performance_tier": get_performance_tier(latest["overall_score"] if latest else None),
        "trend": trend,
        "overall_delta": deltas_vs_previous.get("overall_score") if previous else None,
        "deltas_vs_previous": deltas_vs_previous,
        "deltas_vs_baseline": deltas_vs_baseline,
        "improvements": improvements,
        "declines": declines,
        "strengths": strengths,
        "areas_of_improvement": areas_of_improvement,
        "history": history,
    }
