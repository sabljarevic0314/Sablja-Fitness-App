"""Energy targets, day ratings and weight trend. Pure functions - no DB or UI imports."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

KCAL_PER_KG_FAT = 7700  # standard approximation for 1 kg of body-weight change

ACTIVITY_LEVELS: list[tuple[float, str]] = [
    (1.2, "Sedentary (desk job, little exercise)"),
    (1.375, "Light (exercise 1-3 days/week)"),
    (1.55, "Moderate (exercise 3-5 days/week)"),
    (1.725, "Very active (hard exercise 6-7 days/week)"),
    (1.9, "Extra active (physical job + training)"),
]

MIN_KCAL = {"female": 1200, "male": 1500}  # common safety floors for unsupervised diets
MAX_RATE_KG_PER_WEEK = 1.0


@dataclass
class Targets:
    bmr: float
    tdee: float
    kcal: float
    protein_g: float
    carbs_g: float
    fat_g: float
    water_ml: int
    floored: bool  # True if the target was raised to the safety minimum


def bmr_mifflin(sex: str, weight_kg: float, height_cm: float, age: float) -> float:
    """Mifflin-St Jeor resting energy expenditure (kcal/day)."""
    base = 10 * weight_kg + 6.25 * height_cm - 5 * age
    return base + 5 if sex == "male" else base - 161


def compute_targets(s: dict[str, str]) -> Targets:
    sex = s.get("sex", "male")
    weight = float(s.get("weight_kg") or 80)
    bmr = bmr_mifflin(sex, weight, float(s.get("height_cm") or 180), float(s.get("age") or 30))
    tdee = bmr * float(s.get("activity") or 1.375)

    rate = max(-MAX_RATE_KG_PER_WEEK, min(MAX_RATE_KG_PER_WEEK, float(s.get("rate_kg_per_week") or 0)))
    kcal = tdee + rate * KCAL_PER_KG_FAT / 7

    floored = False
    override = (s.get("calorie_target_override") or "").strip()
    if override:
        kcal = float(override)
    elif kcal < MIN_KCAL.get(sex, 1200):
        kcal, floored = MIN_KCAL.get(sex, 1200), True

    p, c, f = (float(s.get(k) or 0) for k in ("protein_pct", "carbs_pct", "fat_pct"))
    total = (p + c + f) or 100
    return Targets(
        bmr=bmr,
        tdee=tdee,
        kcal=round(kcal),
        protein_g=round(kcal * p / total / 4),
        carbs_g=round(kcal * c / total / 4),
        fat_g=round(kcal * f / total / 9),
        water_ml=int(float(s.get("water_goal_ml") or 2500)),
        floored=floored,
    )


# ---- day rating ---------------------------------------------------------------------------
# Diverging categories (see CLAUDE.md "Calendar colours"). Order matters for streaks: GOOD_DAYS.
DAY_CATEGORIES = {
    "on": "On target (within 10%)",
    "over": "Over (10-20%)",
    "very_over": "Well over (>20%)",
    "under": "Under (10-30%)",
    "very_under": "Far under (>30%) - eating too little?",
    "none": "Not logged",
    "today": "Today - in progress",
    "future": "",
}
GOOD_DAYS = {"on"}
CLOSE_DAYS = {"on", "over", "under"}  # count towards streaks


def classify_day(kcal_eaten: float, kcal_target: float | None, entries: int, day: date,
                 today: date | None = None) -> str:
    today = today or date.today()
    if day > today:
        return "future"
    if day == today:
        return "today"
    if entries == 0 or not kcal_target:
        return "none"
    diff = (kcal_eaten - kcal_target) / kcal_target
    if abs(diff) <= 0.10:
        return "on"
    if diff > 0:
        return "over" if diff <= 0.20 else "very_over"
    return "under" if diff >= -0.30 else "very_under"


def day_score(kcal_eaten: float, kcal_target: float, entries: int, water_ml: int, water_goal: int,
              weighed: bool) -> int:
    """0-100: calories 70 pts (linear falloff to 0 at 30% off), water 20 pts, weigh-in 10 pts."""
    if entries == 0:
        return 0
    diff = abs(kcal_eaten - kcal_target) / kcal_target if kcal_target else 1
    cal = max(0.0, 1 - diff / 0.30) * 70
    water = min(1.0, water_ml / water_goal) * 20 if water_goal else 0
    return round(cal + water + (10 if weighed else 0))


# ---- lifestyle -> activity factor ---------------------------------------------------------
JOB_TYPES = [("desk", "Mostly sitting (office, studying, driving)"),
             ("mixed", "Mixed (teacher, retail, on my feet part of the day)"),
             ("physical", "Physical work (construction, nursing, warehouse)")]
_JOB_BASE = {"desk": 1.2, "mixed": 1.35, "physical": 1.5}


def activity_from_lifestyle(job: str, training_days: float, steps: float) -> float:
    """Map lifestyle answers to the nearest standard activity factor (see ACTIVITY_LEVELS)."""
    raw = _JOB_BASE.get(job, 1.2) + 0.035 * max(0, min(7, training_days))
    raw += 0.15 if steps >= 12000 else 0.1 if steps >= 8000 else 0.05 if steps >= 5000 else 0
    return min((v for v, _ in ACTIVITY_LEVELS), key=lambda v: abs(v - raw))


# ---- weight trend -------------------------------------------------------------------------
def weight_trend(weights: list[tuple[str, float]], alpha: float = 0.1) -> list[tuple[str, float, float]]:
    """Exponentially smoothed trend (daily gaps filled by carrying the trend forward).
    Returns [(iso_day, raw_kg, trend_kg)] for days that have a weigh-in."""
    if not weights:
        return []
    out = []
    trend = weights[0][1]
    prev_day = date.fromisoformat(weights[0][0])
    for iso, kg in weights:
        d = date.fromisoformat(iso)
        gap = max(1, (d - prev_day).days)
        # apply the update once per elapsed day so long gaps move the trend appropriately
        w = 1 - (1 - alpha) ** gap
        trend = trend + w * (kg - trend)
        out.append((iso, kg, trend))
        prev_day = d
    return out


def weekly_rate(trend: list[tuple[str, float, float]], days: int = 28) -> float | None:
    """kg/week change of the trend over the last `days` days (negative = losing)."""
    if len(trend) < 2:
        return None
    last_day = date.fromisoformat(trend[-1][0])
    start = last_day - timedelta(days=days)
    window = [t for t in trend if date.fromisoformat(t[0]) >= start]
    if len(window) < 2:
        return None
    span = (date.fromisoformat(window[-1][0]) - date.fromisoformat(window[0][0])).days
    if span < 7:
        return None
    return (window[-1][2] - window[0][2]) / span * 7


def eta_to_goal(current_kg: float, goal_kg: float, rate_kg_per_week: float | None) -> date | None:
    if not rate_kg_per_week or abs(rate_kg_per_week) < 0.01:
        return None
    remaining = goal_kg - current_kg
    if remaining == 0 or (remaining > 0) != (rate_kg_per_week > 0):
        return None  # moving the wrong way (or already there)
    weeks = remaining / rate_kg_per_week
    return date.today() + timedelta(days=round(weeks * 7))


def adaptive_tdee(totals: dict[str, dict[str, float]], weights: list[tuple[str, float]],
                  rate_kg_per_week: float = 0.0, sex: str = "male", days: int = 28) -> dict | None:
    """MacroFactor-style adaptive TDEE from actual logged intake vs. EMA weight trend.
    Needs at least 10 days between first & last weigh-in in the window, >=3 weigh-ins, and >=7 logged food days.
    Returns None when data is insufficient or outside plausible bounds (1000-6000 kcal)."""
    trend = weight_trend(weights)
    if len(trend) < 3:
        return None
    end_day = date.fromisoformat(trend[-1][0])
    start_bound = end_day - timedelta(days=days)
    win = [t for t in trend if date.fromisoformat(t[0]) >= start_bound]
    if len(win) < 3:
        return None
    d0, d1 = date.fromisoformat(win[0][0]), date.fromisoformat(win[-1][0])
    span = (d1 - d0).days
    if span < 10:
        return None
    logged = [v["kcal"] for iso, v in totals.items()
              if d0 <= date.fromisoformat(iso) <= d1 and (v.get("kcal") or 0) >= 500]
    if len(logged) < 7:
        return None
    avg_kcal = sum(logged) / len(logged)
    delta_kg = win[-1][2] - win[0][2]
    est_tdee = avg_kcal - (delta_kg * KCAL_PER_KG_FAT / span)
    if not 1000 <= est_tdee <= 6000:
        return None
    rate = max(-MAX_RATE_KG_PER_WEEK, min(MAX_RATE_KG_PER_WEEK, rate_kg_per_week))
    floor = MIN_KCAL.get(sex, 1200)
    raw_target = est_tdee + rate * KCAL_PER_KG_FAT / 7
    suggested = max(floor, round(raw_target / 10) * 10)
    return {
        "tdee": round(est_tdee),
        "suggested_kcal": int(suggested),
        "floored": raw_target < floor,
        "avg_kcal": round(avg_kcal),
        "weekly_kg": round(delta_kg / span * 7, 2),
        "span_days": span,
        "logged_days": len(logged),
        "weigh_ins": len(win),
    }
