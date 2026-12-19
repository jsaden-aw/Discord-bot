"""🌍 Planetary colonies: claim a planet, set up extractors, and its output flows into a station hangar on its own.

Every system has two or three planets. Fly to one and press Claim: the colony is yours alone (anyone else can claim
the same planet for themselves; nobody gets in anyone's way). A colony has extractors, each pulling one of the
planet's two raw materials out of the ground, and can get a processing plant that turns matched pairs of them into
a finished trade good worth more and taking less room.

Everything it makes is delivered to a station of your choice in the same system, into your hangar there (where the
market and industry can use it). The more dangerous the system, the more it makes: low-sec ×2 and null-sec ×3,
like fight pay. Extractor programs run for five days; then the colony waits until you press Restart (from
anywhere), so a colony keeps going as long as you check in now and then.

How many colonies you can run grows with your 🏭 Industry rank: one, then one more at ranks 3, 6 and 9.
"""
import hashlib
import time

from .data import COMMODITIES, STATIONS, SYSTEMS

# planet type -> name, emoji, its two raw materials, and what its processing plant makes from them
TYPES = {
    "barren": {"name": "Barren", "emoji": "🪨", "raw": ("base_metals", "silicates"), "product": "alloy_plating"},
    "lava": {"name": "Lava", "emoji": "🌋", "raw": ("heavy_elements", "base_metals"), "product": "superconductors"},
    "ocean": {"name": "Ocean", "emoji": "🌊", "raw": ("biomass", "coolant_ice"), "product": "bio_serum"},
    "ice": {"name": "Ice", "emoji": "❄️", "raw": ("coolant_ice", "silicates"), "product": "cryo_compound"},
    "gas": {"name": "Gas giant", "emoji": "🌪️", "raw": ("volatile_gas", "silicates"), "product": "fuel_cells"},
    "temperate": {"name": "Temperate", "emoji": "🌍", "raw": ("biomass", "volatile_gas"), "product": "polymer_resin"},
}
ROMAN = ("I", "II", "III", "IV")

RATE = 5  # raw units an extractor makes an hour in high-sec (×2 low-sec, ×3 null-sec)
MAX_EXTRACTORS = 6  # a new colony starts with two, one on each raw material
PROGRAM_HOURS = 120  # extractors run this long, then wait for Restart
SETTLE_EVERY = 600  # seconds: output is worked out at most this often
CLAIM_COST, EXTRACTOR_COST, PLANT_COST = 60_000, 24_000, 75_000  # high-sec; ×2 low-sec, ×3 null-sec


def _unit(*key) -> float:
    h = hashlib.sha256(":".join(map(str, key)).encode()).digest()
    return int.from_bytes(h[:4], "big") / 2 ** 32


def danger(system_id: str) -> int:
    """How much more a colony makes (and costs) here: high-sec 1, low-sec 2, null-sec 3."""
    sec = SYSTEMS[system_id].get("sec", 0)
    return 1 if sec >= 0.5 else 2 if sec > 0 else 3


def danger_label(system_id: str) -> str:
    return {1: "high-sec ×1", 2: "low-sec ×2", 3: "null-sec ×3"}[danger(system_id)]


def planets(system_id: str) -> list[dict]:
    """This system's planets (the same for everyone, always): {i, id, name, type}."""
    if system_id not in SYSTEMS:
        return []
    n = 2 + (_unit("planets", system_id) > 0.5)
    kinds = list(TYPES)
    out = []
    for i in range(n):
        kind = kinds[int(_unit("planet", system_id, i) * len(kinds))]
        out.append({"i": i, "id": f"{system_id}:{i}", "name": f"{SYSTEMS[system_id]['name']} {ROMAN[i]}", "type": kind})
    return out


def planet(pid: str) -> dict | None:
    sys_id, _, i = pid.rpartition(":")
    return next((p for p in planets(sys_id) if str(p["i"]) == i), None)


def sites_here(system_id: str, c=None) -> list[dict]:
    """Planets in the warp list (🌍 marks the ones you've colonized)."""
    mine = colonies(c) if c is not None else {}
    out = []
    for p in planets(system_id):
        t = TYPES[p["type"]]
        out.append({"id": f"world:{p['i']}", "kind": "world", "name": f"{p['name']} ({t['name']})"
                    + (" · your colony" if p["id"] in mine else ""), "planet": p["id"], "ptype": p["type"]})
    return out


def colonies(c) -> dict:
    return c.flags.setdefault("colonies", {})


def max_colonies(c) -> int:
    from .professions import prof
    return 1 + prof(c, "industry")["level"] // 3


def stations_in(system_id: str) -> list[dict]:
    return [st for st in SYSTEMS[system_id]["stations"]]


def at_planet(c, now: float | None = None) -> dict | None:
    """The planet you're sitting at in space, if any."""
    if c.docked or c.transit or not c.site or not str(c.site).startswith("world:") or c.location not in SYSTEMS:
        return None
    return planet(f"{c.location}:{str(c.site).split(':', 1)[1]}")


def rates(col: dict) -> dict[str, float]:
    """What a colony makes an hour, by item, right now (while its program runs)."""
    t = TYPES[col["type"]]
    mult = danger(col["sys"])
    a = col["ext"].count(0) * RATE * mult
    b = col["ext"].count(1) * RATE * mult
    out = {}
    if col.get("plant"):
        pairs = min(a, b)
        if pairs:
            out[t["product"]] = pairs
        a, b = a - pairs, b - pairs
    if a:
        out[t["raw"][0]] = a
    if b:
        out[t["raw"][1]] = b
    return out


def value_per_hour(col: dict) -> int:
    return round(sum(COMMODITIES[i]["price"] * n for i, n in rates(col).items()))


def claim_cost(system_id: str) -> int:
    return CLAIM_COST * danger(system_id)


def extractor_cost(col: dict) -> int:
    return EXTRACTOR_COST * danger(col["sys"])


def plant_cost(col: dict) -> int:
    return PLANT_COST * danger(col["sys"])


def claim(c, station_id: str, now: float | None = None) -> tuple[bool, str]:
    now = time.time() if now is None else now
    p = at_planet(c, now)
    if not p:
        return False, "Warp to a planet first."
    from . import universe as U
    if not U.active_ship(c):
        return False, "You need a ship to set a colony down."
    mine = colonies(c)
    if p["id"] in mine:
        return False, f"**{p['name']}** is already your colony."
    if len(mine) >= max_colonies(c):
        return False, (f"You can run **{max_colonies(c)}** colon{'y' if max_colonies(c) == 1 else 'ies'} at your 🏭 Industry "
                       "rank. Raise it (ranks 3, 6 and 9 each allow one more), or abandon one.")
    if station_id not in [st["id"] for st in stations_in(c.location)]:
        return False, "Pick a station in this system for the colony to deliver to."
    cost = claim_cost(c.location)
    if c.gold < cost:
        return False, f"Setting up a colony here costs **{cost:,} Cr**; you have {c.gold:,}."
    c.gold -= cost
    from . import quests as Q
    Q.note(c, "colony")
    t = TYPES[p["type"]]
    mine[p["id"]] = {"sys": c.location, "type": p["type"], "name": p["name"], "station": station_id,
                     "ext": [0, 1], "plant": False,
                     "since": now, "until": now + PROGRAM_HOURS * 3600, "carry": {}, "made": {}, "told": False}
    return True, (f"🌍 **{p['name']}** is your colony! Two extractors are pulling {COMMODITIES[t['raw'][0]]['name']} and "
                  f"{COMMODITIES[t['raw'][1]]['name']} out of the ground, and everything goes to your hangar at "
                  f"**{STATIONS[station_id]['name']}**. Add extractors or a processing plant from 🌍 Colonies.")


def _get(c, pid: str) -> dict | None:
    return colonies(c).get(pid)


def settle(c, now: float | None = None, force: bool = False) -> str | None:
    """Deliver what every colony made since last time. Returns a note when a program has just run out."""
    now = time.time() if now is None else now
    notes = []
    for pid, col in colonies(c).items():
        if not force and now - col["since"] < SETTLE_EVERY:
            continue
        end = min(now, col["until"])
        hours = max(0.0, (end - col["since"]) / 3600)
        if hours > 0:
            for item, per_hour in rates(col).items():
                got = col["carry"].get(item, 0.0) + per_hour * hours
                whole = int(got)
                col["carry"][item] = got - whole
                if whole:
                    hangar = c.stash.setdefault(col["station"], {})
                    hangar[item] = hangar.get(item, 0) + whole
                    col["made"][item] = col["made"].get(item, 0) + whole
        col["since"] = now
        if now >= col["until"] and not col.get("told"):
            col["told"] = True
            notes.append(f"🌍 Your colony on **{col['name']}** has finished its program: press Restart in 🌍 Colonies "
                         "to get it going again.")
    return "\n".join(notes) or None


def _changed(c, col: dict, now: float) -> None:
    """Settle up before anything about a colony changes, so the old setup is paid out first."""
    settle(c, now, force=True)


def restart(c, pid: str, now: float | None = None) -> tuple[bool, str]:
    now = time.time() if now is None else now
    col = _get(c, pid)
    if not col:
        return False, "That isn't one of your colonies."
    _changed(c, col, now)
    col["until"], col["told"] = now + PROGRAM_HOURS * 3600, False
    return True, f"🔄 **{col['name']}** is running again for {PROGRAM_HOURS // 24} days."


def set_extractor(c, pid: str, n: int, which: int, now: float | None = None) -> tuple[bool, str]:
    now = time.time() if now is None else now
    col = _get(c, pid)
    if not col or not 0 <= n < len(col["ext"]) or which not in (0, 1):
        return False, "No such extractor."
    _changed(c, col, now)
    col["ext"][n] = which
    item = TYPES[col["type"]]["raw"][which]
    return True, f"⛏️ Extractor {n + 1} on **{col['name']}** now pulls **{COMMODITIES[item]['name']}**."


def buy_extractor(c, pid: str, now: float | None = None) -> tuple[bool, str]:
    now = time.time() if now is None else now
    col = _get(c, pid)
    if not col:
        return False, "That isn't one of your colonies."
    if len(col["ext"]) >= MAX_EXTRACTORS:
        return False, f"**{col['name']}** already has the most extractors a colony can run ({MAX_EXTRACTORS})."
    cost = extractor_cost(col)
    if c.gold < cost:
        return False, f"An extractor here costs **{cost:,} Cr**; you have {c.gold:,}."
    _changed(c, col, now)
    c.gold -= cost
    a, b = col["ext"].count(0), col["ext"].count(1)
    col["ext"].append(0 if a <= b else 1)  # keeps the two raws even, so a plant has pairs to work with
    return True, f"⛏️ Extractor {len(col['ext'])} is up on **{col['name']}** (−{cost:,} Cr)."


def buy_plant(c, pid: str, now: float | None = None) -> tuple[bool, str]:
    now = time.time() if now is None else now
    col = _get(c, pid)
    if not col:
        return False, "That isn't one of your colonies."
    if col.get("plant"):
        return False, f"**{col['name']}** already has a processing plant."
    cost = plant_cost(col)
    if c.gold < cost:
        return False, f"A processing plant here costs **{cost:,} Cr**; you have {c.gold:,}."
    _changed(c, col, now)
    c.gold -= cost
    col["plant"] = True
    product = COMMODITIES[TYPES[col["type"]]["product"]]["name"]
    return True, f"🏭 **{col['name']}** has a processing plant: every pair of raw materials becomes **{product}** (−{cost:,} Cr)."


def set_station(c, pid: str, station_id: str, now: float | None = None) -> tuple[bool, str]:
    now = time.time() if now is None else now
    col = _get(c, pid)
    if not col:
        return False, "That isn't one of your colonies."
    if station_id not in [st["id"] for st in stations_in(col["sys"])]:
        return False, "Deliveries can only go to a station in the colony's system."
    _changed(c, col, now)
    col["station"] = station_id
    return True, f"📦 **{col['name']}** now delivers to **{STATIONS[station_id]['name']}**."


def abandon(c, pid: str, now: float | None = None) -> tuple[bool, str]:
    now = time.time() if now is None else now
    col = _get(c, pid)
    if not col:
        return False, "That isn't one of your colonies."
    _changed(c, col, now)
    colonies(c).pop(pid)
    return True, f"🏳️ You've abandoned your colony on **{col['name']}** (what it made is still in your hangar)."


def summary(c, pid: str, now: float | None = None) -> dict:
    """Everything the screens show about one colony."""
    now = time.time() if now is None else now
    col = colonies(c)[pid]
    t = TYPES[col["type"]]
    running = now < col["until"]
    return {"id": pid, "name": col["name"], "type": col["type"], "type_name": t["name"], "emoji": t["emoji"],
            "system": SYSTEMS[col["sys"]]["name"], "sys": col["sys"], "danger": danger(col["sys"]),
            "danger_label": danger_label(col["sys"]), "station": col["station"],
            "station_name": STATIONS[col["station"]]["name"], "running": running, "until": col["until"],
            "raw": [{"id": r, "name": COMMODITIES[r]["name"]} for r in t["raw"]],
            "product": {"id": t["product"], "name": COMMODITIES[t["product"]]["name"]},
            "ext": list(col["ext"]), "max_ext": MAX_EXTRACTORS, "plant": bool(col.get("plant")),
            "rates": {COMMODITIES[i]["name"]: n for i, n in rates(col).items()} if running else {},
            "value": value_per_hour(col) if running else 0,
            "made": {COMMODITIES[i]["name"]: n for i, n in col["made"].items()},
            "ext_cost": extractor_cost(col), "plant_cost": plant_cost(col),
            "stations": [{"id": st["id"], "name": st["name"]} for st in stations_in(col["sys"])]}
