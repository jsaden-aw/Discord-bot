"""🎮 Training simulator: AFK in a station's sim pod for slow SP (combat drills on foot) or LP (ship drills).

Step in at any station, pick SP or LP, and walk away. Points build at RATE an hour and you bank them when you step
out. Everyone can bank at most DAILY_CAP a day (UTC), whatever they left running: come back each day to collect.
While you're in the pod you can still trade and build at the station, but you can't undock, fight or go anywhere.
"""
import time
from datetime import datetime, timezone

DAILY_CAP = 1000  # SP + LP you can bank from the simulator per UTC day
RATE = 125  # points an hour: a full day's cap in 8 hours
MODES = {
    "sp": {"emoji": "🧠", "unit": "SP", "name": "Combat drills", "what": "on-foot combat drills",
           "board": "🧠 Skill board"},
    "lp": {"emoji": "🚀", "unit": "LP", "name": "Flight simulator", "what": "ship combat in the flight sim",
           "board": "🚀 License board"},
}


def day(now: float) -> str:
    return datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m-%d")


def next_reset(now: float) -> int:
    """Unix time of the next 00:00 UTC."""
    return (int(now) // 86400 + 1) * 86400


def session(c) -> dict | None:
    """The run in progress: {"mode", "start", "station"}, or None."""
    return c.flags.get("sim")


def banked_today(c, now: float) -> int:
    d = c.flags.get("sim_day")
    return d["n"] if d and d.get("day") == day(now) else 0


def left_today(c, now: float) -> int:
    return max(0, DAILY_CAP - banked_today(c, now))


def pending(c, now: float) -> int:
    """Points built up in the current run that you could bank right now (capped by what's left of today's cap)."""
    s = session(c)
    if not s:
        return 0
    return int(min((now - s["start"]) / 3600 * RATE, left_today(c, now)))


def start(c, mode: str, now: float | None = None) -> tuple[bool, str]:
    from . import universe as U  # imported here: universe is a heavy module
    now = time.time() if now is None else now
    if mode not in MODES:
        return False, "Pick SP or LP."
    if not c.docked:
        return False, "The simulator is on the station: dock first."
    if session(c):
        return False, "You're already in the simulator."
    busy = U.busy_reason(c)
    if busy:
        return False, busy
    if not left_today(c, now):
        return False, (f"You've banked today's {DAILY_CAP:,} already. The simulator resets <t:{next_reset(now)}:R> "
                       "(00:00 UTC).")
    m = MODES[mode]
    c.flags["sim"] = {"mode": mode, "start": now, "station": c.docked}
    hours = round(left_today(c, now) / RATE, 1)
    return True, (f"{m['emoji']} You strap into the pod: **{m['what']}**. About **{RATE} {m['unit']} an hour**, up to "
                  f"**{left_today(c, now):,}** more today (about {hours:g} h). Step out to bank it.")


def stop(c, now: float | None = None) -> tuple[bool, str]:
    """Step out and bank what the run built (today's cap allowing)."""
    now = time.time() if now is None else now
    s = session(c)
    if not s:
        return False, "You're not in the simulator."
    n = pending(c, now)
    m = MODES[s["mode"]]
    if s["mode"] == "sp":
        c.gain_sp(n)
        total = c.sp
    else:
        c.gain_lp(n)
        total = c.ap
    c.flags["sim_day"] = {"day": day(now), "n": banked_today(c, now) + n}
    del c.flags["sim"]
    capped = "" if left_today(c, now) else f" That's today's {DAILY_CAP:,}: come back after <t:{next_reset(now)}:t>."
    return True, (f"{m['emoji']} Out of the pod: **+{n:,} {m['unit']}** ({total:,} to spend on the {m['board']})."
                  + capped)


def busy_text(c) -> str | None:
    s = session(c)
    if not s:
        return None
    return f"You're in the 🎮 training simulator ({MODES[s['mode']]['name']}): step out first (Missions → Training simulator)."
