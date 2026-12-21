"""
AI Observability helpers for Ruiru Titans:
- Recursive PII & secret sanitization (never persist or export raw keys/tokens/phones)
- Deterministic grounding validation against verified squad rosters and match data
- Token cost estimation
"""

from decimal import Decimal
import re
from typing import Any

PROMPT_VERSION = "matchweek-report-v2"
DEFAULT_GEMINI_MODEL = "gemini-1.5-flash"

SECRET_KEY_SUBSTRINGS = (
    "token",
    "secret",
    "password",
    "hmac",
    "api_key",
    "apikey",
    "authorization",
    "cookie",
    "temp_code",
    "credential",
)

# Kenyan phone numbers (+2547..., 2547..., 07..., 01...)
PHONE_PATTERN = re.compile(r"(?:\+?254|0)(?:7|1)\d{8}\b")
# Bearer / API key patterns inside free-form strings or URLs
BEARER_PATTERN = re.compile(r"(?i)\b(bearer\s+)[A-Za-z0-9\-._~+/]+=*")
QUERY_KEY_PATTERN = re.compile(r"(?i)([?&](?:key|api_key|token|secret)=)[^&\s]+")
GEMINI_KEY_PATTERN = re.compile(r"\bAIza[0-9A-Za-z\-_]{20,}\b")

# Approximate USD per 1M tokens for Gemini 1.5 Flash (used for budget alerting, not billing)
MODEL_PRICING_PER_MILLION = {
    "gemini-1.5-flash": (Decimal("0.075"), Decimal("0.30")),
    "gemini-2.0-flash": (Decimal("0.10"), Decimal("0.40")),
    "builtin-analytics": (Decimal("0"), Decimal("0")),
}


def sanitize_string(value: str) -> str:
    cleaned = QUERY_KEY_PATTERN.sub(r"\1[REDACTED]", value)
    cleaned = GEMINI_KEY_PATTERN.sub("[REDACTED_KEY]", cleaned)
    cleaned = BEARER_PATTERN.sub(r"\1[REDACTED]", cleaned)
    cleaned = PHONE_PATTERN.sub("[REDACTED_PHONE]", cleaned)
    return cleaned


def sanitize_payload(data: Any) -> Any:
    """Recursively scrub secrets, tokens, API keys, and phone numbers."""
    if isinstance(data, dict):
        cleaned = {}
        for k, v in data.items():
            key_lower = str(k).lower()
            if any(sub in key_lower for sub in SECRET_KEY_SUBSTRINGS):
                cleaned[k] = "[REDACTED]"
            else:
                cleaned[k] = sanitize_payload(v)
        return cleaned
    if isinstance(data, list):
        return [sanitize_payload(item) for item in data]
    if isinstance(data, tuple):
        return [sanitize_payload(item) for item in data]
    if isinstance(data, str):
        return sanitize_string(data)
    return data


def estimate_cost_usd(model_name: str, input_tokens: int, output_tokens: int) -> Decimal:
    in_rate, out_rate = MODEL_PRICING_PER_MILLION.get(
        model_name, (Decimal("0.075"), Decimal("0.30"))
    )
    cost = (Decimal(max(0, int(input_tokens))) * in_rate + Decimal(max(0, int(output_tokens))) * out_rate) / Decimal("1000000")
    return cost.quantize(Decimal("0.000001"))


def validate_ai_grounding(ai_result: dict, match_data_json: dict, built_in_analysis: dict):
    """
    Deterministic anti-hallucination validator for AI matchweek reports.
    Checks:
      1. mvp_of_the_week.name is a registered player in all_verified_player_names.
      2. mvp_of_the_week.team matches that player's registered club when available.
      3. daily_reports dates are grounded in match_data_json['daily_groups'].
    Returns:
      (validated_result, grounding_result, grounding_details)
      where grounding_result is 'pass' or 'mismatch_corrected'.
    """
    validated = dict(ai_result)
    mismatches = []

    all_verified = set(match_data_json.get("all_verified_player_names", []))
    verified_by_team = match_data_json.get("verified_players_by_team", {}) or {}
    player_to_teams = {}
    for team_name, roster in verified_by_team.items():
        for pname in roster or []:
            player_to_teams.setdefault(pname, set()).add(team_name)

    # 1. MVP name + team verification
    mvp_obj = validated.get("mvp_of_the_week")
    mvp_name = mvp_obj.get("name", "").strip() if isinstance(mvp_obj, dict) else ""
    mvp_team = mvp_obj.get("team", "").strip() if isinstance(mvp_obj, dict) else ""

    if all_verified and mvp_name not in all_verified:
        mismatches.append({
            "field": "mvp_of_the_week.name",
            "hallucinated": sanitize_string(mvp_name),
            "replaced_with": built_in_analysis["mvp_of_the_week"]["name"],
        })
        validated["mvp_of_the_week"] = built_in_analysis["mvp_of_the_week"]
    elif mvp_name in player_to_teams and mvp_team and mvp_team not in player_to_teams[mvp_name]:
        correct_team = sorted(player_to_teams[mvp_name])[0]
        mismatches.append({
            "field": "mvp_of_the_week.team",
            "hallucinated": sanitize_string(mvp_team),
            "replaced_with": correct_team,
        })
        fixed_mvp = dict(mvp_obj)
        fixed_mvp["team"] = correct_team
        validated["mvp_of_the_week"] = fixed_mvp

    # 2. Daily report dates grounded in compiled matchday groups
    raw_daily_groups = match_data_json.get("daily_groups")
    if isinstance(raw_daily_groups, dict):
        valid_dates = {str(k).strip() for k in raw_daily_groups.keys() if str(k).strip()}
    elif isinstance(raw_daily_groups, list):
        valid_dates = {
            str(g.get("date", "")).strip()
            for g in raw_daily_groups
            if isinstance(g, dict) and g.get("date")
        }
    else:
        valid_dates = set()
    daily_reports = validated.get("daily_reports")
    if valid_dates and isinstance(daily_reports, list):
        filtered_daily = []
        for rep in daily_reports:
            if not isinstance(rep, dict):
                continue
            r_date = str(rep.get("date", "")).strip()
            if r_date and r_date not in valid_dates:
                mismatches.append({
                    "field": "daily_reports.date",
                    "hallucinated": sanitize_string(r_date),
                    "replaced_with": "filtered_unverified_date",
                })
                continue
            filtered_daily.append(rep)
        if not filtered_daily and built_in_analysis.get("daily_reports"):
            validated["daily_reports"] = built_in_analysis["daily_reports"]
        else:
            validated["daily_reports"] = filtered_daily

    # Ensure required string keys exist
    for key in (
        "weekly_headline",
        "weekly_summary",
        "title_race_and_table_movement",
        "disciplinary_and_fair_play_audit",
        "next_week_preview",
    ):
        if not validated.get(key):
            validated[key] = built_in_analysis.get(key, "")

    grounding_result = "mismatch_corrected" if mismatches else "pass"
    grounding_details = {
        "fields_checked": ["mvp_of_the_week.name", "mvp_of_the_week.team", "daily_reports.date"],
        "mismatches_count": len(mismatches),
        "mismatches": mismatches,
    }
    return validated, grounding_result, grounding_details
