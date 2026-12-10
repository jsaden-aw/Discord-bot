"""Player structures in wormhole space: Outposts, Citadels and Fortresses, anchored at a moon (one per moon; a
pilot can own as many as they like, all over J-space).

- **Outpost** (small): a hangar and 1 add-on slot. You manage it from space at its moon.
- **Citadel** (medium) and **Fortress** (large): real stations. Pilots dock (public: anyone; private: only the
  owner), keep things in station storage, run industry and refine there, and build titans. More add-on slots.

A structure burns fuel blocks every hour (more for bigger ones and for every add-on). While it has fuel it's
**online** and its add-ons work; out of fuel, the add-ons stop (you can still dock and reach your storage).

Add-ons are cargo items (built from blueprints) that you fit while you're at the structure:
- Moon Drill: mines the moon's material into the structure hangar (moon materials exist nowhere else).
- Gas Siphon: harvests the system's gas into the hangar.
- Hangar Bay: more hangar space.
- Clone Bay: hold your clone here (you wake up at the structure when you die, while it's online).
- Refinery Array (Citadel+): a refinery that beats any NPC station's yield.
- Manufacturing Array (Citadel+): industry with fewer materials and faster jobs; titans are only built at a Citadel
  or Fortress with one.
- Research Lab (Citadel+): faster copying, research and invention, and better invention odds.

Defenses (weapons, shields, rigs, gas to power them) and Sleeper raids come in a later update; the slot counts are
already set. A structure is a plain dict (game/db.py keeps them). Docking stations are registered in
data.STATIONS as "pos<id>" so every station feature (storage, industry, refining, the station screen) works there.
"""
import random
import time

from . import jspace as J
from . import universe as U
from .data import COMMODITIES, STATIONS

KIT = "tower_kit"  # the Outpost kit (the old Control Tower Kit)
FUEL = "fuel_blocks"
MOON_RATE = {"lunar_silicates": 10, "cobaltine": 6, "moon_ichor": 4, "voidglass": 3, "neutronium": 2}  # units an hour, online
SIPHON_RATE = {"hollow_gas": 30, "ember_haze": 20, "veil_mist": 12, "dusk_plasma": 8, "aether_vapor": 5}  # units an hour, split across the system's gases

SIZES = {
    "outpost": {"name": "Outpost", "kit": "tower_kit", "slots": 1, "defense": 2, "rigs": 1, "dock": False,
                "fuel": 3, "hangar": 20_000},
    "citadel": {"name": "Citadel", "kit": "citadel_kit", "slots": 3, "defense": 5, "rigs": 2, "dock": True,
                "fuel": 6, "hangar": 60_000},
    "fortress": {"name": "Fortress", "kit": "fortress_kit", "slots": 6, "defense": 10, "rigs": 3, "dock": True,
                 "fuel": 12, "hangar": 200_000},
}
ADDON_FUEL = 1  # extra fuel blocks an hour per add-on
ADDONS = {
    "moon_drill": {"name": "Moon Drill", "item": "addon_moon_drill", "emoji": "⛏️", "big": False,
                   "desc": "Mines the moon's material into the hangar"},
    "gas_siphon": {"name": "Gas Siphon", "item": "addon_gas_siphon", "emoji": "🌫️", "big": False,
                   "desc": "Harvests this system's gas into the hangar"},
    "hangar": {"name": "Hangar Bay", "item": "addon_hangar", "emoji": "🏬", "big": False,
               "desc": "+50% hangar space"},
    "clone_bay": {"name": "Clone Bay", "item": "addon_clone_bay", "emoji": "🧬", "big": False,
                  "desc": "Hold your clone here"},
    "refinery": {"name": "Refinery Array", "item": "addon_refinery", "emoji": "🔥", "big": True,
                 "desc": "Refine here at +15% yield over any NPC station"},
    "factory": {"name": "Manufacturing Array", "item": "addon_factory", "emoji": "🏭", "big": True,
                "desc": "Industry: -10% materials, -20% build time; titans can be built here"},
    "lab": {"name": "Research Lab", "item": "addon_lab", "emoji": "🔬", "big": True,
            "desc": "Science: -25% copy, research and invention time, +10% invention odds"},
    "generator": {"name": "Wormhole Generator", "item": "addon_wh_generator", "emoji": "🌀", "big": True,
                  "desc": "Opens a wormhole to the kind of space you choose (1 h to spin up)"},
}
GEN_KINDS = {"k": "known space", "j": "wormhole space"}  # the system (and its security or class) is random
GEN_CHARGE_HOURS = 1  # spinning up
GEN_OPEN_HOURS = 16  # how long the wormhole stays open
GEN_GAS, GEN_GAS_COST = "veil_mist", 80  # from the structure hangar, per wormhole
GEN_FUEL = 60  # fuel blocks from the structure's tank
GEN_MAX_SIZE = 4  # takes battleships and freighters, wherever it goes (not capitals)
REFINE_BONUS = 0.15
FACTORY_MATS, FACTORY_TIME = 0.10, 0.20
LAB_TIME, LAB_INVENT = 0.25, 0.10
LEGACY_ADDONS = ["moon_drill", "clone_bay"]  # what towers anchored before structures had built in


# ---------------------------------------------------------------- what a structure is
def size(t: dict) -> dict:
    return SIZES[t.get("size", "outpost")]


def addons(t: dict) -> list[str]:
    return t.get("addons", LEGACY_ADDONS) if "size" not in t else t.get("addons", [])


def has(t: dict, addon: str) -> bool:
    return addon in addons(t)


def name(t: dict) -> str:
    return t.get("name") or f"{t.get('owner_name', 'Someone')}'s {size(t)['name']}"


def station_id(t: dict) -> str:
    return f"pos{t['id']}"


def new(c, system_id: str, moon: int, now: float, kind: str = "outpost") -> dict:
    return {"owner": c.user_id, "owner_name": c.name, "system": system_id, "moon": moon, "fuel": 0,
            "hangar": {}, "frac": {}, "updated": now, "anchored": now, "size": kind, "addons": [], "public": False}


def material(pos: dict) -> str:
    return J.JSYS[pos["system"]]["moons"][pos["moon"]]


def gases(pos: dict) -> list[str]:
    return list(J.JSYS[pos["system"]].get("gases", []))


def hangar_m3(pos: dict) -> int:
    return int(size(pos)["hangar"] * (1.5 if has(pos, "hangar") else 1))


def hangar_volume(pos: dict) -> float:
    return sum(COMMODITIES[i]["vol"] * n for i, n in pos["hangar"].items())


def fuel_rate(pos: dict) -> float:
    """Fuel blocks an hour: the size's base, +1 per add-on, -25% per Fuel Rig."""
    base = size(pos)["fuel"] + ADDON_FUEL * len(addons(pos))
    return base * max(0.25, 1 - 0.25 * pos.get("rigs", []).count("fuel"))


def under_siege(pos: dict) -> bool:
    """Reinforced by Sleepers: add-ons and services are offline until the raid is beaten."""
    return pos.get("raid", {}).get("state") == "reinforced"


def settle(pos: dict, now: float) -> None:
    """Burn fuel and run the drill and siphon for the time that passed."""
    hours = max(0.0, (now - pos["updated"]) / 3600)
    online_h = min(hours, pos["fuel"] / fuel_rate(pos))
    pos["fuel"] = round(max(0.0, pos["fuel"] - online_h * fuel_rate(pos)), 4)
    rates = {}
    if under_siege(pos):
        pass
    elif has(pos, "moon_drill"):
        rates[material(pos)] = MOON_RATE[material(pos)]
    if has(pos, "gas_siphon") and gases(pos) and not under_siege(pos):
        for g in gases(pos):
            rates[g] = rates.get(g, 0) + SIPHON_RATE.get(g, 10) / len(gases(pos))
    frac = pos["frac"] if isinstance(pos.get("frac"), dict) else {}
    for item, rate in rates.items():
        room = (hangar_m3(pos) - hangar_volume(pos)) / COMMODITIES[item]["vol"]
        units = frac.get(item, 0.0) + online_h * rate
        whole = int(max(0, min(units, room)))
        if whole:
            pos["hangar"][item] = pos["hangar"].get(item, 0) + whole
        frac[item] = min(1.0, units - whole) if whole < room else 0.0
    pos["frac"] = frac
    pos["updated"] = now


def fuel_left(pos: dict, now: float) -> float:
    return max(0.0, pos["fuel"] - max(0.0, now - pos["updated"]) / 3600 * fuel_rate(pos))


def online(pos: dict, now: float | None = None) -> bool:
    return (pos["fuel"] if now is None else fuel_left(pos, now)) > 1e-6


def fuel_until(pos: dict) -> float:
    return pos["updated"] + pos["fuel"] / fuel_rate(pos) * 3600


# ---------------------------------------------------------------- docking stations (Citadels and Fortresses)
def services(pos: dict) -> list[str]:
    out = []
    if has(pos, "refinery"):
        out.append("refinery")
    if has(pos, "factory") or has(pos, "lab"):
        out.append("industry")
    return out


def station_services_text(pos: dict) -> list[str]:
    names = {"refinery": "🔥 refinery (+15% yield)", "industry": "🏭 industry"}
    return [names[s] for s in services(pos)]


def register(pos: dict) -> None:
    """Puts a docking structure into data.STATIONS (or takes it out if it can't be docked at), and its generated
    wormhole, if any, into the open wormholes."""
    sid = station_id(pos)
    J.GENERATED.pop(f"pos{pos['id']}", None)
    if pos.get("gen") and has(pos, "generator"):
        J.GENERATED[f"pos{pos['id']}"] = pos["gen"]
    if not size(pos)["dock"]:
        STATIONS.pop(sid, None)
        return
    j = J.JSYS[pos["system"]]
    STATIONS[sid] = {"id": sid, "name": name(pos), "owner": None, "services": services(pos), "system": pos["system"],
                     "player": pos["owner"], "player_name": pos.get("owner_name", ""), "public": bool(pos.get("public")),
                     "pos_id": pos["id"], "size": pos.get("size"), "fuel_until": fuel_until(pos),
                     "addons": list(addons(pos)), "siege": under_siege(pos),
                     "blurb": f"A player {size(pos)['name'].lower()} at moon {pos['moon'] + 1} of {j['name']}."}


def unregister(pos_id: int) -> None:
    STATIONS.pop(f"pos{pos_id}", None)
    J.GENERATED.pop(f"pos{pos_id}", None)


def generated(pos: dict, now: float) -> dict | None:
    """The structure's generated wormhole, while it's spinning up or open."""
    g = pos.get("gen")
    return g if g and has(pos, "generator") and now < g["end"] else None


def generate(pos: dict, kind: str, now: float) -> tuple[bool, str]:
    """Spin up the Wormhole Generator: in an hour, a wormhole opens from here to a random system of that kind."""
    if not has(pos, "generator"):
        return False, "This structure has no Wormhole Generator."
    if kind not in GEN_KINDS:
        return False, "Pick where it should lead."
    if not online(pos) or under_siege(pos):
        return False, "The generator needs the structure online and not under siege."
    if generated(pos, now):
        return False, "The generator is already holding a wormhole open. One at a time."
    if pos["hangar"].get(GEN_GAS, 0) < GEN_GAS_COST:
        return False, f"It needs {GEN_GAS_COST} {COMMODITIES[GEN_GAS]['name']} in the structure hangar."
    if pos["fuel"] < GEN_FUEL + fuel_rate(pos):
        return False, f"It burns {GEN_FUEL} fuel blocks: load more fuel first."
    n = pos.get("gen_n", 0) + 1
    rng = random.Random(f"gen:{pos.get('id')}:{n}")
    pool = sorted(J.KSPACE_ENDS) if kind == "k" else [j for j in sorted(J.JSYS) if j != pos["system"]]
    dest = rng.choice(pool)
    pos["hangar"][GEN_GAS] -= GEN_GAS_COST
    if not pos["hangar"][GEN_GAS]:
        del pos["hangar"][GEN_GAS]
    pos["fuel"] -= GEN_FUEL
    start = now + GEN_CHARGE_HOURS * 3600
    pos["gen_n"] = n
    pos["gen"] = {"id": f"g{pos.get('id')}-{n}", "a": pos["system"], "b": dest, "start": start,
                  "end": start + GEN_OPEN_HOURS * 3600, "static": False, "generated": True,
                  "max_size": GEN_MAX_SIZE, "owner": pos["owner"]}
    return True, (f"🌀 The generator is spinning up. In an hour a wormhole to **{J.label(dest)}** opens here, "
                  f"<t:{int(start)}:R>, and stays open for {GEN_OPEN_HOURS} hours. It takes ships up to "
                  f"{J.SIZE_NAMES[GEN_MAX_SIZE]}. Anyone in this system can see it.")


def station_online(st: dict, now: float | None = None) -> bool:
    return (now or time.time()) < st.get("fuel_until", 0) and not st.get("siege")


def bonus(c, kind: str) -> float:
    """The add-on bonus at the player station you're docked at (0 elsewhere, or offline)."""
    st = U.station(c)
    if not st or not st.get("pos_id") or not station_online(st):
        return 0.0
    have = st.get("addons", [])
    return {"refine": REFINE_BONUS if "refinery" in have else 0.0,
            "mats": FACTORY_MATS if "factory" in have else 0.0,
            "build_time": FACTORY_TIME if "factory" in have else 0.0,
            "science_time": LAB_TIME if "lab" in have else 0.0,
            "invent": LAB_INVENT if "lab" in have else 0.0,
            "capital": 1.0 if "factory" in have else 0.0}[kind]


def can_dock(c, st: dict) -> str | None:
    """Why c can't dock at this player station, or None."""
    if st.get("player") and not st.get("public") and st["player"] != c.user_id:
        return f"**{st['name']}** is private: only {st.get('player_name') or 'its owner'} can dock."
    return None


# ---------------------------------------------------------------- what pilots do
def anchor(c, moon: int, now: float, taken: bool, kind: str = "outpost") -> tuple[bool, str, dict | None]:
    """Anchor a structure at the moon you're at. taken: another structure is on this moon."""
    if kind not in SIZES:
        return False, "No such structure.", None
    kit = SIZES[kind]["kit"]
    if not J.is_j(c.location):
        return False, "Structures can only be anchored in wormhole space.", None
    if c.site != f"moon:{moon}":
        return False, "Warp to the moon first.", None
    if c.cargo.get(kit, 0) < 1:
        return False, f"You need a **{COMMODITIES[kit]['name']}** in your hold.", None
    if taken:
        return False, "Someone's structure already sits on this moon.", None
    U.take_cargo(c, kit, 1)
    pos = new(c, c.location, moon, now, kind)
    s = SIZES[kind]
    return True, (f"🏰 **{s['name']} anchored** at moon {moon + 1}. Load **fuel blocks** to bring it online "
                  f"({fuel_rate(pos)}/h, +{ADDON_FUEL}/h per add-on) and fit add-ons ({s['slots']} slot"
                  f"{'s' if s['slots'] != 1 else ''})." + (" Pilots can dock here once it's up: it starts private."
                                                            if s["dock"] else "")), pos


def fit_addon(c, pos: dict, addon: str) -> tuple[bool, str]:
    a = ADDONS.get(addon)
    if not a:
        return False, "No such add-on."
    if has(pos, addon):
        return False, f"This structure already has a {a['name']}."
    if a["big"] and not size(pos)["dock"]:
        return False, f"A {a['name']} needs a Citadel or a Fortress."
    if len(addons(pos)) >= size(pos)["slots"]:
        return False, f"All {size(pos)['slots']} add-on slots are full. Remove one first."
    if not U.take_cargo(c, a["item"], 1):
        if c.docked and c.stash.get(c.docked, {}).get(a["item"], 0) > 0:  # stored in this station
            c.stash[c.docked][a["item"]] -= 1
            if not c.stash[c.docked][a["item"]]:
                del c.stash[c.docked][a["item"]]
        else:
            return False, f"You need a **{COMMODITIES[a['item']]['name']}** in your hold."
    pos["addons"] = addons(pos) + [addon]
    pos["size"] = pos.get("size", "outpost")
    return True, f"{a['emoji']} Fitted the **{a['name']}**. It uses {ADDON_FUEL} more fuel block an hour."


def remove_addon(pos: dict, addon: str) -> tuple[bool, str]:
    if not has(pos, addon):
        return False, "That add-on isn't fitted."
    pos["size"] = pos.get("size", "outpost")
    pos["addons"] = [a for a in addons(pos) if a != addon]
    if addon == "generator":
        pos.pop("gen", None)  # its wormhole collapses
    item = ADDONS[addon]["item"]
    pos["hangar"][item] = pos["hangar"].get(item, 0) + 1
    return True, f"Removed the **{ADDONS[addon]['name']}**: it's in the structure hangar."


def set_public(pos: dict, public: bool) -> tuple[bool, str]:
    if not size(pos)["dock"]:
        return False, "Only Citadels and Fortresses can be docked at."
    pos["public"] = bool(public)
    return True, ("🔓 **Public:** any pilot can dock here." if public else "🔒 **Private:** only you can dock here.")


def rename(pos: dict, new_name: str) -> tuple[bool, str]:
    new_name = " ".join(new_name.split())[:40]
    if len(new_name) < 3:
        return False, "Names need at least 3 characters."
    pos["name"] = new_name
    return True, f"Renamed to **{new_name}**."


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
    room = hangar_m3(pos) - hangar_volume(pos)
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
        return False, "The structure hangar is full (or you only carry fuel: load that with ⛽)."
    return True, "📦 Stored " + ", ".join(moved) + " in the structure hangar."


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
    if not has(pos, "clone_bay"):
        return False, "This structure has no Clone Bay add-on."
    if not online(pos):
        return False, "The clone bay needs power: fuel the structure first."
    if c.gold < cost:
        return False, f"Growing a clone costs **{cost} Cr**; you have {c.gold:,}."
    c.gold -= cost
    c.clone["pos"] = {"id": pos_id, "system": pos["system"], "site": f"moon:{pos['moon']}"}
    return True, (f"🧬 Clone grown in the clone bay ({cost} Cr). While the structure is online "
                  f"you wake up here when you die. Self-destructing still sends you to known space.")


def unanchor(c, pos: dict, someone_docked: bool = False) -> tuple[bool, str]:
    kit = size(pos)["kit"]
    if pos["hangar"]:
        return False, "Empty the structure hangar first."
    if addons(pos) and "size" in pos:
        return False, "Remove its add-ons first (they go into the hangar: take them out too)."
    if pos.get("defenses"):
        return False, "Remove its defenses first (they go into the hangar: take them out too)."
    if pos.get("raid", {}).get("state") in ("warned", "reinforced"):
        return False, "Sleepers are coming for it: you can't pack up with a raid on the way. Beat the raid first."
    if someone_docked:
        return False, "Pilots are docked here, or still keep things here. They have to leave first."
    if U.cargo_free(c) < COMMODITIES[kit]["vol"]:
        return False, f"You need {COMMODITIES[kit]['vol']:,} m³ free to carry the kit."
    U.add_cargo(c, kit, 1)
    fuel = int(pos["fuel"])
    if fuel:
        fuel = U.add_cargo(c, FUEL, fuel)
    if (c.clone.get("pos") or {}).get("id") == pos.get("id"):
        c.clone.pop("pos", None)
    return True, (f"🏰 {size(pos)['name']} unanchored and packed into your hold"
                  f"{f' with {fuel:,} fuel blocks' if fuel else ''}.")
