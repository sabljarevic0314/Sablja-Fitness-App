"""Unit conversion and formatting. Everything is stored metric (kg, cm, g, ml)."""

from __future__ import annotations

LB_PER_KG = 2.2046226218
G_PER_OZ = 28.349523125
CM_PER_IN = 2.54


def kg_to_display(kg: float | None, unit: str) -> str:
    if kg is None:
        return ""
    if unit == "lb":
        return f"{kg * LB_PER_KG:.1f} lb"
    if unit == "st":
        st, lb = divmod(round(kg * LB_PER_KG, 1), 14)  # round first: avoids '13 st 14.0 lb'
        return f"{int(st)} st {lb:.1f} lb"
    return f"{kg:.1f} kg"


def weight_input_to_kg(value: float, unit: str, extra_lb: float = 0) -> float:
    """value is kg, lb, or stone (with extra_lb pounds) depending on unit."""
    if unit == "lb":
        return value / LB_PER_KG
    if unit == "st":
        return (value * 14 + extra_lb) / LB_PER_KG
    return value


def kg_to_unit_parts(kg: float, unit: str) -> tuple[float, float]:
    """For filling input fields: (main, extra) - extra is the lb part of stone."""
    if unit == "lb":
        return round(kg * LB_PER_KG, 1), 0
    if unit == "st":
        st, lb = divmod(round(kg * LB_PER_KG, 1), 14)
        return int(st), round(lb, 1)
    return round(kg, 1), 0


def cm_to_ft_in(cm: float) -> tuple[int, float]:
    ft, inch = divmod(round(cm / CM_PER_IN, 1), 12)
    return int(ft), round(inch, 1)


def ft_in_to_cm(ft: float, inch: float) -> float:
    return (ft * 12 + inch) * CM_PER_IN


def grams_from(amount: float, unit: str) -> float:
    return amount * G_PER_OZ if unit == "oz" else amount
