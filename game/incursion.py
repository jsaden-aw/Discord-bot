"""🦠 Xeno incursions: Xeno war fleets that settle on one high-sec and one low-sec system a day.

While an incursion holds a system, every station there loses its services (docking still works, so nobody's
trapped). Pilots break it in ship fights at the incursion site: WAVES waves of Xeno warships, then the Broodship.
Progress is shared by everyone who fights there, and it takes a party of MIN_PARTY or more to engage. Beat the
Broodship and the system's ports reopen for the rest of the day; either way, at the next daily rollover the
incursion moves on to a new system.

The state is one row in the world table; its headlines feed the 📰 Newswire."""

from __future__ import annotations

import random
import time

from .data import SYSTEMS

BANDS = ("high", "low")
SAFE_SYSTEMS = ("teshra",)  # Port Calder's system: new pilots are never locked out of home
WAVES = 5  # wave fights before the Broodship
MIN_PARTY = 2
LEVEL = {"high": 28, "low": 36}  # enemy level of the first wave (each wave is 1 tougher, the Broodship +3)
PAY = {"high": 3.0, "low": 4.0}  # bounty multiplier for each wave won
BOUNTY = {"high": 2500, "low": 5000}  # credits per pilot per wave (the Broodship pays 4x)
WAVE_POOL = ["xeno_swarmer", "xeno_ravager", "xeno_spore_carrier"]
BOSS = "xeno_broodship"
WAVE_TOUGHNESS = {"high": 2.5, "low": 1.6}  # wave fleets hit far harder than ordinary pirates: bring a party...
BOSS_TOUGHNESS = {"high": 1.1, "low": 0.85}  # ...and the Broodship scales up with every pilot you bring
STANDING = 0.15  # standing with the system's holder for the Broodship kill
KEEP_NEWS = 6

DB = None
_STATE: dict | None = None


def attach(db) -> None:
    global DB, _STATE
    DB = db
    _STATE = db.world("incursion")


def reset() -> None:
    global DB, _STATE
    DB, _STATE = None, None


def _save(state: dict) -> None:
    global _STATE
    _STATE = state
    if DB is not None:
        DB.set_world("incursion", state)


def day_of(now: float) -> int:
    return int(now // 86400)


def band_of(sec: float) -> str | None:
    return "high" if sec >= 0.5 else "low" if sec > 0 else None


def _pick(band: str, day: int, avoid: str | None) -> str:
    options = sorted(sid for sid, s in SYSTEMS.items()
                     if band_of(s.get("sec", 0)) == band and sid not in SAFE_SYSTEMS and sid != avoid)
    return random.Random(f"inc:{band}:{day}").choice(options)


def _news(st: dict, line: str, now: float) -> None:
    st.setdefault("news", []).insert(0, {"t": now, "text": line})
    del st["news"][KEEP_NEWS:]


def state(now: float | None = None) -> dict:
    """{"high": {...}, "low": {...}, "news": [...]}, each band {"day", "system", "wins", "beaten", "heroes"}.
    Moves each incursion on to a new system when the day turns over."""
    now = time.time() if now is None else now
    day = day_of(now)
    st = {k: (dict(v) if isinstance(v, dict) else list(v)) for k, v in (_STATE or {}).items()}
    changed = False
    for b in BANDS:
        cur = st.get(b)
        if cur and cur.get("day") == day:
            continue
        sid = _pick(b, day, (cur or {}).get("system"))
        st[b] = {"day": day, "system": sid, "wins": 0, "beaten": False, "heroes": []}
        if cur:
            _news(st, f"🦠 **Xeno incursion** has moved on to **{SYSTEMS[sid]['name']}** "
                      f"({'high' if b == 'high' else 'low'}-sec). Its stations are shut until it's broken.", now)
        changed = True
    if changed:
        _save(st)
    return st


def active(st: dict | None = None, now: float | None = None) -> list[tuple[str, dict]]:
    """[(band, incursion)] still holding a system."""
    st = st or state(now)
    return [(b, st[b]) for b in BANDS if st.get(b) and not st[b]["beaten"]]


def holding(system_id: str | None, now: float | None = None) -> str | None:
    """The band of the incursion holding this system right now, if any."""
    if not system_id:
        return None
    return next((b for b, x in active(now=now) if x["system"] == system_id), None)


def site(band: str, inc: dict) -> dict:
    """The incursion's fight: the next wave, or the Broodship once the waves are through."""
    boss = inc["wins"] >= WAVES
    lvl = LEVEL[band] + min(inc["wins"], WAVES) + (3 if boss else 0)
    out = {"id": f"inc:{band}", "kind": "combat", "incursion": band, "level": lvl, "pay": PAY[band], "banded": True,
           "ship_pool": WAVE_POOL, "min_party": MIN_PARTY, "enemies": [], "toughness": WAVE_TOUGHNESS[band],
           "bounty": BOUNTY[band] * (4 if boss else 1),
           "name": ("🦠 Xeno incursion: the Broodship" if boss
                    else f"🦠 Xeno incursion: wave {inc['wins'] + 1}/{WAVES}")}
    if boss:
        out.update(boss=BOSS, toughness=BOSS_TOUGHNESS[band])
    return out


def sites_here(system_id: str, now: float) -> list[dict]:
    st = state(now)
    return [site(b, x) for b, x in active(st) if x["system"] == system_id]


def record_win(band: str, names: list[str], now: float | None = None) -> str | None:
    """A party won a fight at the incursion. Returns a headline when the Broodship falls."""
    now = time.time() if now is None else now
    st = state(now)
    inc = st.get(band)
    if not inc or inc["beaten"]:
        return None
    inc["heroes"] = list(dict.fromkeys(inc["heroes"] + names))[-12:]
    inc["wins"] += 1
    line = None
    if inc["wins"] > WAVES:
        inc["beaten"] = True
        line = (f"🎉 **The Xeno incursion in {SYSTEMS[inc['system']]['name']} is broken!** The Broodship is dead "
                f"and the ports are open again. Thanks to {', '.join(inc['heroes'][-6:])}.")
        _news(st, line, now)
    _save(st)
    return line


def describe(band: str, inc: dict) -> str:
    left = "the Broodship" if inc["wins"] >= WAVES else f"wave {inc['wins'] + 1}/{WAVES}"
    return (f"🦠 **Xeno incursion** in **{SYSTEMS[inc['system']]['name']}** ({band}-sec) · up next: {left} · "
            f"parties of {MIN_PARTY}+ only")


def headlines(now: float | None = None) -> list[str]:
    st = state(now)
    return [f"{n['text']} <t:{int(n['t'])}:R>" for n in st.get("news", [])]
