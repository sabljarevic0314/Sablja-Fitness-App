"""Rule-based insights and 'what can I eat?' suggestions. Offline, free, explainable."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from .db import SOURCE_LABEL, SOURCE_RECIPE, Database, Food
from .nutrition import CLOSE_DAYS, classify_day, compute_targets, weekly_rate, weight_trend


@dataclass
class Insight:
    kind: str    # 'good' | 'tip' | 'warn'
    title: str
    detail: str


def _window(db: Database, days: int, end: date) -> list[dict]:
    """Completed days (end inclusive) with totals, target, water, weight."""
    start = end - timedelta(days=days - 1)
    current = compute_targets(db.get_settings())
    targets, totals = db.targets_for_range(start, end), db.daily_totals(start, end)
    water, weights = db.water_range(start, end), dict(db.weights(start, end))
    credit = db.exercise_credit(start, end)
    out = []
    for n in range(days):
        d = start + timedelta(days=n)
        k = d.isoformat()
        snap = targets.get(k)
        tot = totals.get(k)
        target = (snap["kcal"] if snap else current.kcal) + credit.get(k, 0)
        out.append({
            "date": d, "logged": bool(tot), "kcal": tot["kcal"] if tot else 0,
            "protein": tot["protein"] if tot else 0,
            "target": target,
            "protein_target": snap["protein"] if snap else current.protein_g,
            "water": water.get(k, 0), "water_goal": snap["water_ml"] if snap else current.water_ml,
            "weighed": k in weights,
            "cat": classify_day(tot["kcal"] if tot else 0, target,
                                tot["entries"] if tot else 0, d, today=end + timedelta(days=1)),
        })
    return out


def build_insights(db: Database, today: date | None = None) -> list[Insight]:
    today = today or date.today()
    days = _window(db, 14, today - timedelta(days=1))  # completed days only
    logged = [d for d in days if d["logged"]]
    out: list[Insight] = []

    if len(logged) < 3:
        out.append(Insight("tip", "Keep logging",
                           f"You've logged {len(logged)} of the last 14 days. After about a week of logging the "
                           "insights here become much more useful."))
        return out

    # consistency
    if len(logged) >= 12:
        out.append(Insight("good", "Great logging habit", f"You logged {len(logged)} of the last 14 days."))
    elif len(logged) <= 7:
        out.append(Insight("tip", "Log more days", f"Only {len(logged)} of the last 14 days were logged. "
                           "Even rough logging (quick add) beats skipping a day."))

    # calories vs target
    avg = sum(d["kcal"] for d in logged) / len(logged)
    avg_target = sum(d["target"] for d in logged) / len(logged)
    on = sum(1 for d in logged if d["cat"] == "on")
    close = sum(1 for d in logged if d["cat"] in CLOSE_DAYS)
    if on >= len(logged) * 0.6:
        out.append(Insight("good", "On target", f"{on} of {len(logged)} logged days were within 10% of your target."))
    very_under = sum(1 for d in logged if d["cat"] == "very_under")
    if very_under >= 3:
        out.append(Insight("warn", "Very low intake on several days",
                           f"{very_under} days were more than 30% under target. If those days were fully logged, "
                           "eating this little can cost muscle and energy - consider a smaller deficit."))
    elif avg > avg_target * 1.1:
        out.append(Insight("tip", "Above target on average",
                           f"Average {avg:.0f} kcal vs target {avg_target:.0f} kcal. Look at which meal adds the most "
                           "on over-target days."))
    elif close < len(logged) * 0.5:
        out.append(Insight("tip", "Big day-to-day swings",
                           "Most days are far from target in one direction or the other. Steadier days make "
                           "progress easier to predict."))

    # protein
    low_protein = sum(1 for d in logged[-7:] if d["protein"] < 0.8 * d["protein_target"])
    if low_protein >= 4:
        out.append(Insight("tip", "Protein below target",
                           f"Protein was under 80% of target on {low_protein} of your last {min(7, len(logged))} "
                           "logged days. Protein helps keep you full and protects muscle while losing weight."))

    # water
    water_days = sum(1 for d in days if d["water"] >= d["water_goal"])
    weekday_w = [d["water"] for d in days if d["date"].weekday() < 5]
    weekend_w = [d["water"] for d in days if d["date"].weekday() >= 5]
    if water_days >= 10:
        out.append(Insight("good", "Well hydrated", f"Water goal reached on {water_days} of 14 days."))
    elif weekend_w and weekday_w and sum(weekend_w) / len(weekend_w) < 0.7 * (sum(weekday_w) / len(weekday_w)):
        out.append(Insight("tip", "Less water at weekends", "You drink noticeably less on Saturdays and Sundays."))
    elif water_days <= 4:
        out.append(Insight("tip", "Drink more water", f"Water goal reached on only {water_days} of 14 days."))

    # weekend calories
    wk = [d["kcal"] for d in logged if d["date"].weekday() < 5]
    we = [d["kcal"] for d in logged if d["date"].weekday() >= 5]
    if wk and we and sum(we) / len(we) > 1.2 * sum(wk) / len(wk):
        out.append(Insight("tip", "Weekends are higher",
                           f"Weekend days average {sum(we) / len(we):.0f} kcal vs {sum(wk) / len(wk):.0f} on weekdays."))

    # weight trend vs plan
    trend = weight_trend(db.weights())
    rate = weekly_rate(trend)
    planned = float(db.get_settings().get("rate_kg_per_week") or 0)
    if rate is not None and planned:
        if (planned < 0 and rate <= planned * 0.5) or (planned > 0 and rate >= planned * 0.5):
            out.append(Insight("good", "Weight moving as planned",
                               f"Your trend is changing {rate:+.2f} kg/week (plan: {planned:+.2f})."))
        else:
            out.append(Insight("tip", "Slower than planned",
                               f"Your trend is changing {rate:+.2f} kg/week (plan: {planned:+.2f}). If you've been "
                               "consistent for 3+ weeks, your real energy needs may differ from the estimate - try "
                               "lowering the target by ~100-150 kcal."))
    elif sum(1 for d in days if d["weighed"]) < 3:
        out.append(Insight("tip", "Weigh in more often",
                           "A few weigh-ins per week make the trend line (and your progress) much clearer."))
    return out


# ---- what can I eat? -----------------------------------------------------------------------
@dataclass
class Suggestion:
    food: Food
    grams: float
    label: str
    kcal: float
    protein: float


def candidate_foods(db: Database, limit: int = 60) -> list[Food]:
    """The user's own world first: favorites, frequent foods, recipes, label foods."""
    seen: dict[int, Food] = {}
    for f in db.favorite_foods() + db.recent_foods(40) + db.own_foods(SOURCE_RECIPE) + db.own_foods(SOURCE_LABEL):
        seen.setdefault(f.id, f)
    return list(seen.values())[:limit]


def typical_portion(db: Database, f: Food) -> tuple[str, float]:
    """How much of this food a person realistically eats in one go:
    1) the amount the user last logged, 2) a recipe/label '1 serving', 3) the listed household
    portion closest to 120 g among those of at least 30 g (skips '1 slice of banana', '1 cubic inch'),
    4) 100 g."""
    last = db.query("SELECT grams FROM log_entries WHERE food_id = ? AND grams > 0 ORDER BY created_at DESC, id DESC "
                    "LIMIT 1", (f.id,))
    if last:
        return "as you usually have it", float(last[0]["grams"])
    portions = db.portions_for(f.id)
    serving = next(((lbl, g) for lbl, g in portions if lbl == "1 serving"), None)
    if serving:
        return serving
    sensible = [(lbl, g) for lbl, g in portions if g >= 30]
    if sensible:
        return min(sensible, key=lambda p: abs(p[1] - 120))
    return "100 g", 100.0


def what_can_i_eat(db: Database, kcal_left: float, protein_left: float, n: int = 8) -> list[Suggestion]:
    """Rank the user's foods by how well one typical portion fits what's left today."""
    if kcal_left < 50:
        return []
    out = []
    for f in candidate_foods(db):
        label, grams = typical_portion(db, f)
        v = f.scaled(grams)
        if v["kcal"] <= 0 or v["kcal"] > kcal_left:
            continue
        protein_density = v["protein"] / v["kcal"] * 100  # g protein per 100 kcal
        fit = v["kcal"] / kcal_left                         # prefer portions that use a good share of what's left
        score = fit + (protein_density / 10 if protein_left > 20 else 0)
        out.append((score, Suggestion(f, grams, label, v["kcal"], v["protein"])))
    out.sort(key=lambda x: -x[0])
    return [s for _, s in out[:n]]
