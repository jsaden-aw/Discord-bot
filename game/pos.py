"""Control towers (POS): player structures anchored at a moon in wormhole space.

A tower burns fuel blocks every hour. While it has fuel it is **online**:
- its moon drill mines the moon's material into the tower hangar (moon materials exist nowhere else),
- its hangar holds anything you store there (safe from your ship blowing up),
- its clone bay can hold your clone, so you wake up here instead of in known space.
Out of fuel it goes offline: the drill stops, and the clone bay won't wake you (you wake in known space).

One tower per pilot, one per moon. Buy a Control Tower Kit (1,000 m³: a Mule or a Prospector can haul it)
and fuel blocks at any market. A tower is a plain dict (see game/db.py for where it's kept).
"""
from . import jspace as J
from . import universe as U
from .data import COMMODITIES

KIT = "tower_kit"
FUEL = "fuel_blocks"
FUEL_PER_HOUR = 3
HANGAR_M3 = 20_000
MOON_RATE = {"lunar_silicates": 10, "cobaltine": 6, "moon_ichor": 4}  # units an hour, online


def new(c, system_id: str, moon: int, now: float) -> dict:
    return {"owner": c.user_id, "owner_name": c.name, "system": system_id, "moon": moon, "fuel": 0,
            "hangar": {}, "frac": 0.0, "updated": now, "anchored": now}


def material(pos: dict) -> str:
    return J.JSYS[pos["system"]]["moons"][pos["moon"]]


def hangar_volume(pos: dict) -> float:
    return sum(COMMODITIES[i]["vol"] * n for i, n in pos["hangar"].items())


def settle(pos: dict, now: float) -> None:
    """Burn fuel and run the drill for the time that passed."""
    hours = max(0.0, (now - pos["updated"]) / 3600)
    online = min(hours, pos["fuel"] / FUEL_PER_HOUR)
    pos["fuel"] = round(max(0.0, pos["fuel"] - online * FUEL_PER_HOUR), 4)
    mat = material(pos)
    room = (HANGAR_M3 - hangar_volume(pos)) / COMMODITIES[mat]["vol"]
    units = pos.get("frac", 0.0) + online * MOON_RATE[mat]
    whole = int(max(0, min(units, room)))
    if whole:
        pos["hangar"][mat] = pos["hangar"].get(mat, 0) + whole
    pos["frac"] = min(1.0, units - whole) if whole < room else 0.0
    pos["updated"] = now


def online(pos: dict) -> bool:
    return pos["fuel"] > 1e-6


def fuel_until(pos: dict) -> float:
    return pos["updated"] + pos["fuel"] / FUEL_PER_HOUR * 3600


# ---------------------------------------------------------------- what pilots do
def anchor(c, moon: int, now: float, taken: bool, have_one: bool) -> tuple[bool, str, dict | None]:
    """Anchor a tower at the moon you're at. taken: another tower is on this moon; have_one: you own a tower."""
    if not J.is_j(c.location):
        return False, "Towers can only be anchored in wormhole space.", None
    if c.site != f"moon:{moon}":
        return False, "Warp to the moon first.", None
    if c.cargo.get(KIT, 0) < 1:
        return False, "You need a **Control Tower Kit** in your hold (sold at markets; 1,000 m³).", None
    if taken:
        return False, "Someone's tower already sits on this moon.", None
    if have_one:
        return False, "You already own a tower. Unanchor it first.", None
    U.take_cargo(c, KIT, 1)
    pos = new(c, c.location, moon, now)
    mat = COMMODITIES[material(pos)]["name"]
    return True, (f"🏰 **Control tower anchored** at moon {moon + 1}. Its drill will mine **{mat}** "
                  f"({MOON_RATE[material(pos)]}/h) once it has fuel: load **fuel blocks** ({FUEL_PER_HOUR}/h)."), pos


def add_fuel(c, pos: dict) -> tuple[bool, str]:
    n = c.cargo.get(FUEL, 0)
    if not n:
        return False, "You have no fuel blocks in your hold."
    U.take_cargo(c, FUEL, n)
    pos["fuel"] += n
    return True, f"⛽ Loaded **{n:,} fuel blocks**. Online until <t:{int(fuel_until(pos))}:f>."


def store_all(c, pos: dict) -> tuple[bool, str]:
    if not c.cargo:
        return False, "Your hold is empty."
    room = HANGAR_M3 - hangar_volume(pos)
    moved = []
    for item, n in list(c.cargo.items()):
        if item == FUEL:
            continue
        k = min(n, int(room / COMMODITIES[item]["vol"] + 1e-9))
        if k <= 0:
            continue
        U.take_cargo(c, item, k)
        pos["hangar"][item] = pos["hangar"].get(item, 0) + k
        room -= k * COMMODITIES[item]["vol"]
        moved.append(f"{k:,} {COMMODITIES[item]['name']}")
    if not moved:
        return False, "The tower hangar is full (or you only carry fuel: load that with ⛽)."
    return True, "📦 Stored " + ", ".join(moved) + " in the tower hangar."


def take(c, pos: dict, item: str | None = None) -> tuple[bool, str]:
    if not U.active_ship(c):
        return False, "You need a ship."
    got = []
    for i, n in list(pos["hangar"].items()):
        if item and i != item:
            continue
        k = U.add_cargo(c, i, n)
        if k:
            got.append(f"{k:,} {COMMODITIES[i]['name']}")
            pos["hangar"][i] = n - k
            if not pos["hangar"][i]:
                del pos["hangar"][i]
    if not got:
        return False, "Nothing to take, or your hold is full."
    return True, "📦 Loaded " + ", ".join(got) + "."


def clone_here(c, pos: dict, pos_id: int, cost: int) -> tuple[bool, str]:
    if not online(pos):
        return False, "The clone bay needs power: fuel the tower first."
    if c.gold < cost:
        return False, f"Growing a clone costs **{cost} Cr**; you have {c.gold:,}."
    c.gold -= cost
    c.clone["pos"] = {"id": pos_id, "system": pos["system"], "site": f"moon:{pos['moon']}"}
    return True, (f"🧬 Clone grown in your tower's clone bay ({cost} Cr). While the tower is online "
                  f"you wake up here when you die. Self-destructing still sends you to known space.")


def unanchor(c, pos: dict) -> tuple[bool, str]:
    if pos["hangar"]:
        return False, "Empty the tower hangar first."
    if U.cargo_free(c) < COMMODITIES[KIT]["vol"]:
        return False, "You need 1,000 m³ free to carry the kit."
    U.add_cargo(c, KIT, 1)
    fuel = int(pos["fuel"])
    if fuel:
        fuel = U.add_cargo(c, FUEL, fuel)
    if (c.clone.get("pos") or {}).get("id") == pos.get("id"):
        c.clone.pop("pos", None)
    return True, f"🏰 Tower unanchored and packed into your hold{f' with {fuel:,} fuel blocks' if fuel else ''}."
