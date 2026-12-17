"""Personal records you enter yourself. Stored as JSON in the settings table ("pr_records"), so backups carry
them and no database change is needed. Weights are kg; no UI here, so the Windows app can use it too."""

from __future__ import annotations

import json
import uuid

from .units import kg_to_display

KEY = "pr_records"


def load(db) -> list[dict]:
    """Newest first."""
    try:
        data = json.loads(db.get_settings().get(KEY) or "[]")
    except ValueError:
        return []
    return sorted(data, key=lambda r: r["date"], reverse=True) if isinstance(data, list) else []


def add(db, exercise: str, name: str, kg: float | None, reps: int | None, day: str, note: str = "") -> None:
    """name is kept with the record, so it survives an exercise of your own disappearing."""
    rec = {"id": uuid.uuid4().hex[:10], "exercise": exercise, "name": name, "kg": kg, "reps": reps, "date": day,
           "note": note}
    db.set_setting(KEY, json.dumps(load(db) + [rec], ensure_ascii=False))


def delete(db, rid: str) -> None:
    db.set_setting(KEY, json.dumps([r for r in load(db) if r["id"] != rid], ensure_ascii=False))


def _rank(r: dict) -> tuple[float, int]:
    return r["kg"] or 0.0, r["reps"] or 0


def best(records: list[dict]) -> list[tuple[dict, int]]:
    """Per exercise: (heaviest record, then most reps; how many entries), in the order given."""
    by: dict[str, list[dict]] = {}
    for r in records:
        by.setdefault(r["exercise"], []).append(r)
    return [(max(rs, key=_rank), len(rs)) for rs in by.values()]


def value_text(r: dict, imperial: bool) -> str:
    weight = kg_to_display(r["kg"], "lb" if imperial else "kg").replace(".0 ", " ") if r["kg"] else ""
    if weight and r["reps"]:
        return f"{weight} × {r['reps']}"
    return weight or f"{r['reps']} rep{'s' if r['reps'] != 1 else ''}"
