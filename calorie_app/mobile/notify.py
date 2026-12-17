"""Phone notifications for the reminders table (flet-notifications, Android build only).

Each enabled reminder becomes one weekly notification per weekday, so Android shows it with the app closed
and restores it after a reboot. Inexact timing: no "exact alarm" permission, it can be some minutes late.
The Windows app has its own reminders (calorie_app/reminders.py); the package is not installed there."""

from __future__ import annotations

from datetime import datetime, timedelta

import flet as ft

from ..ui.common import AppContext


def available(page) -> bool:
    return not getattr(page, "web", False) and getattr(page, "platform", None) == ft.PagePlatform.ANDROID


def next_time(weekday: int, hhmm: str, now: datetime) -> datetime:
    """The next moment that is this weekday (Mon=0) at HH:MM, strictly after now."""
    h, m = (int(x) for x in hhmm.split(":"))
    when = now.replace(hour=h, minute=m, second=0, microsecond=0) + timedelta(days=(weekday - now.weekday()) % 7)
    return when if when > now else when + timedelta(days=7)


def _service(ctx: AppContext):
    if getattr(ctx, "notifications", None) is None:
        import flet_notifications as ftn
        ctx.notifications = ftn.Notifications()
        ctx.page.services.append(ctx.notifications)
        ctx.page.update()
    return ctx.notifications


async def sync(ctx: AppContext, ask: bool = False) -> None:
    """Make Android's scheduled notifications match the table. ask=True: request the permission if needed."""
    if not available(ctx.page):
        return
    try:
        import flet_notifications as ftn
        service = _service(ctx)
        allowed = await service.request_permissions() if ask else True
        await service.cancel_all_pending()
        options = ftn.NotificationOptions(android=ftn.AndroidOptions(
            channel=ftn.NotificationChannel(id="reminders", name="Reminders")))
        now = datetime.now()
        for r in ctx.db.reminders():
            if not r["enabled"]:
                continue
            for d in r["days"]:
                await service.schedule(id=r["id"] * 10 + int(d), when=next_time(int(d), r["time"], now),
                                       title=r["title"], body="Sablja Fitness",
                                       match_components=ftn.DateTimeComponents.DAY_OF_WEEK_AND_TIME, options=options)
        if not allowed:
            ctx.toast("Notifications are off for this app. Allow them in the phone's settings.", error=True)
    except Exception as err:
        ctx.toast(f"Couldn't set the phone reminders ({err})", error=True)
