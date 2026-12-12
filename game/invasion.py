"""🦠 Xeno invasions: the Xeno overrun one NPC station at a time, and pilots retake it on foot.

While a station is overrun its services are down (no market, shipyard, repairs, industry, jobs). Pilots who dock
there fight their way through it as a squad, on foot: clear the Corridors, then the Hangar, then kill the Brood
Queen in the Reactor. Progress is shared by everyone who fights there. If nobody retakes it within FADE_HOURS, the
station's faction navy does (and nobody gets paid). A new invasion starts SPAWN_GAP_HOURS after the last one ends.

The state is one row in the world table; the newest headlines also feed the 📰 Newswire."""

from __future__ import annotations

import random
import time

from .data import STATIONS, SYSTEMS

SPAWN_GAP_HOURS = (24, 48)
FIRST_DELAY_HOURS = 2  # the very first invasion after this goes live
FADE_HOURS = 72
SAFE_SYSTEMS = ("teshra",)  # Port Calder's system: new pilots are never locked out of home
STAGES = [  # (key, name, wins needed)
    ("corridors", "🚪 Corridors", 5),
    ("hangar", "🛬 Hangar", 3),
    ("reactor", "☢️ Reactor: the Brood Queen", 1),
]
LEVEL = {"high": 12, "low": 20, "null": 30}  # enemy level floor by the station's security
POOLS = {"corridors": ["xeno_stalker", "acid_crawler", "xeno_drone", "xeno_spitter"],
         "hangar": ["xeno_drone", "xeno_spitter", "xeno_brute", "xeno_broodguard"],
         "reactor": ["xeno_brute", "xeno_broodguard"]}
QUEEN = "xeno_brood_queen"
BUDGET = {"corridors": 1.5, "hangar": 1.8}  # stage fights are bigger than a merc job...
QUEEN_TOUGHNESS = 1.2  # ...and the queen is meant for a squad
BOUNTY = {"corridors": 500, "hangar": 900, "reactor": 4000}  # credits per pilot per win (high-sec)
BAND_PAY = {"high": 1.0, "low": 2.0, "null": 3.0}
TISSUE = {"corridors": (1, 2), "hangar": (2, 4), "reactor": (6, 10)}
QUEEN_STANDING = 0.3  # standing with the station's faction for killing the queen
KEEP_NEWS = 6

DB = None  # the game database (set by attach)
_STATE: dict | None = None


def attach(db) -> None:
    global DB, _STATE
    DB = db
    _STATE = db.world("invasion")


def _save(state: dict) -> None:
    global _STATE
    _STATE = state
    if DB is not None:
        DB.set_world("invasion", state)


def band(station_id: str) -> str:
    sec = SYSTEMS[STATIONS[station_id]["system"]]["sec"]
    return "high" if sec >= 0.5 else "low" if sec > 0 else "null"


def _news(state: dict, line: str, now: float) -> None:
    state.setdefault("news", []).insert(0, {"t": now, "text": line})
    del state["news"][KEEP_NEWS:]


def state(now: float | None = None, rng: random.Random | None = None) -> dict:
    """The invasion as of now: starts a new one or lets an old one fade when it's time. Always a dict:
    {"station": id or None, "stage": 0-2, "wins": n, "start", "fade", "next", "news": [...]}."""
    now = time.time() if now is None else now
    st = dict(_STATE) if _STATE else {"station": None, "next": now + FIRST_DELAY_HOURS * 3600, "news": []}
    changed = _STATE is None
    if st.get("station") and now >= st["fade"]:
        name = STATIONS[st["station"]]["name"]
        _news(st, f"🦠 The navy burned the Xeno out of **{name}** after three days. The station is open again.", now)
        st.update(station=None, next=now + random.Random(int(now)).uniform(*SPAWN_GAP_HOURS) * 3600)
        changed = True
    if not st.get("station") and now >= st.get("next", 0):
        rng = rng or random.Random(int(st.get("next", now)))
        options = [sid for sid, s in STATIONS.items() if s["system"] not in SAFE_SYSTEMS and s["system"] in SYSTEMS]
        sid = rng.choice(sorted(options))
        st.update(station=sid, stage=0, wins=0, start=now, fade=now + FADE_HOURS * 3600, heroes=[])
        s = SYSTEMS[STATIONS[sid]["system"]]
        _news(st, f"🦠 **Xeno overrun {STATIONS[sid]['name']}** in {s['name']}! Its services are down. Pilots are "
                  f"asked to dock and fight them out, on foot.", now)
        changed = True
    if changed:
        _save(st)
    return st


def overrun(station_id: str | None, now: float | None = None) -> bool:
    """Is this station overrun right now?"""
    return bool(station_id) and state(now).get("station") == station_id


def stage(st: dict) -> tuple[str, str, int]:
    return STAGES[min(st.get("stage", 0), len(STAGES) - 1)]


def site(st: dict) -> dict:
    """The fight for the stage the invasion is at: an on-foot site for the battle lobby."""
    key, name, _ = stage(st)
    b = band(st["station"])
    lvl = LEVEL[b] + (2 if key == "reactor" else 1 if key == "hangar" else 0)
    lo, hi = TISSUE[key]
    out = {"id": f"invasion:{st['station']}", "foot": True, "invasion": key, "station": st["station"],
           "name": f"Xeno invasion: {name}", "level": lvl, "enemies": POOLS[key], "pay": BAND_PAY[b], "banded": True,
           "bounty": round(BOUNTY[key] * BAND_PAY[b]), "loot": [["xeno_tissue", 1.0, lo, hi]],
           "budget": BUDGET.get(key, 1.0)}
    if key == "reactor":
        out.update(boss=QUEEN, toughness=QUEEN_TOUGHNESS)
    return out


def record_win(stage_key: str, names: list[str], now: float | None = None) -> str | None:
    """A squad won a fight in the invasion. Moves the shared progress on. Returns a headline if the stage
    changed or the station is free, else None. A win for a stage already cleared still counts for the next."""
    now = time.time() if now is None else now
    st = state(now)
    if not st.get("station"):
        return None
    key, name, need = stage(st)
    st["wins"] = st.get("wins", 0) + 1
    st["heroes"] = list(dict.fromkeys(st.get("heroes", []) + names))[-12:]
    line = None
    station = STATIONS[st["station"]]["name"]
    if st["wins"] >= need:
        if st["stage"] + 1 >= len(STAGES):
            who = ", ".join(st["heroes"][-6:])
            line = f"🎉 **{station} is free!** The Brood Queen is dead. Thanks to {who}."
            _news(st, line, now)
            st.update(station=None, next=now + random.Random(int(now)).uniform(*SPAWN_GAP_HOURS) * 3600)
        else:
            st["stage"] += 1
            st["wins"] = 0
            line = f"🦠 **{station}:** the {name.split(' ', 1)[1].lower()} are clear. On to the {stage(st)[1]}."
            _news(st, line, now)
    _save(st)
    return line


def describe(st: dict) -> list[str]:
    """Lines for the overrun station's screen."""
    key, name, need = stage(st)
    out = []
    for i, (k, n, total) in enumerate(STAGES):
        mark = "✅" if i < st["stage"] else "▶️" if i == st["stage"] else "🔒"
        prog = f" · {st['wins']}/{total} squads through" if i == st["stage"] else ""
        out.append(f"{mark} {n}{prog}")
    return out


def headlines(now: float | None = None) -> list[str]:
    st = state(now)
    return [f"{n['text']} <t:{int(n['t'])}:R>" for n in st.get("news", [])]
