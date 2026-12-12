"""🪺 Xeno colonies: Hive Coordinates lead to a hidden Xeno colony. Fight through its orbital defences in your ship,
then land and fight through the hive on foot, all the way to its Brood Queen.

Use the coordinates in space anywhere in known space below high-sec (low-sec or null-sec) and the colony opens as a
site in that system's warp list for LIFE_HOURS, for everyone there (bring a party; it isn't required). Stage 1 is a
ship fight against the colony's defence swarm. Once a party wins it, the landing zone is clear and the site becomes
the ground assault, fought on foot (your HP and gear, not your ship; die and your ship is flown back to your clone).
Killing the queen pays a bounty and has a good chance of a Xeno exotic plan: they drop nowhere but here and from
beacon Leviathans."""

from __future__ import annotations

import time

from . import universe as U
from .data import SYSTEMS

ITEM = "hive_coordinates"
LIFE_HOURS = 3
MIN_LEVEL = 34  # the colony's level: at least this, or the system's danger floor + 4
ORBIT_POOL = ["xeno_swarmer", "xeno_ravager", "xeno_spore_carrier"]
ORBIT_TOUGHNESS = 1.4
GROUND_POOL = ["xeno_stalker", "xeno_drone", "xeno_spitter", "xeno_brute", "xeno_broodguard"]
QUEEN = "xeno_brood_queen"
GROUND_TOUGHNESS = 1.2  # the same as an invasion's queen
PAY = 3.0
BOUNTY = 25_000  # credits per pilot for the queen
EXOTIC_CHANCE = 0.45  # chance each queen-killer gets a Xeno exotic plan...
BP_CHANCE = 0.5  # ...or else a high-tier blueprint
MAX_PER_SYSTEM = 1

DB = None
_STATE: dict | None = None


def attach(db) -> None:
    global DB, _STATE
    DB = db
    _STATE = db.world("colonies")


def reset() -> None:
    global DB, _STATE
    DB, _STATE = None, None


def _open(now: float) -> list[dict]:
    return [x for x in (_STATE or {}).get("open", []) if x["ends"] > now]


def _save(cols: list[dict]) -> None:
    global _STATE
    _STATE = {"open": cols}
    if DB is not None:
        DB.set_world("colonies", _STATE)


def level_for(system_id: str) -> int:
    return max(MIN_LEVEL, U.danger_floor(SYSTEMS[system_id]) + 4)


def usable_here(c, now: float | None = None) -> str | None:
    now = time.time() if now is None else now
    if c.docked:
        return "Undock first: the coordinates have to be flown in space."
    if U.in_wormhole(c):
        return "The coordinates point into known space: use them out there."
    if SYSTEMS.get(c.location, {}).get("sec", 1.0) >= 0.5:
        return "The colony hides far from the navies: use the coordinates in **low-sec or null-sec**."
    if c.transit:
        return "Wait until you've landed."
    if not c.cargo.get(ITEM):
        return "You have no Hive Coordinates in your hold (build them in 🏭 Industry)."
    if len([x for x in _open(now) if x["system"] == c.location]) >= MAX_PER_SYSTEM:
        return "A colony is already open in this system: finish that one first."
    return None


def use(c, now: float | None = None) -> tuple[bool, str]:
    now = time.time() if now is None else now
    why = usable_here(c, now)
    if why:
        return False, why
    c.cargo[ITEM] -= 1
    if c.cargo[ITEM] <= 0:
        del c.cargo[ITEM]
    col = {"id": f"c{int(now)}{c.user_id % 1000}", "system": c.location, "by": c.name, "stage": "orbit",
           "level": level_for(c.location), "ends": now + LIFE_HOURS * 3600}
    _save(_open(now) + [col])
    c.site = f"colony:{col['id']}"
    return True, (f"🪺 You feed the coordinates to your nav computer and warp into a pocket of space no chart shows. "
                  f"A **Xeno colony** clings to a dead moon below, and its defence swarm is already turning toward "
                  f"you. Clear the orbit in your ship, then land and take the hive on foot. It stays open "
                  f"<t:{int(col['ends'])}:R>, for anyone in the system.")


def site(col: dict) -> dict:
    base = {"id": f"colony:{col['id']}", "kind": "combat", "colony": col["id"], "level": col["level"], "pay": PAY,
            "banded": True, "ends": col["ends"]}
    if col["stage"] == "orbit":
        return dict(base, name="🪺 Xeno colony: orbital defences", ship_pool=ORBIT_POOL, enemies=[],
                    toughness=ORBIT_TOUGHNESS, colony_stage="orbit")
    return dict(base, name="🪺 Xeno colony: the hive (on foot)", foot=True, landing=True, enemies=GROUND_POOL,
                boss=QUEEN, toughness=GROUND_TOUGHNESS, bounty=BOUNTY, colony_stage="ground",
                loot=[["xeno_tissue", 1.0, 6, 12]])


def sites_here(system_id: str, now: float) -> list[dict]:
    return [site(x) for x in _open(now) if x["system"] == system_id]


def advance(colony_id: str, now: float | None = None) -> str | None:
    """A party won a stage. The orbit gives way to the ground assault; the queen's death closes the colony."""
    now = time.time() if now is None else now
    cols = _open(now)
    col = next((x for x in cols if x["id"] == colony_id), None)
    if not col:
        return None
    if col["stage"] == "orbit":
        col["stage"] = "ground"
        _save(cols)
        return ("🪺 **The colony's orbit is clear.** The landing zone is open: press **Land and fight** at the colony "
                "to take the hive on foot.")
    _save([x for x in cols if x["id"] != colony_id])
    return "🪺 **The Brood Queen is dead and the colony burns.** Its pocket of space collapses behind you."
