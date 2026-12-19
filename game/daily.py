"""🗓️ Daily check-in: one button that gathers everything that ran while you were away, plus a small daily bonus.

Collects finished industry jobs, a sortie that's back (if you're docked where it returns), and the day's bonus:
credits and SP that grow with your level and with a streak of days in a row (up to STREAK_MAX).
"""
from .simulator import day

STREAK_MAX = 7
BONUS_CR = 400  # per level, before the streak
BONUS_SP = 15  # per level, before the streak


def claimed_today(c, now: float) -> bool:
    return c.flags.get("daily", {}).get("day") == day(now)


def streak(c, now: float) -> int:
    """The streak you'd be on if you claimed today."""
    d = c.flags.get("daily", {})
    if d.get("day") == day(now):
        return d.get("streak", 1)
    return min(STREAK_MAX, d.get("streak", 0) + 1) if d.get("day") == day(now - 86400) else 1


def bonus(c, now: float) -> tuple[int, int]:
    mult = 1 + 0.1 * (streak(c, now) - 1)
    lv = max(1, c.level)
    return round(BONUS_CR * lv * mult), round(BONUS_SP * lv * mult)


def checkin(c, now: float) -> tuple[bool, str]:
    from . import sorties as SO
    from . import universe as U
    lines = []
    for line in U.collect_jobs(c, now):
        lines.append(f"🏭 {line}")
    if SO.current(c) and SO.ready(c, now) and c.docked == SO.current(c)["station"]:
        lines.append(SO.collect(c, now)[1])
    elif SO.current(c):
        lines.append(SO.status(c, now))
    if claimed_today(c, now):
        lines.append("🗓️ You've had today's bonus. Next one after 00:00 UTC.")
    else:
        n = streak(c, now)
        cr, sp = bonus(c, now)
        c.gold += cr
        c.gain_sp(sp)
        c.flags["daily"] = {"day": day(now), "streak": n}
        lines.append(f"🗓️ **Daily bonus:** {cr:,} Cr and {sp:,} SP" +
                     (f" (🔥 {n}-day streak, +{(n - 1) * 10}%)" if n > 1 else " (come back tomorrow to start a streak)"))
    return True, "\n".join(lines)
