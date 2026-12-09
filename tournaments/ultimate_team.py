"""Ultimate Team auto-builder powered by Practice performance analytics.

Computes optimal starting lineups and substitute benches for any age group
(U13, U15, U21, Wazae, or All), tactical formation (11v11, 7v7, 5v5), and
playing mentality (Balanced, Attack-Minded, Defensive, High Press, Possession)
using exact maximum-weight bipartite matching (Hungarian algorithm).
"""

from __future__ import annotations

from datetime import date
from typing import Any

from .practices import (
    AGE_GROUPS,
    METRIC_META,
    build_player_practice_analytics,
    normalize_metric,
)

METRIC_KEYS = (
    "top_speed",
    "endurance",
    "passing_rate",
    "positioning",
    "defensive_ability",
    "tracking",
    "tackling",
    "coachability",
)

# ---------------------------------------------------------------------------
# Tactical Mentalities / Playing Styles
# ---------------------------------------------------------------------------
MENTALITIES: dict[str, dict[str, Any]] = {
    "balanced": {
        "key": "balanced",
        "label": "Balanced",
        "short_label": "Balanced",
        "description": "Even balance between defensive structure, midfield control, and attacking threat.",
        "accent": "#FF9500",
        "multipliers": {
            "top_speed": 1.0,
            "endurance": 1.0,
            "passing_rate": 1.0,
            "positioning": 1.0,
            "defensive_ability": 1.0,
            "tracking": 1.0,
            "tackling": 1.0,
            "coachability": 1.0,
        },
        "line_bias": {"GK": 0.0, "DEF": 0.0, "MID": 0.0, "FWD": 0.0},
    },
    "attacking": {
        "key": "attacking",
        "label": "Attack-Minded",
        "short_label": "Attacking",
        "description": "Prioritizes pace, attacking positioning, and progressive passing across every line.",
        "accent": "#FF453A",
        "multipliers": {
            "top_speed": 1.55,
            "endurance": 1.05,
            "passing_rate": 1.40,
            "positioning": 1.35,
            "defensive_ability": 0.45,
            "tracking": 0.55,
            "tackling": 0.45,
            "coachability": 0.90,
        },
        "line_bias": {"GK": 0.0, "DEF": 0.0, "MID": 0.0, "FWD": 0.0},
    },
    "defensive": {
        "key": "defensive",
        "label": "Defensive / Low Block",
        "short_label": "Defensive",
        "description": "Prioritizes defensive solidity, tackling, runner tracking, compact positioning, and tactical discipline.",
        "accent": "#0A84FF",
        "multipliers": {
            "top_speed": 0.60,
            "endurance": 1.05,
            "passing_rate": 0.70,
            "positioning": 1.25,
            "defensive_ability": 1.75,
            "tracking": 1.55,
            "tackling": 1.75,
            "coachability": 1.25,
        },
        "line_bias": {"GK": 0.0, "DEF": 0.0, "MID": 0.0, "FWD": 0.0},
    },
    "high_press": {
        "key": "high_press",
        "label": "High Press / Gegenpress",
        "short_label": "High Press",
        "description": "Prioritizes relentless stamina, immediate counter-pressing tracking, ball-winning tackling, and recovery sprint speed.",
        "accent": "#30D158",
        "multipliers": {
            "top_speed": 1.40,
            "endurance": 1.65,
            "passing_rate": 0.85,
            "positioning": 1.00,
            "defensive_ability": 1.10,
            "tracking": 1.55,
            "tackling": 1.35,
            "coachability": 1.15,
        },
        "line_bias": {"GK": 0.0, "DEF": 0.0, "MID": 0.0, "FWD": 0.0},
    },
    "possession": {
        "key": "possession",
        "label": "Possession / Control",
        "short_label": "Possession",
        "description": "Prioritizes passing accuracy, intelligent spacing, and coachable ball-playing composure.",
        "accent": "#BF5AF2",
        "multipliers": {
            "top_speed": 0.65,
            "endurance": 1.05,
            "passing_rate": 1.80,
            "positioning": 1.45,
            "defensive_ability": 0.80,
            "tracking": 0.90,
            "tackling": 0.80,
            "coachability": 1.35,
        },
        "line_bias": {"GK": 0.0, "DEF": 0.0, "MID": 0.0, "FWD": 0.0},
    },
}

# ---------------------------------------------------------------------------
# Base Metric Weights by Tactical Role (sum = 1.0 before mentality modulation)
# ---------------------------------------------------------------------------
ROLE_BASE_WEIGHTS: dict[str, dict[str, float]] = {
    "GK": {
        "top_speed": 0.05,
        "endurance": 0.08,
        "passing_rate": 0.16,
        "positioning": 0.27,
        "defensive_ability": 0.21,
        "tracking": 0.07,
        "tackling": 0.05,
        "coachability": 0.11,
    },
    "CB": {
        "top_speed": 0.09,
        "endurance": 0.09,
        "passing_rate": 0.09,
        "positioning": 0.19,
        "defensive_ability": 0.21,
        "tracking": 0.11,
        "tackling": 0.16,
        "coachability": 0.06,
    },
    "LB": {
        "top_speed": 0.16,
        "endurance": 0.16,
        "passing_rate": 0.11,
        "positioning": 0.11,
        "defensive_ability": 0.14,
        "tracking": 0.13,
        "tackling": 0.13,
        "coachability": 0.06,
    },
    "RB": {
        "top_speed": 0.16,
        "endurance": 0.16,
        "passing_rate": 0.11,
        "positioning": 0.11,
        "defensive_ability": 0.14,
        "tracking": 0.13,
        "tackling": 0.13,
        "coachability": 0.06,
    },
    "LWB": {
        "top_speed": 0.19,
        "endurance": 0.20,
        "passing_rate": 0.13,
        "positioning": 0.11,
        "defensive_ability": 0.10,
        "tracking": 0.12,
        "tackling": 0.09,
        "coachability": 0.06,
    },
    "RWB": {
        "top_speed": 0.19,
        "endurance": 0.20,
        "passing_rate": 0.13,
        "positioning": 0.11,
        "defensive_ability": 0.10,
        "tracking": 0.12,
        "tackling": 0.09,
        "coachability": 0.06,
    },
    "CDM": {
        "top_speed": 0.07,
        "endurance": 0.14,
        "passing_rate": 0.15,
        "positioning": 0.16,
        "defensive_ability": 0.17,
        "tracking": 0.12,
        "tackling": 0.13,
        "coachability": 0.06,
    },
    "CM": {
        "top_speed": 0.10,
        "endurance": 0.18,
        "passing_rate": 0.21,
        "positioning": 0.15,
        "defensive_ability": 0.09,
        "tracking": 0.11,
        "tackling": 0.08,
        "coachability": 0.08,
    },
    "CAM": {
        "top_speed": 0.16,
        "endurance": 0.13,
        "passing_rate": 0.26,
        "positioning": 0.21,
        "defensive_ability": 0.04,
        "tracking": 0.07,
        "tackling": 0.04,
        "coachability": 0.09,
    },
    "LM": {
        "top_speed": 0.20,
        "endurance": 0.17,
        "passing_rate": 0.16,
        "positioning": 0.14,
        "defensive_ability": 0.07,
        "tracking": 0.13,
        "tackling": 0.06,
        "coachability": 0.07,
    },
    "RM": {
        "top_speed": 0.20,
        "endurance": 0.17,
        "passing_rate": 0.16,
        "positioning": 0.14,
        "defensive_ability": 0.07,
        "tracking": 0.13,
        "tackling": 0.06,
        "coachability": 0.07,
    },
    "LW": {
        "top_speed": 0.26,
        "endurance": 0.15,
        "passing_rate": 0.17,
        "positioning": 0.18,
        "defensive_ability": 0.04,
        "tracking": 0.09,
        "tackling": 0.04,
        "coachability": 0.07,
    },
    "RW": {
        "top_speed": 0.26,
        "endurance": 0.15,
        "passing_rate": 0.17,
        "positioning": 0.18,
        "defensive_ability": 0.04,
        "tracking": 0.09,
        "tackling": 0.04,
        "coachability": 0.07,
    },
    "ST": {
        "top_speed": 0.25,
        "endurance": 0.13,
        "passing_rate": 0.15,
        "positioning": 0.27,
        "defensive_ability": 0.03,
        "tracking": 0.06,
        "tackling": 0.03,
        "coachability": 0.08,
    },
}

# ---------------------------------------------------------------------------
# Natural Position Affinity Matrix
# ---------------------------------------------------------------------------
POSITION_COMPATIBILITY: dict[str, dict[str, set[str]]] = {
    "GK": {"natural": {"GK"}, "adaptable": set()},
    "CB": {"natural": {"CB"}, "adaptable": {"LB", "RB", "CDM"}},
    "LB": {"natural": {"LB"}, "adaptable": {"RB", "CB", "LW", "LWB"}},
    "RB": {"natural": {"RB"}, "adaptable": {"LB", "CB", "RW", "RWB"}},
    "LWB": {"natural": {"LB", "LWB"}, "adaptable": {"LW", "LM", "RB", "CB"}},
    "RWB": {"natural": {"RB", "RWB"}, "adaptable": {"RW", "RM", "LB", "CB"}},
    "CDM": {"natural": {"CDM"}, "adaptable": {"CM", "CB", "LB", "RB"}},
    "CM": {"natural": {"CM"}, "adaptable": {"CDM", "CAM", "LW", "RW", "LM", "RM"}},
    "CAM": {"natural": {"CM", "CAM"}, "adaptable": {"LW", "RW", "ST", "CDM"}},
    "LM": {"natural": {"LW", "LM"}, "adaptable": {"LB", "CM", "RW", "ST"}},
    "RM": {"natural": {"RW", "RM"}, "adaptable": {"RB", "CM", "LW", "ST"}},
    "LW": {"natural": {"LW"}, "adaptable": {"RW", "ST", "CM", "LB", "LM"}},
    "RW": {"natural": {"RW"}, "adaptable": {"LW", "ST", "CM", "RB", "RM"}},
    "ST": {"natural": {"ST"}, "adaptable": {"LW", "RW", "CAM", "CM"}},
}

# ---------------------------------------------------------------------------
# Formation Presets (11-a-side, 7-a-side, 5-a-side)
# Coordinates: x in [10..90] left->right, y in [14..88] top(attack)->bottom(GK)
# ---------------------------------------------------------------------------
FORMATIONS: dict[str, dict[str, Any]] = {
    # --- 11-a-side ---
    "4-3-3": {
        "key": "4-3-3",
        "label": "4-3-3",
        "name": "4-3-3 (Attacking Trio)",
        "team_size": 11,
        "format": "11v11",
        "description": "Balanced width with a holding anchor and dynamic front three.",
        "slots": [
            {"slot_id": "GK", "role": "GK", "label": "GK", "line": "GK", "x": 50, "y": 89},
            {"slot_id": "LB", "role": "LB", "label": "LB", "line": "DEF", "x": 16, "y": 72},
            {"slot_id": "LCB", "role": "CB", "label": "CB", "line": "DEF", "x": 38, "y": 75},
            {"slot_id": "RCB", "role": "CB", "label": "CB", "line": "DEF", "x": 62, "y": 75},
            {"slot_id": "RB", "role": "RB", "label": "RB", "line": "DEF", "x": 84, "y": 72},
            {"slot_id": "CDM", "role": "CDM", "label": "CDM", "line": "MID", "x": 50, "y": 57},
            {"slot_id": "LCM", "role": "CM", "label": "CM", "line": "MID", "x": 28, "y": 46},
            {"slot_id": "RCM", "role": "CM", "label": "CM", "line": "MID", "x": 72, "y": 46},
            {"slot_id": "LW", "role": "LW", "label": "LW", "line": "FWD", "x": 18, "y": 24},
            {"slot_id": "ST", "role": "ST", "label": "ST", "line": "FWD", "x": 50, "y": 16},
            {"slot_id": "RW", "role": "RW", "label": "RW", "line": "FWD", "x": 82, "y": 24},
        ],
    },
    "4-4-2": {
        "key": "4-4-2",
        "label": "4-4-2",
        "name": "4-4-2 (Classic Twin Strikers)",
        "team_size": 11,
        "format": "11v11",
        "description": "Compact two banks of four with a dual-striker partnership.",
        "slots": [
            {"slot_id": "GK", "role": "GK", "label": "GK", "line": "GK", "x": 50, "y": 89},
            {"slot_id": "LB", "role": "LB", "label": "LB", "line": "DEF", "x": 16, "y": 73},
            {"slot_id": "LCB", "role": "CB", "label": "CB", "line": "DEF", "x": 38, "y": 76},
            {"slot_id": "RCB", "role": "CB", "label": "CB", "line": "DEF", "x": 62, "y": 76},
            {"slot_id": "RB", "role": "RB", "label": "RB", "line": "DEF", "x": 84, "y": 73},
            {"slot_id": "LM", "role": "LM", "label": "LM", "line": "MID", "x": 16, "y": 48},
            {"slot_id": "LCM", "role": "CM", "label": "CM", "line": "MID", "x": 38, "y": 51},
            {"slot_id": "RCM", "role": "CM", "label": "CM", "line": "MID", "x": 62, "y": 51},
            {"slot_id": "RM", "role": "RM", "label": "RM", "line": "MID", "x": 84, "y": 48},
            {"slot_id": "LST", "role": "ST", "label": "ST", "line": "FWD", "x": 36, "y": 20},
            {"slot_id": "RST", "role": "ST", "label": "ST", "line": "FWD", "x": 64, "y": 20},
        ],
    },
    "4-2-3-1": {
        "key": "4-2-3-1",
        "label": "4-2-3-1",
        "name": "4-2-3-1 (Double Pivot)",
        "team_size": 11,
        "format": "11v11",
        "description": "Two holding midfielders shielding the back four with a #10 creator.",
        "slots": [
            {"slot_id": "GK", "role": "GK", "label": "GK", "line": "GK", "x": 50, "y": 89},
            {"slot_id": "LB", "role": "LB", "label": "LB", "line": "DEF", "x": 16, "y": 74},
            {"slot_id": "LCB", "role": "CB", "label": "CB", "line": "DEF", "x": 38, "y": 77},
            {"slot_id": "RCB", "role": "CB", "label": "CB", "line": "DEF", "x": 62, "y": 77},
            {"slot_id": "RB", "role": "RB", "label": "RB", "line": "DEF", "x": 84, "y": 74},
            {"slot_id": "LCDM", "role": "CDM", "label": "CDM", "line": "MID", "x": 36, "y": 58},
            {"slot_id": "RCDM", "role": "CDM", "label": "CDM", "line": "MID", "x": 64, "y": 58},
            {"slot_id": "LW", "role": "LW", "label": "LW", "line": "MID", "x": 18, "y": 38},
            {"slot_id": "CAM", "role": "CAM", "label": "CAM", "line": "MID", "x": 50, "y": 37},
            {"slot_id": "RW", "role": "RW", "label": "RW", "line": "MID", "x": 82, "y": 38},
            {"slot_id": "ST", "role": "ST", "label": "ST", "line": "FWD", "x": 50, "y": 16},
        ],
    },
    "3-5-2": {
        "key": "3-5-2",
        "label": "3-5-2",
        "name": "3-5-2 (Wing-Back Engine)",
        "team_size": 11,
        "format": "11v11",
        "description": "Midfield overload with high-stamina wing-backs and twin strikers.",
        "slots": [
            {"slot_id": "GK", "role": "GK", "label": "GK", "line": "GK", "x": 50, "y": 89},
            {"slot_id": "LCB", "role": "CB", "label": "CB", "line": "DEF", "x": 26, "y": 75},
            {"slot_id": "CCB", "role": "CB", "label": "CB", "line": "DEF", "x": 50, "y": 77},
            {"slot_id": "RCB", "role": "CB", "label": "CB", "line": "DEF", "x": 74, "y": 75},
            {"slot_id": "LWB", "role": "LWB", "label": "LWB", "line": "MID", "x": 14, "y": 52},
            {"slot_id": "CDM", "role": "CDM", "label": "CDM", "line": "MID", "x": 50, "y": 58},
            {"slot_id": "LCM", "role": "CM", "label": "CM", "line": "MID", "x": 34, "y": 44},
            {"slot_id": "RCM", "role": "CM", "label": "CM", "line": "MID", "x": 66, "y": 44},
            {"slot_id": "RWB", "role": "RWB", "label": "RWB", "line": "MID", "x": 86, "y": 52},
            {"slot_id": "LST", "role": "ST", "label": "ST", "line": "FWD", "x": 36, "y": 19},
            {"slot_id": "RST", "role": "ST", "label": "ST", "line": "FWD", "x": 64, "y": 19},
        ],
    },
    "5-3-2": {
        "key": "5-3-2",
        "label": "5-3-2",
        "name": "5-3-2 (Fortress Counter)",
        "team_size": 11,
        "format": "11v11",
        "description": "Ultra-compact five-man backline built for counter-attacking transitions.",
        "slots": [
            {"slot_id": "GK", "role": "GK", "label": "GK", "line": "GK", "x": 50, "y": 89},
            {"slot_id": "LWB", "role": "LWB", "label": "LWB", "line": "DEF", "x": 13, "y": 68},
            {"slot_id": "LCB", "role": "CB", "label": "CB", "line": "DEF", "x": 32, "y": 75},
            {"slot_id": "CCB", "role": "CB", "label": "CB", "line": "DEF", "x": 50, "y": 77},
            {"slot_id": "RCB", "role": "CB", "label": "CB", "line": "DEF", "x": 68, "y": 75},
            {"slot_id": "RWB", "role": "RWB", "label": "RWB", "line": "DEF", "x": 87, "y": 68},
            {"slot_id": "CDM", "role": "CDM", "label": "CDM", "line": "MID", "x": 50, "y": 53},
            {"slot_id": "LCM", "role": "CM", "label": "CM", "line": "MID", "x": 30, "y": 46},
            {"slot_id": "RCM", "role": "CM", "label": "CM", "line": "MID", "x": 70, "y": 46},
            {"slot_id": "LST", "role": "ST", "label": "ST", "line": "FWD", "x": 36, "y": 19},
            {"slot_id": "RST", "role": "ST", "label": "ST", "line": "FWD", "x": 64, "y": 19},
        ],
    },
    "3-4-3": {
        "key": "3-4-3",
        "label": "3-4-3",
        "name": "3-4-3 (Total Attack)",
        "team_size": 11,
        "format": "11v11",
        "description": "High-tempo attacking shape flooding wide areas and half-spaces.",
        "slots": [
            {"slot_id": "GK", "role": "GK", "label": "GK", "line": "GK", "x": 50, "y": 89},
            {"slot_id": "LCB", "role": "CB", "label": "CB", "line": "DEF", "x": 26, "y": 75},
            {"slot_id": "CCB", "role": "CB", "label": "CB", "line": "DEF", "x": 50, "y": 77},
            {"slot_id": "RCB", "role": "CB", "label": "CB", "line": "DEF", "x": 74, "y": 75},
            {"slot_id": "LM", "role": "LM", "label": "LM", "line": "MID", "x": 15, "y": 50},
            {"slot_id": "LCM", "role": "CM", "label": "CM", "line": "MID", "x": 38, "y": 52},
            {"slot_id": "RCM", "role": "CM", "label": "CM", "line": "MID", "x": 62, "y": 52},
            {"slot_id": "RM", "role": "RM", "label": "RM", "line": "MID", "x": 85, "y": 50},
            {"slot_id": "LW", "role": "LW", "label": "LW", "line": "FWD", "x": 19, "y": 24},
            {"slot_id": "ST", "role": "ST", "label": "ST", "line": "FWD", "x": 50, "y": 16},
            {"slot_id": "RW", "role": "RW", "label": "RW", "line": "FWD", "x": 81, "y": 24},
        ],
    },
    # --- 7-a-side (ideal for U13 / youth / small-sided) ---
    "2-3-1": {
        "key": "2-3-1",
        "label": "2-3-1 (7v7)",
        "name": "2-3-1 (7-a-Side Balanced)",
        "team_size": 7,
        "format": "7v7",
        "description": "Classic 7-a-side structure with two defenders, three midfielders, and a striker.",
        "slots": [
            {"slot_id": "GK", "role": "GK", "label": "GK", "line": "GK", "x": 50, "y": 89},
            {"slot_id": "LCB", "role": "CB", "label": "CB", "line": "DEF", "x": 32, "y": 72},
            {"slot_id": "RCB", "role": "CB", "label": "CB", "line": "DEF", "x": 68, "y": 72},
            {"slot_id": "LW", "role": "LW", "label": "LW", "line": "MID", "x": 18, "y": 45},
            {"slot_id": "CM", "role": "CM", "label": "CM", "line": "MID", "x": 50, "y": 48},
            {"slot_id": "RW", "role": "RW", "label": "RW", "line": "MID", "x": 82, "y": 45},
            {"slot_id": "ST", "role": "ST", "label": "ST", "line": "FWD", "x": 50, "y": 19},
        ],
    },
    "3-2-1": {
        "key": "3-2-1",
        "label": "3-2-1 (7v7)",
        "name": "3-2-1 (7-a-Side Solid)",
        "team_size": 7,
        "format": "7v7",
        "description": "Defensive 7-a-side setup with a three-player backline and quick transitions.",
        "slots": [
            {"slot_id": "GK", "role": "GK", "label": "GK", "line": "GK", "x": 50, "y": 89},
            {"slot_id": "LB", "role": "LB", "label": "LB", "line": "DEF", "x": 20, "y": 70},
            {"slot_id": "CB", "role": "CB", "label": "CB", "line": "DEF", "x": 50, "y": 74},
            {"slot_id": "RB", "role": "RB", "label": "RB", "line": "DEF", "x": 80, "y": 70},
            {"slot_id": "LCM", "role": "CM", "label": "CM", "line": "MID", "x": 34, "y": 45},
            {"slot_id": "RCM", "role": "CM", "label": "CM", "line": "MID", "x": 66, "y": 45},
            {"slot_id": "ST", "role": "ST", "label": "ST", "line": "FWD", "x": 50, "y": 18},
        ],
    },
    "2-2-2": {
        "key": "2-2-2",
        "label": "2-2-2 (7v7)",
        "name": "2-2-2 (7-a-Side Attacking)",
        "team_size": 7,
        "format": "7v7",
        "description": "Front-foot 7-a-side shape with twin forwards and box-to-box midfielders.",
        "slots": [
            {"slot_id": "GK", "role": "GK", "label": "GK", "line": "GK", "x": 50, "y": 89},
            {"slot_id": "LCB", "role": "CB", "label": "CB", "line": "DEF", "x": 32, "y": 72},
            {"slot_id": "RCB", "role": "CB", "label": "CB", "line": "DEF", "x": 68, "y": 72},
            {"slot_id": "LCM", "role": "CM", "label": "CM", "line": "MID", "x": 32, "y": 46},
            {"slot_id": "RCM", "role": "CM", "label": "CM", "line": "MID", "x": 68, "y": 46},
            {"slot_id": "LST", "role": "ST", "label": "ST", "line": "FWD", "x": 34, "y": 20},
            {"slot_id": "RST", "role": "ST", "label": "ST", "line": "FWD", "x": 66, "y": 20},
        ],
    },
    # --- 5-a-side ---
    "1-2-1": {
        "key": "1-2-1",
        "label": "1-2-1 (5v5)",
        "name": "1-2-1 (5-a-Side Diamond)",
        "team_size": 5,
        "format": "5v5",
        "description": "Fluid 5-a-side diamond with anchor, two wide engines, and a pivot striker.",
        "slots": [
            {"slot_id": "GK", "role": "GK", "label": "GK", "line": "GK", "x": 50, "y": 88},
            {"slot_id": "CB", "role": "CB", "label": "CB", "line": "DEF", "x": 50, "y": 68},
            {"slot_id": "LW", "role": "LW", "label": "LW", "line": "MID", "x": 22, "y": 44},
            {"slot_id": "RW", "role": "RW", "label": "RW", "line": "MID", "x": 78, "y": 44},
            {"slot_id": "ST", "role": "ST", "label": "ST", "line": "FWD", "x": 50, "y": 20},
        ],
    },
    "2-1-1": {
        "key": "2-1-1",
        "label": "2-1-1 (5v5)",
        "name": "2-1-1 (5-a-Side Defensive)",
        "team_size": 5,
        "format": "5v5",
        "description": "Two deep defenders protecting the box with a central link and lone striker.",
        "slots": [
            {"slot_id": "GK", "role": "GK", "label": "GK", "line": "GK", "x": 50, "y": 88},
            {"slot_id": "LCB", "role": "CB", "label": "CB", "line": "DEF", "x": 32, "y": 69},
            {"slot_id": "RCB", "role": "CB", "label": "CB", "line": "DEF", "x": 68, "y": 69},
            {"slot_id": "CM", "role": "CM", "label": "CM", "line": "MID", "x": 50, "y": 44},
            {"slot_id": "ST", "role": "ST", "label": "ST", "line": "FWD", "x": 50, "y": 20},
        ],
    },
}


def get_effective_role_weights(role: str, mentality_key: str) -> dict[str, float]:
    """Combine a role's base metric weights with the selected mentality's multipliers."""
    base = ROLE_BASE_WEIGHTS.get(role, ROLE_BASE_WEIGHTS["CM"])
    mentality = MENTALITIES.get(mentality_key, MENTALITIES["balanced"])
    mults = mentality["multipliers"]

    raw = {k: base[k] * mults.get(k, 1.0) for k in METRIC_KEYS}
    total = sum(raw.values()) or 1.0
    return {k: raw[k] / total for k in METRIC_KEYS}


def extract_player_metrics(
    analytics: dict[str, Any],
    rating_basis: str = "latest",
) -> tuple[dict[str, float], bool]:
    """Return normalized (0-100) metric dict for a player and whether they are practice-assessed."""
    latest = analytics.get("latest")
    averages = analytics.get("averages") or {}
    if not latest:
        # Unassessed player fallback baseline (45.0 across metrics so assessed players rank above)
        return ({k: 45.0 for k in METRIC_KEYS}, False)

    norm: dict[str, float] = {}
    for k in METRIC_KEYS:
        lat_v = normalize_metric(k, latest.get(k, 0.0))
        avg_v = normalize_metric(k, averages.get(k, latest.get(k, 0.0)))
        if rating_basis == "average":
            norm[k] = avg_v
        elif rating_basis == "form_weighted":
            norm[k] = round(0.65 * lat_v + 0.35 * avg_v, 1)
        else:
            norm[k] = lat_v
    return (norm, True)


def position_affinity(
    player_pos: str,
    slot_role: str,
    preferred_positions: list[str] | None = None,
    active_foot: str = "right",
    slot_id: str = "",
    mentality_key: str = "balanced",
) -> tuple[float, str]:
    """Return (bonus_or_penalty, fit_type) prioritizing dashboard preferred_positions,
    primary position, adaptability, and preferred foot alignment."""
    pos = (player_pos or "").strip().upper()
    role = (slot_role or "").strip().upper()
    prefs = [str(p).strip().upper() for p in (preferred_positions or []) if str(p).strip()]
    foot = (active_foot or "right").strip().lower()
    sid = (slot_id or role).strip().upper()

    compat = POSITION_COMPATIBILITY.get(role, {"natural": {role}, "adaptable": set()})

    # Subtle foot-alignment bonus for flank/sided roles
    foot_bonus = 0.0
    left_sided = sid in ("LB", "LWB", "LM", "LCB")
    right_sided = sid in ("RB", "RWB", "RM", "RCB")
    if foot == "both":
        foot_bonus = 1.5
    elif left_sided:
        foot_bonus = 2.0 if foot == "left" else 0.0
    elif right_sided:
        foot_bonus = 2.0 if foot == "right" else 0.0
    elif sid == "LW":
        # Inverted right-footed winger in attacking, touchline left-footer otherwise
        if mentality_key == "attacking":
            foot_bonus = 1.5 if foot == "right" else 0.5
        else:
            foot_bonus = 1.5 if foot == "left" else 0.5
    elif sid == "RW":
        if mentality_key == "attacking":
            foot_bonus = 1.5 if foot == "left" else 0.5
        else:
            foot_bonus = 1.5 if foot == "right" else 0.5

    # 1. Dashboard preferred positions match (highest priority)
    if prefs:
        if any(p in compat["natural"] for p in prefs):
            return (15.0 + foot_bonus, "preferred")
        if pos and pos in compat["natural"]:
            return (12.0 + foot_bonus, "natural")
        if any(p in compat["adaptable"] for p in prefs) or (pos and pos in compat["adaptable"]):
            return (6.5 + foot_bonus, "adaptable")
        # Goalkeeper vs outfield cross-assignment
        if role == "GK" or (set(prefs) == {"GK"} and not pos) or (pos == "GK" and "GK" in prefs and len(prefs) == 1):
            return (-30.0, "out_of_position")
        return (-4.0, "out_of_position")

    # 2. Fallback to primary assigned position when player hasn't checked dashboard preferences
    if not pos:
        return (-12.0 if role == "GK" else foot_bonus, "unassigned")

    if pos in compat["natural"]:
        return (12.0 + foot_bonus, "natural")
    if pos in compat["adaptable"]:
        return (6.0 + foot_bonus, "adaptable")

    if role == "GK" or pos == "GK":
        return (-28.0, "out_of_position")

    return (-3.5, "out_of_position")


def score_player_for_slot(
    analytics: dict[str, Any],
    slot_role: str,
    mentality_key: str,
    rating_basis: str = "latest",
    slot_id: str = "",
) -> dict[str, Any]:
    """Score a player's suitability for a given formation slot and mentality."""
    norm_metrics, is_assessed = extract_player_metrics(analytics, rating_basis=rating_basis)
    weights = get_effective_role_weights(slot_role, mentality_key)

    metric_score = sum(norm_metrics[k] * weights[k] for k in METRIC_KEYS)
    affinity_bonus, fit_type = position_affinity(
        analytics.get("position", ""),
        slot_role,
        preferred_positions=analytics.get("preferred_positions"),
        active_foot=analytics.get("active_foot", "right"),
        slot_id=slot_id or slot_role,
        mentality_key=mentality_key,
    )

    # Assessed players get a clear priority lift over unassessed fallbacks
    assessed_bonus = 8.0 if is_assessed else -15.0

    # Raw assignment objective (used by Hungarian solver)
    objective_score = metric_score + affinity_bonus + assessed_bonus

    # User-facing 0-99 display rating for this slot
    display_fit_adj = (
        5.0 if fit_type == "preferred" else
        4.0 if fit_type == "natural" else
        1.0 if fit_type == "adaptable" else
        -6.0 if fit_type == "out_of_position" else
        0.0
    )
    slot_rating = round(min(99.0, max(30.0, metric_score + display_fit_adj)), 1)

    # Top 3 contributing metrics for explainability
    contributions = sorted(
        (
            {
                "metric": k,
                "label": METRIC_META[k]["label"],
                "normalized": round(norm_metrics[k], 1),
                "weight_pct": round(weights[k] * 100.0, 1),
                "contribution": round(norm_metrics[k] * weights[k], 1),
            }
            for k in METRIC_KEYS
        ),
        key=lambda x: x["contribution"],
        reverse=True,
    )

    return {
        "objective_score": round(objective_score, 3),
        "metric_score": round(metric_score, 1),
        "slot_rating": slot_rating,
        "fit_type": fit_type,
        "is_assessed": is_assessed,
        "normalized_metrics": norm_metrics,
        "top_factors": contributions[:3],
    }


def _hungarian_max_assignment(score_matrix: list[list[float]]) -> list[int]:
    """Exact maximum-weight assignment for n_rows <= n_cols using the Hungarian algorithm.

    Returns a list `col_for_row` of length n_rows where `col_for_row[i]` is the
    assigned column index for row `i` (or -1 if n_cols == 0).
    """
    n_rows = len(score_matrix)
    if n_rows == 0:
        return []
    n_cols = len(score_matrix[0])
    if n_cols == 0:
        return [-1] * n_rows

    # Pad if n_rows > n_cols (fewer players than formation slots)
    transposed = False
    if n_rows > n_cols:
        score_matrix = [[score_matrix[r][c] for r in range(n_rows)] for c in range(n_cols)]
        n_rows, n_cols = n_cols, n_rows
        transposed = True

    max_val = max(max(row) for row in score_matrix)
    # Convert maximization to non-negative minimization cost matrix (1-indexed for standard potential algorithm)
    cost = [[0.0] * (n_cols + 1)]
    for r in range(n_rows):
        cost.append([0.0] + [max_val - score_matrix[r][c] for c in range(n_cols)])

    u = [0.0] * (n_rows + 1)
    v = [0.0] * (n_cols + 1)
    p = [0] * (n_cols + 1)
    way = [0] * (n_cols + 1)

    for i in range(1, n_rows + 1):
        p[0] = i
        j0 = 0
        minv = [float("inf")] * (n_cols + 1)
        used = [False] * (n_cols + 1)
        while True:
            used[j0] = True
            i0 = p[j0]
            delta = float("inf")
            j1 = 0
            for j in range(1, n_cols + 1):
                if not used[j]:
                    cur = cost[i0][j] - u[i0] - v[j]
                    if cur < minv[j]:
                        minv[j] = cur
                        way[j] = j0
                    if minv[j] < delta:
                        delta = minv[j]
                        j1 = j
            for j in range(n_cols + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while True:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
            if j0 == 0:
                break

    assignment = [-1] * n_rows
    for j in range(1, n_cols + 1):
        if p[j] > 0:
            assignment[p[j] - 1] = j - 1

    if not transposed:
        return assignment

    # Undo transpose: map original row -> original col
    orig_rows = n_cols
    res = [-1] * orig_rows
    for col_idx, row_idx in enumerate(assignment):
        if 0 <= row_idx < orig_rows:
            res[row_idx] = col_idx
    return res


def _build_lineup_for_formation(
    candidates: list[dict[str, Any]],
    formation: dict[str, Any],
    mentality_key: str,
    rating_basis: str,
    locked_slots: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Solve optimal lineup for a specific formation, mentality, and candidate pool."""
    slots = formation["slots"]
    locked_slots = locked_slots or {}

    candidate_by_pk = {c["player_pk"]: c for c in candidates}

    # Resolve valid locked slots first
    used_pks: set[int] = set()
    assigned_by_slot: dict[str, dict[str, Any]] = {}
    unlocked_slot_indices: list[int] = []

    for idx, slot in enumerate(slots):
        sid = slot["slot_id"]
        locked_pk = locked_slots.get(sid)
        if locked_pk and locked_pk in candidate_by_pk and locked_pk not in used_pks:
            assigned_by_slot[sid] = candidate_by_pk[locked_pk]
            used_pks.add(locked_pk)
        else:
            unlocked_slot_indices.append(idx)

    remaining_candidates = [c for c in candidates if c["player_pk"] not in used_pks]

    # Precompute full score table for unlocked slots x remaining candidates
    if unlocked_slot_indices and remaining_candidates:
        matrix: list[list[float]] = []
        for s_idx in unlocked_slot_indices:
            slot_obj = slots[s_idx]
            role = slot_obj["role"]
            sid = slot_obj["slot_id"]
            row = [
                score_player_for_slot(c, role, mentality_key, rating_basis, slot_id=sid)["objective_score"]
                for c in remaining_candidates
            ]
            matrix.append(row)

        chosen_cols = _hungarian_max_assignment(matrix)
        for row_i, col_j in enumerate(chosen_cols):
            if 0 <= col_j < len(remaining_candidates):
                sid = slots[unlocked_slot_indices[row_i]]["slot_id"]
                chosen_player = remaining_candidates[col_j]
                assigned_by_slot[sid] = chosen_player
                used_pks.add(chosen_player["player_pk"])

    # Build detailed starter objects + runner-up alternatives per slot
    starters: list[dict[str, Any]] = []
    for slot in slots:
        sid = slot["slot_id"]
        role = slot["role"]
        player = assigned_by_slot.get(sid)
        is_locked = sid in locked_slots and player is not None and player["player_pk"] == locked_slots.get(sid)

        # Rank top alternatives for this slot (excluding the currently assigned starter)
        alt_scored = []
        for c in candidates:
            if player and c["player_pk"] == player["player_pk"]:
                continue
            sc = score_player_for_slot(c, role, mentality_key, rating_basis, slot_id=sid)
            alt_scored.append((sc["objective_score"], c, sc))
        alt_scored.sort(key=lambda x: x[0], reverse=True)

        alternatives = [
            {
                "player_pk": c["player_pk"],
                "player_id": c["player_id"],
                "name": c["name"],
                "position": c["position"],
                "preferred_positions": c.get("preferred_positions") or [],
                "active_foot": c.get("active_foot") or "right",
                "jersey_number": c["jersey_number"],
                "team_name": c["team_name"],
                "age_group": c["age_group"],
                "age_group_label": c["age_group_label"],
                "slot_rating": sc["slot_rating"],
                "fit_type": sc["fit_type"],
                "is_assessed": sc["is_assessed"],
                "is_starting_elsewhere": c["player_pk"] in used_pks,
            }
            for _, c, sc in alt_scored[:4]
        ]

        if player:
            sc = score_player_for_slot(player, role, mentality_key, rating_basis, slot_id=sid)
            starters.append(
                {
                    "slot_id": sid,
                    "role": role,
                    "slot_label": slot["label"],
                    "line": slot["line"],
                    "x": slot["x"],
                    "y": slot["y"],
                    "is_locked": is_locked,
                    "player": {
                        "player_pk": player["player_pk"],
                        "player_id": player["player_id"],
                        "name": player["name"],
                        "position": player["position"],
                        "preferred_positions": player.get("preferred_positions") or [],
                        "active_foot": player.get("active_foot") or "right",
                        "jersey_number": player["jersey_number"],
                        "team_id": player["team_id"],
                        "team_name": player["team_name"],
                        "age": player["age"],
                        "age_group": player["age_group"],
                        "age_group_label": player["age_group_label"],
                        "sessions_count": player["sessions_count"],
                        "overall_score": player["overall_score"],
                        "performance_tier": player["performance_tier"],
                        "trend": player["trend"],
                        "latest": player["latest"],
                        "averages": player["averages"],
                    },
                    "slot_rating": sc["slot_rating"],
                    "metric_score": sc["metric_score"],
                    "fit_type": sc["fit_type"],
                    "is_assessed": sc["is_assessed"],
                    "normalized_metrics": sc["normalized_metrics"],
                    "top_factors": sc["top_factors"],
                    "alternatives": alternatives,
                }
            )
        else:
            starters.append(
                {
                    "slot_id": sid,
                    "role": role,
                    "slot_label": slot["label"],
                    "line": slot["line"],
                    "x": slot["x"],
                    "y": slot["y"],
                    "is_locked": False,
                    "player": None,
                    "slot_rating": 0.0,
                    "metric_score": 0.0,
                    "fit_type": "empty",
                    "is_assessed": False,
                    "normalized_metrics": {},
                    "top_factors": [],
                    "alternatives": alternatives,
                }
            )

    # Build a balanced positional substitutes bench (cover GK, DEF, MID, FWD + impact subs)
    bench_limit = 7 if formation["team_size"] >= 11 else (5 if formation["team_size"] >= 7 else 3)
    bench_pool = [c for c in candidates if c["player_pk"] not in used_pks]

    # Evaluate every non-starter across every slot in the formation
    bench_profiles = []
    for c in bench_pool:
        slot_evals = []
        for s in slots:
            sc = score_player_for_slot(c, s["role"], mentality_key, rating_basis, slot_id=s["slot_id"])
            slot_evals.append((sc["objective_score"], s, sc))
        slot_evals.sort(key=lambda x: x[0], reverse=True)
        best_obj, best_slot, best_sc = slot_evals[0]

        # Best score per tactical line
        line_best: dict[str, tuple[float, dict[str, Any], dict[str, Any]]] = {}
        for obj, s, sc in slot_evals:
            ln = s["line"]
            if ln not in line_best or obj > line_best[ln][0]:
                line_best[ln] = (obj, s, sc)

        # Coverable starting slots (natural/preferred/adaptable or top 2 best)
        cover_slots = [
            s["slot_id"]
            for _, s, sc in slot_evals
            if sc["fit_type"] in ("preferred", "natural", "adaptable")
        ][:3]
        if not cover_slots:
            cover_slots = [best_slot["slot_id"]]

        bench_profiles.append(
            {
                "player": c,
                "best_obj": best_obj,
                "best_slot": best_slot,
                "best_sc": best_sc,
                "line_best": line_best,
                "cover_slots": cover_slots,
            }
        )

    selected_bench: list[dict[str, Any]] = []
    picked_bench_pks: set[int] = set()

    def _pick_line_sub(line_key: str, category_label: str, require_fit: bool = False) -> None:
        if len(selected_bench) >= bench_limit:
            return
        elig = []
        for bp in bench_profiles:
            if bp["player"]["player_pk"] in picked_bench_pks:
                continue
            if line_key not in bp["line_best"]:
                continue
            obj, s, sc = bp["line_best"][line_key]
            if require_fit and sc["fit_type"] not in ("preferred", "natural"):
                continue
            elig.append((obj, bp, s, sc))
        if not elig:
            return
        elig.sort(key=lambda x: x[0], reverse=True)
        _, bp, s, sc = elig[0]
        picked_bench_pks.add(bp["player"]["player_pk"])
        selected_bench.append(
            _format_bench_entry(bp["player"], s, sc, category_label, bp["cover_slots"])
        )

    def _format_bench_entry(c, slot_obj, sc, sub_category, cover_slots):
        return {
            "player_pk": c["player_pk"],
            "player_id": c["player_id"],
            "name": c["name"],
            "position": c["position"],
            "preferred_positions": c.get("preferred_positions") or [],
            "active_foot": c.get("active_foot") or "right",
            "jersey_number": c["jersey_number"],
            "team_name": c["team_name"],
            "age": c["age"],
            "age_group": c["age_group"],
            "age_group_label": c["age_group_label"],
            "sessions_count": c["sessions_count"],
            "overall_score": c["overall_score"],
            "performance_tier": c["performance_tier"],
            "sub_category": sub_category,
            "best_slot_id": slot_obj["slot_id"],
            "best_role": slot_obj["role"],
            "line": slot_obj["line"],
            "can_cover_slots": cover_slots,
            "slot_rating": sc["slot_rating"],
            "fit_type": sc["fit_type"],
            "is_assessed": sc["is_assessed"],
            "top_factors": sc["top_factors"][:2],
        }

    # 1. Reserve GK (only if a genuine/preferred GK is available on the bench)
    _pick_line_sub("GK", "GK Cover", require_fit=True)
    # 2. One defensive, one midfield, one attacking cover
    _pick_line_sub("DEF", "Defender Sub", require_fit=False)
    _pick_line_sub("MID", "Midfield Sub", require_fit=False)
    _pick_line_sub("FWD", "Attacking Sub", require_fit=False)

    # 3. Fill remaining bench slots with highest-rated impact/versatile players
    remaining_bench = [
        bp for bp in bench_profiles if bp["player"]["player_pk"] not in picked_bench_pks
    ]
    remaining_bench.sort(key=lambda bp: bp["best_obj"], reverse=True)
    for bp in remaining_bench:
        if len(selected_bench) >= bench_limit:
            break
        picked_bench_pks.add(bp["player"]["player_pk"])
        selected_bench.append(
            _format_bench_entry(
                bp["player"], bp["best_slot"], bp["best_sc"], "Impact Sub", bp["cover_slots"]
            )
        )

    bench = selected_bench

    # Compute aggregate team ratings
    filled = [s for s in starters if s["player"] is not None]

    def _avg(vals: list[float]) -> float:
        return round(sum(vals) / len(vals), 1) if vals else 0.0

    overall_rating = _avg([s["slot_rating"] for s in filled])
    attack_rating = _avg([s["slot_rating"] for s in filled if s["line"] == "FWD"] or [s["slot_rating"] for s in filled if s["line"] == "MID"])
    midfield_rating = _avg([s["slot_rating"] for s in filled if s["line"] == "MID"])
    defense_rating = _avg([s["slot_rating"] for s in filled if s["line"] in ("DEF", "GK")])

    pace_rating = _avg([s["normalized_metrics"]["top_speed"] for s in filled if s["normalized_metrics"]])
    stamina_rating = _avg([s["normalized_metrics"]["endurance"] for s in filled if s["normalized_metrics"]])
    passing_rating = _avg([s["normalized_metrics"]["passing_rate"] for s in filled if s["normalized_metrics"]])
    defending_rating = _avg([s["normalized_metrics"]["defensive_ability"] for s in filled if s["normalized_metrics"]])
    tracking_rating = _avg([s["normalized_metrics"]["tracking"] for s in filled if s["normalized_metrics"]])

    # Chemistry: positional harmony + coachability
    fit_points = []
    for s in filled:
        if s["fit_type"] in ("preferred", "natural"):
            fit_points.append(100.0)
        elif s["fit_type"] == "adaptable":
            fit_points.append(84.0)
        elif s["fit_type"] == "unassigned":
            fit_points.append(72.0)
        else:
            fit_points.append(50.0)
    avg_coachability = _avg([s["normalized_metrics"]["coachability"] for s in filled if s["normalized_metrics"]])
    chemistry = round(0.65 * _avg(fit_points) + 0.35 * avg_coachability, 1) if filled else 0.0

    assessed_starters = sum(1 for s in filled if s["is_assessed"])
    natural_fits = sum(1 for s in filled if s["fit_type"] in ("preferred", "natural"))
    preferred_fits = sum(1 for s in filled if s["fit_type"] == "preferred")

    team_ratings = {
        "overall": overall_rating,
        "attack": attack_rating,
        "midfield": midfield_rating,
        "defense": defense_rating,
        "pace": pace_rating,
        "stamina": stamina_rating,
        "passing": passing_rating,
        "defending": defending_rating,
        "tracking": tracking_rating,
        "chemistry": chemistry,
        "filled_slots": len(filled),
        "total_slots": len(slots),
        "assessed_starters": assessed_starters,
        "natural_fits": natural_fits,
        "preferred_fits": preferred_fits,
        "bench_count": len(bench),
    }

    return {
        "starters": starters,
        "bench": bench,
        "team_ratings": team_ratings,
        "starter_pks": {s["player"]["player_pk"] for s in filled},
    }


def build_ultimate_team(
    players_analytics: list[dict[str, Any]],
    *,
    age_group: str = "all",
    formation_key: str = "4-3-3",
    mentality_key: str = "balanced",
    rating_basis: str = "latest",
    include_unassessed: bool = True,
    excluded_pks: set[int] | None = None,
    locked_slots: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Build the complete Ultimate Team response payload from player practice analytics."""
    excluded_pks = excluded_pks or set()
    locked_slots = locked_slots or {}

    if formation_key not in FORMATIONS:
        formation_key = "4-3-3"
    if mentality_key not in MENTALITIES:
        mentality_key = "balanced"
    if rating_basis not in ("latest", "average", "form_weighted"):
        rating_basis = "latest"

    # Compute age group counts before filtering
    age_group_counts = {"all": len(players_analytics), "u13": 0, "u15": 0, "u21": 0, "wazae": 0, "unassigned": 0}
    age_group_assessed_counts = {"all": 0, "u13": 0, "u15": 0, "u21": 0, "wazae": 0, "unassigned": 0}
    for p in players_analytics:
        g = p.get("age_group", "unassigned")
        if g in age_group_counts:
            age_group_counts[g] += 1
            if p.get("sessions_count", 0) > 0:
                age_group_assessed_counts[g] += 1
        if p.get("sessions_count", 0) > 0:
            age_group_assessed_counts["all"] += 1

    # Filter pool by age_group
    pool = players_analytics
    if age_group and age_group != "all":
        pool = [p for p in pool if p.get("age_group") == age_group]

    total_in_group = len(pool)
    assessed_in_group = sum(1 for p in pool if p.get("sessions_count", 0) > 0)

    # Apply exclusions and optional assessed-only filter
    candidates = [p for p in pool if p["player_pk"] not in excluded_pks]
    if not include_unassessed:
        candidates = [p for p in candidates if p.get("sessions_count", 0) > 0]

    formation = FORMATIONS[formation_key]
    mentality = MENTALITIES[mentality_key]

    result = _build_lineup_for_formation(
        candidates,
        formation,
        mentality_key,
        rating_basis,
        locked_slots=locked_slots,
    )

    # Compare all formations of the same team_size to recommend the best tactical shape
    same_size_formations = [
        f for f in FORMATIONS.values() if f["team_size"] == formation["team_size"]
    ]
    formation_comparison = []
    for f in same_size_formations:
        if f["key"] == formation_key:
            f_res = result
        else:
            f_res = _build_lineup_for_formation(candidates, f, mentality_key, rating_basis)
        formation_comparison.append(
            {
                "key": f["key"],
                "label": f["label"],
                "name": f["name"],
                "format": f["format"],
                "team_size": f["team_size"],
                "overall": f_res["team_ratings"]["overall"],
                "chemistry": f_res["team_ratings"]["chemistry"],
                "attack": f_res["team_ratings"]["attack"],
                "defense": f_res["team_ratings"]["defense"],
            }
        )
    formation_comparison.sort(key=lambda x: (x["overall"], x["chemistry"]), reverse=True)
    recommended_formation_key = formation_comparison[0]["key"] if formation_comparison else formation_key

    # Compare mentalities on the selected formation to show how many starters shift
    current_starter_pks = result["starter_pks"]
    mentality_comparison = []
    for m_key, m_meta in MENTALITIES.items():
        if m_key == mentality_key:
            m_res = result
        else:
            m_res = _build_lineup_for_formation(candidates, formation, m_key, rating_basis)
        changed = len(current_starter_pks.symmetric_difference(m_res["starter_pks"])) // 2
        mentality_comparison.append(
            {
                "key": m_key,
                "label": m_meta["label"],
                "short_label": m_meta["short_label"],
                "accent": m_meta["accent"],
                "overall": m_res["team_ratings"]["overall"],
                "attack": m_res["team_ratings"]["attack"],
                "defense": m_res["team_ratings"]["defense"],
                "player_changes_vs_current": changed,
            }
        )

    # Generate coaching insights
    ratings = result["team_ratings"]
    insights: list[dict[str, str]] = []
    if ratings["filled_slots"] < ratings["total_slots"]:
        shortfall = ratings["total_slots"] - ratings["filled_slots"]
        insights.append(
            {
                "type": "warning",
                "title": f"Squad Shortfall ({shortfall} unfilled slot{'s' if shortfall != 1 else ''})",
                "detail": "Try switching to a 7-a-side or 5-a-side formation, enabling unassessed players, or assigning dates of birth in Practices.",
            }
        )
    if ratings["filled_slots"] > 0 and ratings["assessed_starters"] < ratings["filled_slots"]:
        unassessed_used = ratings["filled_slots"] - ratings["assessed_starters"]
        insights.append(
            {
                "type": "info",
                "title": f"{unassessed_used} starter{'s' if unassessed_used != 1 else ''} using baseline estimates",
                "detail": "Record practice measurements for these players in the Practices Lab to sharpen lineup selection.",
            }
        )
    if recommended_formation_key != formation_key and formation_comparison:
        best_f = formation_comparison[0]
        if best_f["overall"] > ratings["overall"] + 0.4:
            insights.append(
                {
                    "type": "tip",
                    "title": f"{best_f['label']} scores higher ({best_f['overall']} OVR)",
                    "detail": f"Your current squad profile fits {best_f['name']} better under {mentality['label']} tactics.",
                }
            )
    if ratings["filled_slots"] > 0:
        # Highlight strongest team attribute
        attr_pairs = [
            ("Pace", ratings["pace"]),
            ("Stamina", ratings["stamina"]),
            ("Passing", ratings["passing"]),
            ("Defending", ratings["defending"]),
            ("Tracking", ratings["tracking"]),
        ]
        attr_pairs.sort(key=lambda x: x[1], reverse=True)
        top_attr, top_val = attr_pairs[0]
        low_attr, low_val = attr_pairs[-1]
        insights.append(
            {
                "type": "strength",
                "title": f"Standout Identity: {top_attr} ({top_val})",
                "detail": f"Strongest collective attribute in this {formation['label']} ({mentality['short_label']}) XI. Focus training on {low_attr} ({low_val}) to raise the ceiling.",
            }
        )

    excluded_players_meta = [
        {
            "player_pk": p["player_pk"],
            "name": p["name"],
            "position": p["position"],
            "team_name": p["team_name"],
        }
        for p in pool
        if p["player_pk"] in excluded_pks
    ]

    return {
        "status": "success",
        "config": {
            "age_group": age_group,
            "formation": formation_key,
            "mentality": mentality_key,
            "rating_basis": rating_basis,
            "include_unassessed": include_unassessed,
        },
        "formation_meta": {
            "key": formation["key"],
            "label": formation["label"],
            "name": formation["name"],
            "format": formation["format"],
            "team_size": formation["team_size"],
            "description": formation["description"],
        },
        "mentality_meta": {
            "key": mentality["key"],
            "label": mentality["label"],
            "short_label": mentality["short_label"],
            "description": mentality["description"],
            "accent": mentality["accent"],
        },
        "age_groups": AGE_GROUPS,
        "age_group_counts": age_group_counts,
        "age_group_assessed_counts": age_group_assessed_counts,
        "available_formations": [
            {
                "key": f["key"],
                "label": f["label"],
                "name": f["name"],
                "format": f["format"],
                "team_size": f["team_size"],
                "description": f["description"],
            }
            for f in FORMATIONS.values()
        ],
        "available_mentalities": [
            {
                "key": m["key"],
                "label": m["label"],
                "short_label": m["short_label"],
                "description": m["description"],
                "accent": m["accent"],
            }
            for m in MENTALITIES.values()
        ],
        "pool_summary": {
            "total_in_group": total_in_group,
            "assessed_in_group": assessed_in_group,
            "eligible_candidates": len(candidates),
            "excluded_count": len(excluded_players_meta),
        },
        "excluded_players": excluded_players_meta,
        "team_ratings": result["team_ratings"],
        "starters": result["starters"],
        "bench": result["bench"],
        "recommended_formation": recommended_formation_key,
        "formation_comparison": formation_comparison,
        "mentality_comparison": mentality_comparison,
        "insights": insights,
    }


def build_ultimate_team_for_queryset(
    players_qs,
    measurements_by_player: dict[int, list[Any]],
    *,
    age_group: str = "all",
    formation_key: str = "4-3-3",
    mentality_key: str = "balanced",
    rating_basis: str = "latest",
    include_unassessed: bool = True,
    excluded_pks: set[int] | None = None,
    locked_slots: dict[str, int] | None = None,
    reference_date: date | None = None,
) -> dict[str, Any]:
    """Convenience helper turning a Django Player queryset + measurements map into an Ultimate Team payload."""
    analytics = [
        build_player_practice_analytics(
            p,
            measurements_by_player.get(p.id, []),
            reference_date=reference_date,
        )
        for p in players_qs
    ]
    return build_ultimate_team(
        analytics,
        age_group=age_group,
        formation_key=formation_key,
        mentality_key=mentality_key,
        rating_basis=rating_basis,
        include_unassessed=include_unassessed,
        excluded_pks=excluded_pks,
        locked_slots=locked_slots,
    )
