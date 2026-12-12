"""🛸 Xeno Lure Beacons: craft one, carry it into null-sec, and light it to call a Xeno Leviathan.

The Leviathan is a titan-class Xeno boss with escorts, meant for a full party of capitals: it needs a party of
MIN_PARTY+ to engage. Once lit, the beacon's site is in that system's warp list for everyone for LIFE_HOURS (whoever
kills it gets paid, not only the pilot who lit it). Killing it pays a huge bounty each, drops plenty of Xeno Tissue,
and has a good chance of a high-tier blueprint (often a Xeno exotic plan).

Beacons only work in null-sec (security 0.0 or lower), never in high/low-sec or wormholes."""

from __future__ import annotations

import time

from . import universe as U
from .data import SYSTEMS

ITEM = "xeno_beacon"
BOSS = "xeno_leviathan"
ESCORTS = ["xeno_ravager", "xeno_spore_carrier", "xeno_broodship"]
LIFE_HOURS = 2
MIN_PARTY = 3
LEVEL = 55
TOUGHNESS = 0.7  # tuned so 3-4 titans win about 60% of the time, and marauders can't
BOUNTY = 60_000  # credits per pilot for the kill
PAY = 5.0  # the fight's own credit reward multiplier
BP_CHANCE = 0.45  # chance each pilot without an exotic plan gets a blueprint (rolled at BP_LEVEL)...
BP_LEVEL = 60
EXOTIC_CHANCE = 0.25  # chance each pilot gets a Xeno exotic plan (rolled first)
STANDING = 0.2  # standing with the system's holder (if any) for the kill
MAX_PER_SYSTEM = 2

DB = None
_STATE: dict | None = None


def attach(db) -> None:
    global DB, _STATE
    DB = db
    _STATE = db.world("beacons")


def reset() -> None:
    global DB, _STATE
    DB, _STATE = None, None


def _lit(now: float) -> list[dict]:
    """Beacons still burning (expired ones are dropped)."""
    return [b for b in (_STATE or {}).get("lit", []) if b["ends"] > now]


def _save(lit: list[dict]) -> None:
    global _STATE
    _STATE = {"lit": lit}
    if DB is not None:
        DB.set_world("beacons", _STATE)


def usable_here(c) -> str | None:
    """Why you can't light a beacon here, or None."""
    if c.docked:
        return "Undock first: the beacon has to be lit in space."
    if U.in_wormhole(c):
        return "Beacons don't work in wormhole space."
    if SYSTEMS.get(c.location, {}).get("sec", 1.0) > 0:
        return "Xeno Lure Beacons only work in **null-sec** (security 0.0 or lower)."
    if c.transit:
        return "Wait until you've landed."
    if not c.cargo.get(ITEM):
        return "You have no Xeno Lure Beacon in your hold (build one in 🏭 Industry)."
    if len([b for b in _lit(time.time()) if b["system"] == c.location]) >= MAX_PER_SYSTEM:
        return "Two beacons already burn in this system: deal with those Leviathans first."
    return None


def light(c, now: float | None = None) -> tuple[bool, str]:
    now = time.time() if now is None else now
    why = usable_here(c)
    if why:
        return False, why
    c.cargo[ITEM] -= 1
    if c.cargo[ITEM] <= 0:
        del c.cargo[ITEM]
    lit = _lit(now)
    b = {"id": f"b{int(now)}{c.user_id % 1000}", "system": c.location, "by": c.name, "ends": now + LIFE_HOURS * 3600}
    _save(lit + [b])
    c.site = f"beacon:{b['id']}"
    return True, (f"🛸 You light the beacon. Its pulse rolls out across the system, and something enormous answers. "
                  f"A **Xeno Leviathan** is coming out of the dark: it'll be here for **{LIFE_HOURS} hours** "
                  f"(<t:{int(b['ends'])}:R>). You need a 👥 party of **{MIN_PARTY}+** to engage it.")


def site(b: dict) -> dict:
    return {"id": f"beacon:{b['id']}", "kind": "combat", "beacon": b["id"], "name": f"🛸 Xeno Leviathan ({b['by']}'s beacon)",
            "level": LEVEL, "boss": BOSS, "ship_pool": ESCORTS, "toughness": TOUGHNESS, "min_party": MIN_PARTY,
            "pay": PAY, "banded": True, "enemies": [], "bounty": BOUNTY, "ends": b["ends"]}


def sites_here(system_id: str, now: float) -> list[dict]:
    return [site(b) for b in _lit(now) if b["system"] == system_id]


def killed(beacon_id: str, now: float | None = None) -> None:
    """The Leviathan is dead: its beacon goes out for everyone."""
    now = time.time() if now is None else now
    _save([b for b in _lit(now) if b["id"] != beacon_id])
