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


# ---- deeper analysis (Insights page cards) -------------------------------------------------------
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
# daily guidelines: WHO (sugar < 50 g free sugars, sodium < 2,000 mg), EFSA / NHS fibre 25-30 g,
# protein 1.6 g/kg for people training to keep muscle while losing fat (ISSN position stand).
FIBRE_TARGET_G, SUGAR_LIMIT_G, SODIUM_LIMIT_MG, ACTIVE_MIN_WEEK = 25.0, 50.0, 2000.0, 150.0


def _avg(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def period_stats(db: Database, start: date, end: date) -> dict:
    """Averages over the logged days of [start, end]."""
    totals = db.daily_totals(start, end)
    water = db.water_range(start, end)
    ex = db.exercise_totals(start, end)
    weights = db.weights(start, end)
    days = (end - start).days + 1
    logged = list(totals.values())
    return {
        "days": days, "logged": len(logged),
        "kcal": _avg([t["kcal"] for t in logged]), "protein": _avg([t["protein"] for t in logged]),
        "carbs": _avg([t["carbs"] for t in logged]), "fat": _avg([t["fat"] for t in logged]),
        "water": _avg([v for v in water.values() if v]),
        "active_min": sum(e["minutes"] for e in ex.values()), "burned": sum(e["kcal"] for e in ex.values()),
        "workouts": sum(e["count"] for e in ex.values()),
        "weight_change": (weights[-1][1] - weights[0][1]) if len(weights) >= 2 else None,
    }


def top_foods(db: Database, start: date, end: date, n: int = 8) -> list[dict]:
    """Foods that contributed the most calories: name, kcal, share, times."""
    rows = db.query("""SELECT food_name AS name, SUM(kcal) AS kcal, COUNT(*) AS times FROM log_entries
                       WHERE day BETWEEN ? AND ? GROUP BY food_name ORDER BY kcal DESC LIMIT ?""",
                    (start.isoformat(), end.isoformat(), n))
    total = db.query("SELECT SUM(kcal) AS k FROM log_entries WHERE day BETWEEN ? AND ?",
                     (start.isoformat(), end.isoformat()))[0]["k"] or 0
    return [{"name": r["name"], "kcal": r["kcal"], "times": r["times"],
             "share": r["kcal"] / total if total else 0} for r in rows]


def by_meal(db: Database, start: date, end: date) -> dict[str, float]:
    """Average kcal per logged day for each meal."""
    rows = db.query("""SELECT meal, SUM(kcal) AS kcal FROM log_entries WHERE day BETWEEN ? AND ? GROUP BY meal""",
                    (start.isoformat(), end.isoformat()))
    n_days = db.query("SELECT COUNT(DISTINCT day) AS n FROM log_entries WHERE day BETWEEN ? AND ?",
                      (start.isoformat(), end.isoformat()))[0]["n"] or 1
    return {r["meal"]: r["kcal"] / n_days for r in rows}


def nutrient_quality(db: Database, start: date, end: date) -> dict:
    """Average fibre / sugar / sodium per logged day (from the foods' current values; quick-adds have none)."""
    rows = db.query("""SELECT l.day, SUM(f.fiber * l.grams / 100) AS fiber, SUM(f.sugar * l.grams / 100) AS sugar,
                              SUM(f.sodium * l.grams / 100) AS sodium,
                              SUM(CASE WHEN f.id IS NULL THEN l.kcal ELSE 0 END) AS unknown_kcal, SUM(l.kcal) AS kcal
                       FROM log_entries l LEFT JOIN foods f ON f.id = l.food_id
                       WHERE l.day BETWEEN ? AND ? GROUP BY l.day""", (start.isoformat(), end.isoformat()))
    return {"days": len(rows),
            "fiber": _avg([r["fiber"] or 0 for r in rows]), "sugar": _avg([r["sugar"] or 0 for r in rows]),
            "sodium": _avg([r["sodium"] or 0 for r in rows]),
            "coverage": 1 - (sum(r["unknown_kcal"] or 0 for r in rows) / (sum(r["kcal"] or 0 for r in rows) or 1))}


def weekday_pattern(db: Database, end: date, weeks: int = 8) -> list[float | None]:
    """Average kcal for Mon..Sun over the last `weeks` weeks (logged days only)."""
    totals = db.daily_totals(end - timedelta(days=weeks * 7 - 1), end)
    buckets: list[list[float]] = [[] for _ in range(7)]
    for iso, t in totals.items():
        buckets[date.fromisoformat(iso).weekday()].append(t["kcal"])
    return [_avg(b) for b in buckets]


def journal_links(db: Database, end: date, days: int = 60) -> list[str]:
    """Plain-language links between sleep / mood / energy and eating (needs a few journal days)."""
    start = end - timedelta(days=days - 1)
    journal, totals = db.journal_range(start, end), db.daily_totals(start, end)
    both = [(j, totals[d]["kcal"]) for d, j in journal.items() if d in totals]
    out = []

    def compare(label_lo, label_hi, pick, threshold, what):
        lo = [k for j, k in both if pick(j) is not None and pick(j) < threshold]
        hi = [k for j, k in both if pick(j) is not None and pick(j) >= threshold]
        if len(lo) >= 3 and len(hi) >= 3:
            diff = _avg(lo) - _avg(hi)
            if abs(diff) >= 100:
                more = "more" if diff > 0 else "less"
                out.append(f"On days after {label_lo} you ate about {abs(diff):.0f} kcal {more} than after {label_hi} "
                           f"({len(lo)} vs {len(hi)} days){what}.")

    compare("less than 7 h of sleep", "7 h or more", lambda j: j.get("sleep_h"), 7, " - sleep affects hunger hormones")
    compare("a low mood (1-2)", "a good mood", lambda j: j.get("mood"), 3, "")
    compare("low energy (1-2)", "good energy", lambda j: j.get("energy"), 3, "")
    hunger = [(j["hunger"], k) for j, k in both if j.get("hunger")]
    if len(hunger) >= 5:
        hungry = [k for h, k in hunger if h >= 4]
        if len(hungry) >= 3:
            out.append(f"You felt very hungry on {len(hungry)} journal days. More protein, fibre and volume "
                       "(vegetables, soups, fruit) usually helps most.")
    return out
