"""What to lift on which day: built-in programs (week A / week B, so exercises change every other week), your own
programs (weekly or every two weeks, a named session per day), exercise swaps, this-week-only day swaps, and
the week's personal records. No UI here, so the Windows app can use it too. Everything lives in the settings
table as JSON, so backups carry it and no database change is needed."""

from __future__ import annotations

import json
import uuid
from datetime import date, timedelta

from . import lifting as lf
from . import records

OWN = "own:"                         # settings.lifting_program = "own:<id>" for one of your programs
PROGRAMS_KEY, SWAPS_KEY, DAYSWAP_KEY = "lifting_programs", "lifting_swaps", "lifting_dayswap"
EPOCH = date(2024, 1, 1)             # a Monday: weeks since then decide week A or B
DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _get(db, key: str, default):
    try:
        value = json.loads(db.get_settings().get(key) or "null")
    except ValueError:
        return default
    return value if isinstance(value, type(default)) else default


def _put(db, key: str, value) -> None:
    db.set_setting(key, json.dumps(value, ensure_ascii=False))


def monday_of(d: date) -> date:
    return d - timedelta(days=d.weekday())


def week_letter(d: date) -> str:
    return "AB"[((monday_of(d) - EPOCH).days // 7) % 2]


# ---- your own programs ----------------------------------------------------------------------------
def new_program(name: str = "") -> dict:
    return {"id": uuid.uuid4().hex[:10], "name": name, "biweekly": False, "weeks": [[None] * 7, [None] * 7]}


def own_programs(db) -> list[dict]:
    progs = _get(db, PROGRAMS_KEY, [])
    if not progs and db.get_settings().get("my_workouts"):
        progs = _migrate(db)
    return progs


def _migrate(db) -> list[dict]:
    """The earlier 'My own workouts' (sessions with weekdays) become one weekly program."""
    old = _get(db, "my_workouts", [])
    p = new_program("My workouts")
    for w in old:
        for d in w.get("days", []):
            if 0 <= d < 7 and p["weeks"][0][d] is None:
                p["weeks"][0][d] = {"name": w.get("name") or DAY_NAMES[d], "items": w.get("items", [])}
    if not any(p["weeks"][0]):
        return []
    _put(db, PROGRAMS_KEY, [p])
    if db.get_settings().get("lifting_program") == "custom":
        db.set_setting("lifting_program", OWN + p["id"])
    return [p]


def own_program(db, pid: str) -> dict | None:
    return next((p for p in own_programs(db) if p["id"] == pid), None)


def save_program(db, p: dict) -> None:
    progs = own_programs(db)
    ids = [x["id"] for x in progs]
    if p["id"] in ids:
        progs[ids.index(p["id"])] = p
    else:
        progs.append(p)
    _put(db, PROGRAMS_KEY, progs)


def delete_program(db, pid: str) -> None:
    _put(db, PROGRAMS_KEY, [p for p in own_programs(db) if p["id"] != pid])
    if db.get_settings().get("lifting_program") == OWN + pid:
        db.set_setting("lifting_program", "full_body")


def program_summary(p: dict) -> str:
    weeks = p["weeks"][:2 if p.get("biweekly") else 1]
    n = max(sum(1 for d in w if d) for w in weeks)
    return f"{n} day{'s' if n != 1 else ''} a week" + (" · weeks A and B" if p.get("biweekly") else " · every week")


# ---- the active program ---------------------------------------------------------------------------
def level(db) -> str:
    lv = db.get_settings().get("lifting_level")
    return lv if lv in lf.LEVELS else "Beginner"


def active_key(db) -> str:
    """A built-in program key or 'own:<id>' (falls back to Full body)."""
    key = db.get_settings().get("lifting_program") or "full_body"
    if key.startswith(OWN) and own_program(db, key[len(OWN):]):
        return key
    if key == "custom":                      # old setting: migrate on the fly
        progs = own_programs(db)
        return OWN + progs[0]["id"] if progs else "full_body"
    return key if key in lf.PROGRAM_BY_KEY else "full_body"


def title(db) -> str:
    key = active_key(db)
    if key.startswith(OWN):
        return own_program(db, key[len(OWN):])["name"]
    return f"{lf.PROGRAM_BY_KEY[key].name} · {level(db)}"


def biweekly(db) -> bool:
    key = active_key(db)
    return bool(own_program(db, key[len(OWN):]).get("biweekly")) if key.startswith(OWN) else True


def alternative(key: str, avoid: set[str]) -> str:
    """A similar exercise for week B: same muscle group, preferably same kind of movement and equipment."""
    e = lf.BY_KEY.get(key)
    if e is None:
        return key
    cands = [x for x in lf.EXERCISES if x.group == e.group and x.key != key and x.key not in avoid]
    cands.sort(key=lambda x: (x.mechanic != e.mechanic, x.equipment != e.equipment,
                              lf.LEVELS.index(x.level) > lf.LEVELS.index(e.level)))
    return cands[0].key if cands else key


def _rotate(day: lf.Day) -> lf.Day:
    used = {k for k, _ in day.items}
    items = []
    for k, s in day.items:
        alt = alternative(k, used)
        used.add(alt)
        items.append((alt, s))
    return lf.Day(day.name, tuple(items), day.why)


def program_week(db, letter: str) -> list[lf.Day | None]:
    """Mon..Sun of the active program in week A or B, with your exercise swaps applied."""
    key = active_key(db)
    if key.startswith(OWN):
        p = own_program(db, key[len(OWN):])
        week = p["weeks"][1 if p.get("biweekly") and letter == "B" else 0]
        return [lf.Day(d.get("name") or DAY_NAMES[i], tuple((k, s) for k, s in d.get("items", [])))
                if d else None for i, d in enumerate(week)]
    swaps = _get(db, SWAPS_KEY, {}).get(key, {}).get(letter, {})
    return [lf.Day(d.name, tuple((swaps.get(k, k), s) for k, s in d.items), d.why) if d else None
            for d in _builtin_week(db, letter)]


def _builtin_week(db, letter: str) -> list[lf.Day | None]:
    days, schedule = lf.PROGRAM_BY_KEY[active_key(db)].plan(level(db))
    if letter == "B":
        days = tuple(_rotate(d) for d in days)
    return [days[i] if i is not None and i < len(days) else None for i in schedule]


def week_plan(db, d: date) -> list[tuple[int, lf.Day | None]]:
    """The week containing d, Mon..Sun: (weekday the session comes from, session), with this week's day swaps."""
    days = program_week(db, week_letter(d))
    order = list(range(7))
    saved = _get(db, DAYSWAP_KEY, {})
    if saved.get("monday") == monday_of(d).isoformat() and sorted(saved.get("order", [])) == order:
        order = saved["order"]
    return [(src, days[src]) for src in order]


def swap_days(db, d: date, a: int, b: int) -> None:
    """Swap weekdays a and b of d's week, this week only."""
    order = [src for src, _ in week_plan(db, d)]
    order[a], order[b] = order[b], order[a]
    _put(db, DAYSWAP_KEY, {"monday": monday_of(d).isoformat(), "order": order})


def swap_exercise(db, d: date, weekday: int, index: int, new_key: str) -> None:
    """Replace one exercise of the session on weekday (as planned, before day swaps) in d's week letter.
    Built-in programs: that exercise changes in every session of that week letter. Own: just that session."""
    key, letter = active_key(db), week_letter(d)
    if key.startswith(OWN):
        p = own_program(db, key[len(OWN):])
        week = p["weeks"][1 if p.get("biweekly") and letter == "B" else 0]
        week[weekday]["items"][index][0] = new_key
        save_program(db, p)
        return
    swaps = _get(db, SWAPS_KEY, {})
    mine = swaps.setdefault(key, {}).setdefault(letter, {})
    base = _builtin_week(db, letter)[weekday].items[index][0]
    if new_key == base:
        mine.pop(base, None)
    else:
        mine[base] = new_key
    _put(db, SWAPS_KEY, swaps)


def swap_count(db) -> int:
    return sum(len(v) for v in _get(db, SWAPS_KEY, {}).get(active_key(db), {}).values())


def reset_swaps(db) -> None:
    swaps = _get(db, SWAPS_KEY, {})
    swaps.pop(active_key(db), None)
    _put(db, SWAPS_KEY, swaps)


# ---- days you marked as done ------------------------------------------------------------------------
DONE_KEY = "lifting_done_days"


def done_days(db) -> set[str]:
    return set(_get(db, DONE_KEY, []))


def set_day_done(db, d: date, on: bool) -> None:
    days = done_days(db)
    days.add(d.isoformat()) if on else days.discard(d.isoformat())
    oldest = (date.today() - timedelta(days=400)).isoformat()
    _put(db, DONE_KEY, sorted(x for x in days if x >= oldest))


# ---- personal records ------------------------------------------------------------------------------
def e1rm(kg: float | None, reps: int | None) -> float:
    kg, reps = kg or 0.0, reps or 0
    return kg if reps <= 1 else kg * (1 + reps / 30)


def _sets_between(db, start: date | None, end: date) -> list:
    if start is None:
        return db.query("SELECT * FROM workout_sets WHERE day <= ? ORDER BY day", (end.isoformat(),))
    return db.query("SELECT * FROM workout_sets WHERE day BETWEEN ? AND ? ORDER BY day",
                    (start.isoformat(), end.isoformat()))


def bests(db) -> dict[str, dict]:
    """Per exercise, your best ever (logged sets and records you entered): {"kg", "reps", "date"}."""
    out: dict[str, dict] = {}

    def offer(key, kg, reps, day):
        cur = out.get(key)
        score = (e1rm(kg, reps), reps or 0)
        if cur is None or score > (e1rm(cur["kg"], cur["reps"]), cur["reps"] or 0):
            out[key] = {"kg": kg, "reps": reps, "date": day}
    for r in _sets_between(db, None, date.today()):
        offer(r["exercise_key"], r["weight_kg"], r["reps"], r["day"])
    for r in records.load(db):
        offer(r["exercise"], r["kg"], r["reps"], r["date"])
    return out


def this_week(db, today: date) -> list[dict]:
    """What you lifted this week, per exercise: best set, day, whether it beat everything before the week.
    Records you typed in this week are included. Newest first."""
    monday = monday_of(today)
    before: dict[str, float] = {}
    for r in _sets_between(db, None, monday - timedelta(days=1)):
        before[r["exercise_key"]] = max(before.get(r["exercise_key"], 0.0), e1rm(r["weight_kg"], r["reps"]))
    for r in records.load(db):
        if r["date"] < monday.isoformat():
            before[r["exercise"]] = max(before.get(r["exercise"], 0.0), e1rm(r["kg"], r["reps"]))
    week: dict[str, dict] = {}

    def offer(key, kg, reps, day, manual):
        cur = week.get(key)
        if cur is None or e1rm(kg, reps) > e1rm(cur["kg"], cur["reps"]):
            week[key] = {"key": key, "kg": kg, "reps": reps, "date": day, "manual": manual,
                         "sets": cur["sets"] if cur else 0}
        week[key]["sets"] += 0 if manual else 1
    for r in _sets_between(db, monday, today):
        offer(r["exercise_key"], r["weight_kg"], r["reps"], r["day"], False)
    for r in records.load(db):
        if monday.isoformat() <= r["date"] <= today.isoformat():
            offer(r["exercise"], r["kg"], r["reps"], r["date"], True)
    for w in week.values():
        old = before.get(w["key"], 0.0)
        now = e1rm(w["kg"], w["reps"])
        w["pr"] = now > old > 0 or (w["manual"] and now >= old)
        w["first"] = old == 0 and not w["manual"]
    return sorted(week.values(), key=lambda w: w["date"], reverse=True)
