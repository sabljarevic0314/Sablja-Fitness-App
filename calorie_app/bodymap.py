"""Front + back muscle map (two standing figures side by side) built from the figure renderer."""

from __future__ import annotations

from . import figure
from .figure import Pose

W, H = figure.W, figure.H
_STAND = dict(ua=12, fa=8, th=4, sh=0)


def render(primary=(), secondary=()) -> list:
    front = figure.render(Pose(hip=(W * 0.28, None), view="front", **_STAND), primary, secondary)
    back = figure.render(Pose(hip=(W * 0.72, None), view="back", **_STAND), primary, secondary)
    return front + back[1:]  # skip the second floor line
