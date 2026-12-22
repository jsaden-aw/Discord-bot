"""The wider Reach: where you are, ships, travel, the market, mining, refining, industry, wormholes and politics.

Inside a system you're either docked at a station or out in space at a site (a station, a gate, a belt, an
anomaly, a combat site or a wormhole signature). Jumping into a system drops you at its gate, not a station.

Everything here works on a Character and plain numbers (times are Unix seconds passed in as `now`), so it
can be tested without Discord. Functions that change something return (ok, message).
"""
import hashlib
import math
import random
import zlib
from collections import deque

from .data import (WEAPON_VS, BLUEPRINTS, COMMODITIES, ENEMIES, FACTIONS, HULLS, INVENT_BASE, INVENT_CORES, INVENT_FEE, INVENT_PER_LEVEL, ITEMS,
                   PARTS, STATIONS, SYSTEMS, WORMHOLE, invent_runs)
from . import jspace as J
from . import market as M
from .professions import earn_pp, perk, practice

HOME = "teshra"  # where every pilot starts
FUEL_PER_JUMP = 20  # credits per gate jump
SALES_TAX = 0.04  # see game/market.py for spreads, broker fees and how prices move
OLD_RUN_UNITS = 300  # a timed mining run from before the mining mini-game paid at most this (at mining power 1)
LOWSEC = 0.5  # below this security, dying costs you your cargo
WORMHOLE_REWARD = 3.0  # fight pay inside wormholes
# Security bands: the lowest enemy level of any fight there, and what fights there pay (times high-sec).
BAND_FLOOR = {"high": 0, "low": 20, "null": 30, "wh": 40}
BAND_PAY = {"high": 1.0, "low": 2.0, "null": 3.0, "wh": WORMHOLE_REWARD}
NO_SHIP_SALVAGE = 0.5  # without a ship, loot is sold on the spot at this share of its base price
BUYABLE = ("trade", "mineral")  # stations sell these; ore and salvage can only be sold
DOCK_BAN = -5  # at this standing or worse, a faction's stations won't let you dock
GOOD_STANDING = 2  # faction perks (see factions.json) need at least this
STANDING_CAP = 10
DOCK_FEE = 10_000  # 🛃 Cr per point of bad standing to be let in anyway (1,000 per -0.1)
REPARATION = 50_000  # 🏛️ Cr per +1 standing paid as reparations at that faction's stations (5,000 per +0.1), up to 0
ANOMALY_PAY = 1.6  # combat anomalies pay this times a merc contract
ORE_POCKET = 2.0  # mining multiplier in an ore anomaly
WRECK_MINUTES = 120  # a wreck floats this long before it breaks up
WRECK_CHANCE = 0.5  # each cargo stack has this chance to survive (in part) in your wreck
AMBUSH_RATE = 0.015  # mini-games: threat added per action at 0.0 security (scaled by (1 - sec)²)
GATE_CAMP = 0.3  # chance of a gate camp jumping into a 0.0 system (scaled by (1 - sec)²)


# ---------------------------------------------------------------- where you are
def in_wormhole(c) -> bool:
    return c.location.startswith("wh-")


def system(c) -> dict:
    """The system you're in. J-space systems (game/jspace.py) get their class's level and gas clouds."""
    if in_wormhole(c):
        j = J.JSYS.get(c.location) or J.JSYS["wh-j01"]  # (old saves are moved out by check_collapse)
        d = dict(WORMHOLE)
        d.update(id=j["id"], name=j["name"], wh_class=j["cls"], stations=[], sites=[], anomalies=0, level=j["level"],
                 gates=[], exports=[], imports=[], wormholes=0, belts=list(j["gases"]))
        return d
    return SYSTEMS.get(c.location) or SYSTEMS[HOME]


def station(c) -> dict | None:
    """The station you're docked at."""
    return STATIONS.get(c.docked) if c.docked else None


def has_service(c, service: str) -> bool:
    st = station(c)
    if st and st.get("pos_id"):  # a player structure: its add-ons only work while it has fuel
        from .pos import station_online
        return service in st["services"] and station_online(st)
    from .invasion import overrun  # an overrun station has no services until it's retaken
    from .incursion import holding  # nor does any station in a system a Xeno incursion holds
    return bool(st) and service in st["services"] and not overrun(st["id"]) and not holding(st["system"])


def owner_name(owner: str | None) -> str:
    return f"{FACTIONS[owner]['emoji']} {FACTIONS[owner]['name']}" if owner else "Independent"


# ---------------------------------------------------------------- factions and standing
def standing(c, faction: str | None) -> float:
    return round(c.standing.get(faction, 0.0), 2) if faction else 0.0


def good_standing(c, faction: str | None) -> bool:
    """Enough standing for a faction's perks and hulls (Diplomacy's Ambassador lowers the bar)."""
    return bool(faction) and standing(c, faction) >= GOOD_STANDING - perk(c, "standing_req")


def triangle(faction: str) -> tuple[str, str]:
    """(the faction this one is at war with, the third faction)."""
    target = FACTIONS[faction]["target"]
    third = next(f for f in FACTIONS if f not in (faction, target))
    return target, third


def work_for(c, faction: str, amount: float) -> list[str]:
    """Standing changes for finishing a job for a faction: up with them, down with their target,
    a little up with the third faction (you just hurt its enemy). Returns lines describing the change."""
    target, third = triangle(faction)
    gain = amount * (1 + perk(c, "standing_gain"))  # Diplomacy: more standing from your work...
    loss = amount * (1 - min(0.75, perk(c, "war_tact")))  # ...and less lost with their enemy
    lines, earned = [], 0.0
    for f, d in ((faction, gain), (target, -loss), (third, gain / 3)):
        old = standing(c, f)
        c.standing[f] = round(max(-STANDING_CAP, min(STANDING_CAP, old + d)), 2)
        earned += max(0.0, c.standing[f] - old)
        arrow = "⬆️" if d > 0 else "⬇️"
        lines.append(f"{arrow} {FACTIONS[f]['emoji']} {FACTIONS[f]['short']} {d:+.2f} (now {c.standing[f]:+.2f})")
    note = practice(c, "diplomacy", earned * DIPLO_PP).strip()  # Diplomacy rank (PP only comes from jobs)
    return lines + ([note] if note else [])


def controller(influence: dict[str, float]) -> str | None:
    """The faction that controls a system: the one with the most influence there."""
    return max(influence, key=influence.get) if influence else None


# ---------------------------------------------------------------- territory: who holds the system you're in
CONTROL: dict[str, str | None] = {}  # system -> controlling faction, kept current by the database
HOME_DISCOUNT = 0.05  # friendly territory: buy this much cheaper at every station in the system...
HOME_REPAIR = 0.25  # ...and repairs cost this much less
HOSTILE_AT = -1.0  # standing at or below this with the faction holding a system: it's hostile territory
HOSTILE_CAMPS = 1.75  # hostile territory: gate camps this many times as likely...
HOSTILE_THREAT = 1.5  # ...pirates find you this much faster while mining or hacking...
HOSTILE_DOCK = -3  # ...and the holder's own stations there turn you away at this standing or worse


def control_of(system_id: str | None) -> str | None:
    if system_id in CONTROL:
        return CONTROL[system_id]
    return controller(SYSTEMS.get(system_id or "", {}).get("influence", {}))


def territory(c, system_id: str | None = None) -> str | None:
    """'home' where a faction you're in good standing with holds the system, 'hostile' where its holder dislikes
    you, else None. Wormhole space belongs to nobody."""
    sid = system_id or c.location
    if sid not in SYSTEMS:
        return None
    ctl = control_of(sid)
    if not ctl:
        return None
    if good_standing(c, ctl):
        return "home"
    if standing(c, ctl) <= HOSTILE_AT:
        return "hostile"
    return None


def territory_note(c, system_id: str | None = None) -> str:
    kind = territory(c, system_id)
    if kind == "home":
        return (f"🏠 **Friendly territory:** {HOME_DISCOUNT:.0%} off at every market and shop here, "
                f"repairs {HOME_REPAIR:.0%} cheaper.")
    if kind == "hostile":
        return ("⚠️ **Hostile territory:** the faction holding this system doesn't like you. More gate camps, "
                "pirates find you faster, and its stations may turn you away.")
    return ""


def price_discount(c, st: dict | None = None) -> float:
    """Faction stations sell cheaper to friends: 1% per standing point above 0, up to 10%. st: that station
    (default: the one you're docked at)."""
    st = st or station(c)
    if not st:
        return 0.0
    if not st["owner"]:
        return HOME_DISCOUNT if territory(c, st["system"]) == "home" else 0.0
    s = standing(c, st["owner"])
    extra = perk(c, "faction_discount") if s > 0 else 0.0  # Diplomacy: Trade Delegation
    home = HOME_DISCOUNT if territory(c, st["system"]) == "home" else 0.0
    return max(0.0, min(0.10 + extra, s / 100 + extra)) + home


INDUSTRY_STANDING = 0.05  # industry offices knock this much off job fees per standing point with their owner...
INDUSTRY_STANDING_MAX = 0.50  # ...up to half off at +10


def fee_discount(c, st: dict | None = None) -> float:
    """Job fee discount at station st (default: where you're docked). Faction offices give friends 5% off per
    standing point (up to 50%); stations in your own corp's home territory give 5% more."""
    st = st or station(c)
    if not st:
        return 0.0
    home = HOME_DISCOUNT if territory(c, st["system"]) == "home" else 0.0
    if not st["owner"]:
        return home
    s = standing(c, st["owner"])
    extra = perk(c, "faction_discount") if s > 0 else 0.0  # Diplomacy: Trade Delegation
    return min(0.6, max(0.0, min(INDUSTRY_STANDING_MAX, s * INDUSTRY_STANDING)) + extra + home)


def job_fee(c, fee: int, st: dict | None = None) -> int:
    """A station's industry fee for you, after standing discounts."""
    return max(1, round(fee * (1 - fee_discount(c, st))))


def sec_label(sec: float) -> str:
    if sec < 0:
        return "wormhole space"
    return f"{sec:.1f} {'high' if sec >= LOWSEC else 'low' if sec > 0 else 'null'}sec"


# ---------------------------------------------------------------- ships
STARTER_FIT = ["civilian_laser", "civilian_miner"]  # what Juno's Rustwing and the clone-issue Skiff come with
WEAPON_BASE = 20  # damage per hull size for hulls with no combat damage of their own (haulers, barges...)


def new_ship(hull: str, name: str | None = None, fitted: bool = False) -> dict:
    """A bare hull, like every ship you buy or build. fitted: the starter fit (Juno's ship, the clone-issue one)."""
    return {"hull": hull, "name": name or HULLS[hull]["name"], "upgrades": list(STARTER_FIT) if fitted else [],
            "rigs": [], "charges": []}


def hardpoints(hull: str) -> int:
    """How many weapons a hull can use at once: combat hulls 2 (frigate) to 6 (titan), everything else 1."""
    h = HULLS[hull]
    if "turrets" in h:
        return h["turrets"]
    return h.get("size", 1) + 1 if h.get("shape") == "frigate" else 1


# ---------------------------------------------------------------- slots: high, mid, low, rig (and charges)
# High slots: weapons and miners. Mid: shields, capacitor, propulsion, targeting, scanners. Low: armor, damage,
# cargo, warp speed. Warships get one high slot per hardpoint; the faction decides how the rest lean.
SLOT_KINDS = ("high", "mid", "low")
SLOT_ICON = {"high": "🔫", "mid": "🔵", "low": "🟠", "rig": "🔩", "charge": "💠"}
SLOT_LEAN = {"concord": 0.4, "compact": 0.6, "covenant": 0.45}  # share of a warship's other slots that are mids
NONCOMBAT_SLOTS = {  # (high, mid, low)
    "skiff": (2, 1, 1), "rustwing": (2, 1, 1), "mule": (1, 1, 2), "prospector": (2, 1, 1), "lancer": (2, 2, 1),
    "wayfinder": (1, 2, 1), "bedrock": (2, 1, 2), "maw": (3, 1, 2), "packhorse": (1, 2, 2), "atlas": (1, 1, 1),
    "siphon": (1, 2, 1), "mistcaller": (1, 2, 2), "vortex": (2, 2, 2)}


def hull_slots(hull: str) -> dict[str, int]:
    h = HULLS[hull]
    if h.get("layout"):  # role hulls set their own
        hi, mid, low = h["layout"]
    elif h.get("base", hull) in NONCOMBAT_SLOTS or not h.get("faction"):
        hi, mid, low = NONCOMBAT_SLOTS.get(h.get("base", hull), (1, 1, 1))
    else:
        other = 2 + h.get("size", 1)
        mid = int(other * SLOT_LEAN.get(h["faction"], 0.5) + 0.5)
        hi, low = hardpoints(hull), other - mid
    return {"high": hi, "mid": mid, "low": low}


for _h in HULLS:
    HULLS[_h]["slots"].update(hull_slots(_h))
    HULLS[_h]["slots"]["upgrade"] = sum(HULLS[_h]["slots"][k] for k in SLOT_KINDS)


QUEST_FREE_LICENSE = 1000  # LP: a story ship needs no license if its base hull's node costs this or less


def _quest_hull_licenses() -> None:
    from .professions import SHIP_TREE
    frigate = {h["faction"]: h["license"] for h in HULLS.values()
               if h.get("faction") and h.get("size") == 1 and not h.get("quest") and h.get("license")}
    for h in HULLS.values():
        if h.get("flagship"):  # ⭐ a flagship or relic ship needs only its faction's frigate license (none: WREN's)
            h["license"] = frigate.get(h.get("faction"))
            continue
        if h.get("quest") and h.get("license"):
            node = next((k for k, n in SHIP_TREE.nodes.items() if n.get("passive", {}).get(h["license"])), None)
            if node is None or SHIP_TREE.cost(node) <= QUEST_FREE_LICENSE:
                h["license"] = None


_quest_hull_licenses()


def part_slot(pid: str) -> str:
    p = PARTS[pid]
    return p.get("slot") or ("rig" if p["type"] == "rig" else "low")


def fit_key(pid: str) -> str:
    """Which list on the ship a part sits in."""
    return {"rig": "rigs", "charge": "charges"}.get(PARTS[pid]["type"], "upgrades")


def slots_used(ship: dict) -> dict[str, int]:
    used = {k: 0 for k in SLOT_KINDS}
    for p in ship["upgrades"]:
        if p in PARTS:
            used[part_slot(p)] += 1
    return used


def _role_power(ship: dict, role: str) -> list[float]:
    return sorted((PARTS[p].get("power", 0) for p in ship["upgrades"] if PARTS[p].get("role") == role), reverse=True)


def weapon_mix(ship: dict | None) -> tuple[float, dict, dict]:
    """(firepower, mix, vs) of a ship's weapons. firepower: share of the hull's damage they deliver (each hardpoint's
    weapon power, boosted by its family's charge, over the hull's hardpoints; best weapons first, extras do nothing).
    mix: each family's share of the damage. vs: the damage multiplier against shields (s), armor (a) and hull (h)."""
    if not ship:
        return 0.0, {}, {}
    n = hardpoints(ship["hull"])
    guns = sorted(((PARTS[p].get("power", 0), PARTS[p].get("weapon", "laser")) for p in ship["upgrades"]
                   if p in PARTS and PARTS[p].get("role") == "weapon"), reverse=True)[:n]
    charges = {PARTS[p]["charge"]["weapon"]: PARTS[p]["charge"] for p in ship.get("charges", []) if p in PARTS}
    eff: dict[str, float] = {}
    for power, fam in guns:
        eff[fam] = eff.get(fam, 0) + power * (1 + charges.get(fam, {}).get("dmg", 0))
    total = sum(eff.values())
    if not total:
        return 0.0, {}, {}
    mix = {f: v / total for f, v in eff.items()}
    vs = {L: round(sum(m * (WEAPON_VS[f][L] + charges.get(f, {}).get("vs", {}).get(L, 0)) for f, m in mix.items()), 3)
          for L in "sah"}
    return total / n, mix, vs


def firepower(ship: dict | None) -> float:
    return weapon_mix(ship)[0]


def miner_power(ship: dict | None) -> float:
    """Mining lasers fitted: the best counts in full, each extra one half."""
    powers = _role_power(ship, "miner") if ship else []
    return (powers[0] + 0.5 * sum(powers[1:])) if powers else 0.0


def armed(c) -> bool:
    return firepower(active_ship(c)) > 0


def migrate_fits(c) -> None:
    """Ships used to shoot and mine without modules. Once per old save (Character.load_state): the Rustwing and Skiff get their starter fit
    (in storage if the slots are full), and every other hull with no weapon or miner gets a civilian one of each
    in storage, so nobody is left unable to fight or mine."""
    for ship in c.ships:
        if ship.get("hull") not in HULLS:
            continue
        has = {PARTS[p].get("role") for p in ship["upgrades"] if p in PARTS}
        for part, role in (("civilian_laser", "weapon"), ("civilian_miner", "miner")):
            if role in has:
                continue
            if ship["hull"] in ("rustwing", "skiff") and len(ship["upgrades"]) < HULLS[ship["hull"]]["slots"]["upgrade"]:
                ship["upgrades"].append(part)
            else:
                store_add(c, home_station(c), part)


def active_ship(c) -> dict | None:
    if 0 <= c.active_ship < len(c.ships):
        return c.ships[c.active_ship]
    return None


def slot_count(c, ship: dict, kind: str) -> int:
    """Slots of a kind on this ship. "upgrade" is all high, mid and low slots together. The License board's extra
    slots are flexible: each takes a mid or a low module."""
    if kind == "charge":
        return len(WEAPON_VS)
    if kind == "rig":
        return HULLS[ship["hull"]]["slots"]["rig"] + int(perk(c, "extra_rig"))
    if kind == "upgrade":
        return HULLS[ship["hull"]]["slots"]["upgrade"] + int(perk(c, "extra_upgrade"))
    return HULLS[ship["hull"]]["slots"][kind]


def slot_free(c, ship: dict, slot: str) -> bool:
    if slot == "charge":
        return True
    if slot == "rig":
        return len(ship["rigs"]) < slot_count(c, ship, "rig")
    used, base = slots_used(ship), HULLS[ship["hull"]]["slots"]
    if slot == "high":
        return used["high"] < base["high"]
    over = sum(max(0, used[k] - base[k]) for k in ("mid", "low"))
    return used[slot] < base[slot] or over < int(perk(c, "extra_upgrade"))


def migrate_slots(c) -> None:
    """Once per old save (Character.load_state): ships got high, mid and low slots. Anything that no longer fits
    goes into storage at the station where the ship is (nothing is lost)."""
    for ship in c.ships:
        ship.setdefault("charges", [])
        if ship.get("hull") not in HULLS:
            continue
        keep: list[str] = []
        spare: list[str] = []
        trial = dict(ship, upgrades=keep)
        for p in sorted(ship["upgrades"], key=lambda p: PARTS.get(p, {}).get("role") != "weapon"):
            if p in PARTS and slot_free(c, trial, part_slot(p)):
                keep.append(p)
            else:
                spare.append(p)
        ship["upgrades"] = keep
        where = ship.get("at") or c.docked or home_station(c)
        for p in spare:
            if p in PARTS:
                store_add(c, where, p)


def ship_bonus(ship: dict) -> dict:
    """Fractions (cargo, mining, scan, wh_time) and combat stats from a ship's fitted parts."""
    total: dict = {"cargo": 0.0, "mining": 0.0, "scan": 0.0, "wh_time": HULLS[ship["hull"]].get("wh_time", 0.0),
                   "warp": 0.0, "stab": HULLS[ship["hull"]].get("stab", 0), "combat": {}}
    for pid in ship["upgrades"] + ship["rigs"]:
        for k, v in PARTS[pid]["bonus"].items():
            if k == "combat":
                for s, n in v.items():
                    total["combat"][s] = total["combat"].get(s, 0) + n
            else:
                total[k] += v
    return total


def cargo_capacity(c, ship: dict | None = None) -> int:
    ship = ship or active_ship(c)
    if not ship:
        return 0
    return int(HULLS[ship["hull"]]["cargo"] * max(0.2, 1 + ship_bonus(ship)["cargo"] + perk(c, "cargo_bonus")))


def cargo_volume(c) -> float:
    return round(sum(COMMODITIES[i]["vol"] * n for i, n in c.cargo.items() if i in COMMODITIES), 1)


def cargo_free(c) -> float:
    return max(0.0, cargo_capacity(c) - cargo_volume(c))


def is_gas(item: str) -> bool:
    return COMMODITIES.get(item, {}).get("unlock") == "gas_harvest"


def mining_power(c, ore: str | None = None) -> float:
    """Ore per minute multiplier. Gas clouds use the hull's gas rating (gas harvesters are built for it)."""
    ship = active_ship(c)
    if not ship:
        return 0.0
    h = HULLS[ship["hull"]]
    lasers = miner_power(ship)  # no mining laser fitted, no ore
    if ore and is_gas(ore):
        return lasers * h.get("gas", h["mining"] / 2) * (1 + ship_bonus(ship)["mining"] + perk(c, "mining_yield")
                                                         + perk(c, "gas_yield"))
    return lasers * h["mining"] * (1 + ship_bonus(ship)["mining"] + perk(c, "mining_yield"))


def license_node(key: str) -> str:
    """The name of the 🚀 License board node that gives this license key."""
    from .professions import SHIP_TREE
    return next((n["name"] for n in SHIP_TREE.nodes.values() if n.get("passive", {}).get(key)), "a license")


def can_fly(c, hull: str) -> tuple[bool, str]:
    """Every hull past the free T1s needs its own node on the 🚀 License board (LP)."""
    h = HULLS[hull]
    if h.get("license") and not perk(c, h["license"]):
        return False, (f"Flying the {h['name']} needs its **{license_node(h['license'])}** node on the "
                       "🚀 License board (LP).")
    return True, ""


def scan_strength(c) -> float:
    ship = active_ship(c)
    if not ship:
        return 0.0
    return HULLS[ship["hull"]]["scan"] * (1 + ship_bonus(ship)["scan"] + perk(c, "scan_strength"))


# ---------------------------------------------------------------- ship fights: in space, your ship is the fighter
# Your character's level, class, gear and Skill board only count on foot. In space the fighter is the ship: its
# hull, what's fitted, and the 🚀 License board.
HULL_LEVEL = {"skiff": 2, "rustwing": 2, "mule": 1, "prospector": 2, "wayfinder": 3, "siphon": 3, "lancer": 5,
              "bedrock": 6, "packhorse": 6, "mistcaller": 6, "maw": 10, "atlas": 10, "vortex": 10,
              "ghostline": 9, "bulwark_courier": 14}
FACTION_HULL_LEVEL = {1: 7, 2: 12, 3: 17, 4: 21, 5: 27}  # Concord / Compact / Covenant combat hulls, by size
SHIP_CURVE = {"hp": (1150, 150), "str": (115, 18), "def": (40, 7)}  # a hull of level L: base + per level x (L - 1)
SHIP_PCT = {"spd": 5, "crit": 5, "critdmg": 150, "acc": 0, "eva": 0, "res": 10}
LEVEL_BIAS = 2  # ships fight enemies this many levels above their raw stat match (they have few abilities)
GUN_FLOOR = 0.4  # damage with the weakest guns fitted, as a share of a full fit (no guns at all: none)
FLAT_REF_LEVEL = 7  # module and License board HP/DEF/damage numbers are for a frigate; bigger hulls get more
HULL_PROFILE = {  # (HP, damage, DEF multipliers, % stats added)
    "runner": (1.0, 0.95, 0.9, {"eva": 5, "spd": 1}),
    "hauler": (1.4, 0.45, 1.3, {"spd": -2}),
    "barge": (1.25, 0.5, 1.2, {"spd": -1}),
    "explorer": (0.85, 0.65, 0.8, {"eva": 8, "spd": 2}),
    "frigate": (1.0, 1.05, 1.0, {"crit": 3}),
    "concord": (1.15, 1.1, 1.2, {"res": 5}),
    "compact": (0.95, 1.0, 0.9, {"eva": 4, "spd": 2}),
    "covenant": (1.0, 1.15, 0.95, {"crit": 5}),
}
MODULE_ABILITY = {  # what a fitted module lets your ship do in a fight
    "civilian_laser": "sh_overheat", "pulse_laser": "sh_overheat", "pulse_laser_t2": "sh_overheat",
    "autocannon": "sh_volley", "autocannon_t2": "sh_volley",
    "missile_launcher": "sh_torpedo", "missile_launcher_t2": "sh_torpedo",
    "weapon_battery": "sh_alpha", "weapon_battery_t2": "sh_alpha",
    "targeting_uplink": "sh_painter", "targeting_uplink_t2": "sh_painter",
    "shield_booster": "sh_shield_boost", "shield_booster_t2": "sh_shield_boost",
    "armor_repairer": "sh_armor_rep", "armor_repairer_t2": "sh_armor_rep",
    "afterburner": "sh_afterburn", "afterburner_t2": "sh_afterburn",
    "hull_reinforcer": "sh_damage_control", "hull_reinforcer_t2": "sh_damage_control",
    "sleeper_core_rig": "sh_sleeper_lance",
    "ecm_jammer": "sh_ecm", "ecm_jammer_t2": "sh_ecm",
    "target_painter": "sh_painter", "target_painter_t2": "sh_painter",
    "tracking_disruptor": "sh_disrupt", "tracking_disruptor_t2": "sh_disrupt",
    "stasis_web": "sh_web", "stasis_web_t2": "sh_web",
    "energy_neut": "sh_neut", "energy_neut_t2": "sh_neut",
    "nosferatu": "sh_nos", "nosferatu_t2": "sh_nos",
    "remote_shield": "sh_rr_shield", "remote_shield_t2": "sh_rr_shield",
    "remote_armor": "sh_rr_armor", "remote_armor_t2": "sh_rr_armor",
}
FACTION_SHIP_BONUS = {  # what each faction's hulls are good at
    "concord": {"weapon": "laser", "laser_cap": 0.25, "a_rep": 0.25, "rr": 0.25,
                "text": "🔆 lasers +15% damage and 25% less capacitor · 🟠 armor repairs +25% · 🔧 remote repairs +25%"},
    "compact": {"weapon": "missile", "s_rep": 0.25, "ewar": 15,
                "text": "🚀 missiles +15% damage · 🔵 shield boosts +25% · 📡 electronic warfare +15% chance"},
    "covenant": {"weapon": "gun", "drone_power": 0.5, "capwar": 0.5,
                 "text": "🟡 guns +15% damage · 🛸 drones +50% damage · ⚡ neutralizers and Nosferatus +50%"},
}
FACTION_WEAPON_BONUS = 0.15
SHIP_STYLES = {
    "balanced": ("⚖️", "Balanced: repairs below 70%, electronic warfare on the main target, enemy logistics first"),
    "aggressive": ("🔥", "Aggressive: big hits first, repairs only below 45%, ignores enemy logistics"),
    "defensive": ("🛡️", "Defensive: repairs below 85%, jams and neuts the hardest hitter first"),
    "support": ("🔧", "Support: remote-repairs squadmates early (below 85%), then electronic warfare"),
}


def hull_level(hull: str) -> int:
    """How strong a hull is in a fight, on the same scale as enemy levels. Space fights are at least this tough."""
    h = HULLS[hull]
    if h.get("flagship"):  # ⭐ where a flagship or relic ship starts (flagship_level: how far it has grown for you)
        return h.get("grow", FLAGSHIP_LEVEL)[0]
    if h.get("faction"):
        return FACTION_HULL_LEVEL.get(h.get("size", 1), 7)
    return HULL_LEVEL.get(h.get("base", hull), 2 + 4 * (h.get("size", 1) - 1))


def ship_level(c, ship: dict | None = None) -> int:
    """Your ship's rating, as an enemy level: what it can actually do (hull, fit, License board). It never changes a
    fight (fights are as hard as the site's own level); it tells you which missions and sites suit the ship."""
    stats = ship_fight(c, ship)[0]
    if not stats:
        return 0
    power = stats["hp"] * max(stats["str"], 0.25 * stats["mag"])
    lv = 1
    while lv < 30 and _curve("hp", lv + 1) * _curve("str", lv + 1) <= power:
        lv += 1
    bias = LEVEL_BIAS - max(0, lv - 10) // 4  # big ships: less (their stats match their fights more closely)
    return min(30, lv + bias)


FLAGSHIP_LEVEL = (13, 21)  # ⭐ a faction flagship: a step above a battlecruiser (12), up to a marauder's
FLAGSHIP_PER_RANK = 0.4  # levels per rank of that faction's hull skills (any size): all 25 ranks reach the top


def flagship_level(c, hull: str) -> int:
    """A hull's fight level for this pilot: a faction flagship grows with their hull skills in its faction, a relic
    ship (alien arcs, WREN) with their best faction's."""
    h = HULLS[hull]
    if not h.get("flagship"):
        return hull_level(hull)
    start, top = h.get("grow", FLAGSHIP_LEVEL)
    if c is None:
        return start
    from .professions import ship_rank
    facs = [h["grow_from"]] if h.get("grow_from") else list(FACTION_SHIP_BONUS)
    ranks = max(sum(ship_rank(c, f"hs_{f}_{s}") for s in range(1, 6)) for f in facs)
    return min(top, start + round(FLAGSHIP_PER_RANK * ranks))


def grow_text(hull: str) -> str:
    """Whose hull skills make this flagship or relic ship grow."""
    h = HULLS[hull]
    return f"your {h['grow_from'].title()} hull skills" if h.get("grow_from") else "your best faction's hull skills"


def hull_specs(hull: str) -> dict:
    """A bare hull's fight numbers, with weapons fitted but no other modules and no License board skills: what
    catalogs and the shipyard show. (A real ship's numbers come from ship_fight, which adds the fit and skills.)"""
    h = HULLS[hull]
    lv = hull_level(hull)
    look = h.get("faction") or h.get("shape")
    hp_m, dmg_m, def_m, pct = HULL_PROFILE.get(look, HULL_PROFILE["frigate"])
    hp = _curve("hp", lv) * hp_m
    shares = LAYER_PROFILE.get(look, LAYER_PROFILE["frigate"])
    shield, armor, hull_hp = (round(hp * x) for x in shares)
    return {"shield": shield, "armor": armor, "hull": hull_hp, "hp": shield + armor + hull_hp,
            "atk": round(_curve("str", lv) * dmg_m), "def": round(_curve("def", lv) * def_m), "cap": CAP_BASE,
            "hardpoints": hardpoints(hull)}


def _curve(stat: str, level: int) -> float:
    base, per = SHIP_CURVE[stat]
    return base + per * (level - 1)


LAYER_PROFILE = {  # share of a hull's HP in shields, armor and hull
    "runner": (0.4, 0.3, 0.3), "hauler": (0.25, 0.25, 0.5), "barge": (0.35, 0.25, 0.4), "explorer": (0.5, 0.2, 0.3),
    "frigate": (0.4, 0.3, 0.3), "concord": (0.3, 0.45, 0.25), "compact": (0.45, 0.2, 0.35), "covenant": (0.3, 0.4, 0.3)}
CAP_BASE, CAP_REGEN = 100, 12  # capacitor, and what it recharges each turn
SHIELD_REGEN = 0.015  # shields recharge this share of their max at the start of each of your turns
LASER_ACC = 8  # an all-laser fit's extra accuracy
GUN_CRIT, GUN_CRITDMG = 3, 10  # an all-gun fit's extra crit chance and crit damage
LAYER_STATS = {"shield": "s", "armor": "a", "hull": "h"}  # module bonuses that add HP to one layer
SHIP_EXTRAS = ("cap", "cap_regen", "shield_rep", "armor_rep", "ewar", "capwar", "rr")  # module bonuses that aren't plain stats


def ship_fight(c, ship: dict | None = None) -> tuple[dict, list[str], dict]:
    """(stats, abilities, passives) of your ship as a fighter. ATK is what its guns deliver (0 with no weapon);
    TECH is its systems power: drones and electronic warfare work without guns. Its HP is split into shields, armor
    and hull (stats shield, armor, hull); it also has a capacitor (cap, cap_regen). _mix and _vs describe its weapons
    for the fight engine (ship_combat leaves them out)."""
    ship = ship or active_ship(c)
    if not ship:
        return {}, [], {}
    h = HULLS[ship["hull"]]
    lv = flagship_level(c, ship["hull"])  # ⭐ flagships grow with you; every other hull has a fixed level
    look = h.get("faction") or h.get("shape")
    hp_m, dmg_m, def_m, pct = HULL_PROFILE.get(look, HULL_PROFILE["frigate"])
    k = _curve("hp", lv) / _curve("hp", FLAT_REF_LEVEL)  # flat module and skill numbers grow with the hull
    s = {"hp": _curve("hp", lv) * hp_m, "str": _curve("str", lv) * dmg_m, "def": _curve("def", lv) * def_m}
    s.update(SHIP_PCT)
    for st, v in pct.items():
        s[st] += v
    fac = h.get("faction")
    flat = dict(ship_bonus(ship)["combat"])

    def pk(key: str) -> float:  # a License board perk: everywhere, in this faction's hulls, in its hulls of this size
        return perk(c, key) + (perk(c, f"{fac}.{key}") + perk(c, f"{fac}.s{h.get('size', 1)}.{key}") if fac else 0)

    for key, stats in SHIP_STATS.items():  # License board piloting skills, plus faction ones in that faction's hull
        v = pk(key)
        for st in stats:
            flat[st] = flat.get(st, 0) + v
    layer_add = {L: 0.0 for L in "sah"}
    extras = {e: 0.0 for e in SHIP_EXTRAS}
    for st, v in flat.items():
        if not v:
            continue
        if st in LAYER_STATS:
            layer_add[LAYER_STATS[st]] += v * k
        elif st in extras:
            extras[st] += v
        elif st in ("hp", "def", "str"):
            s[st] += v * k
        elif st != "mag":  # parts list a damage bonus as both ATK and TECH: it counts once, as ATK
            s[st] = s.get(st, 0) + v
    mult = 1 + perk(c, "ship_combat")
    systems = s["str"] * mult
    fire, mix, vs = weapon_mix(ship)
    stats = {st: round(v * mult) if st in ("hp", "def") else round(v) for st, v in s.items()}
    shares = LAYER_PROFILE.get(look, LAYER_PROFILE["frigate"])
    layer_pct = {L: 1 + pk(key) for L, key in zip("sah", ("shield_pct", "armor_pct", "hull_pct"))}
    layers = {L: max(1 if L == "h" else 0, round((s["hp"] * share + layer_add[L]) * mult * layer_pct[L]))
              for L, share in zip("sah", shares)}
    stats.update(shield=layers["s"], armor=layers["a"], hull=layers["h"], hp=sum(layers.values()))
    stats["cap"] = round(CAP_BASE + extras["cap"])
    stats["cap_regen"] = round(CAP_REGEN + extras["cap_regen"])
    gun_skill = 1 + pk("weapon_dmg") + sum(m * pk(f"{f}_dmg") for f, m in mix.items())  # ranked licenses
    stats["str"] = round(systems * (GUN_FLOOR + (1 - GUN_FLOOR) * fire) * gun_skill) if fire else 0
    stats["mag"] = round(systems)
    stats["acc"] = round(stats.get("acc", 0) + LASER_ACC * mix.get("laser", 0))
    stats["crit"] = round(stats.get("crit", 0) + GUN_CRIT * mix.get("gun", 0))
    stats["critdmg"] = round(stats.get("critdmg", 150) + GUN_CRITDMG * mix.get("gun", 0))
    stats["hp"] = max(1, stats["hp"])
    stats["spd"] = max(1, stats["spd"])
    stats["_mix"], stats["_vs"] = mix, vs
    abilities = sorted({MODULE_ABILITY[p] for p in ship["upgrades"] + ship["rigs"] if p in MODULE_ABILITY
                        and (fire or PARTS[p].get("role") != "weapon")})
    if fac and h.get("size", 1) >= 3 and fire:
        abilities.append("sh_broadside")
    if fac and h.get("size", 1) >= 5 and fire:
        abilities.append("sh_doomsday")
    passives = ship_passives(c)
    for e, key in (("shield_rep", "s_rep"), ("armor_rep", "a_rep"), ("ewar", "ewar"), ("capwar", "capwar"), ("rr", "rr")):
        if extras[e]:
            passives[key] = passives.get(key, 0) + extras[e]
    drones = sum(PARTS[p].get("drones", 0) for p in ship["upgrades"] if p in PARTS)
    if drones:
        passives["drones"] = passives.get("drones", 0) + drones
    if passives.get("drones"):
        passives["drones"] = round(passives["drones"] * (1 + pk("drone_dmg")), 3)
    fb = FACTION_SHIP_BONUS.get(fac)
    if fb:
        if fire:
            stats["str"] = round(stats["str"] * (1 + FACTION_WEAPON_BONUS * mix.get(fb["weapon"], 0)))
        for k, v in fb.items():
            if k not in ("weapon", "text"):
                passives[k] = passives.get(k, 0) + v
    for k, v in h.get("role_bonus", {}).items():  # role hulls (Mender, Whisper, Hollow Choir)
        passives[k] = passives.get(k, 0) + v
    if h.get("flagship"):  # ⭐ the flagship's signature ability and passive
        if fire and h["signature"] not in abilities:
            abilities.append(h["signature"])
        for k, v in h.get("signature_passive", {}).items():
            passives[k] = passives.get(k, 0) + v
    if not fire:
        passives["unarmed"] = 1
    return stats, abilities, passives


SHIP_BOUNTY = (150, 1.24)  # credits for a won ship fight: 150 x 1.24^level (about 290 at 3, 4,700 at 16)


BOUNTY_KNEE, BOUNTY_LATE = 21, 1.06  # above level 21, bounties grow 6% a level instead of 24%, so a titan
# (~17.6M) takes about 160 nullsec fights rather than 60


def ship_bounty(level: float) -> int:
    """Credits each pilot gets for winning a ship fight of this enemy level, solo and before the site's pay
    multiplier. Sized to pay for the hull damage a ship of that level takes, with profit to spare."""
    base, growth = SHIP_BOUNTY
    level = max(1.0, level)
    return round(base * growth ** min(level, BOUNTY_KNEE) * BOUNTY_LATE ** max(0.0, level - BOUNTY_KNEE))


HULL_PAY = {1: 1.0, 2: 1.25, 3: 1.6, 4: 2.0, 5: 2.5}  # bigger warships take bigger contracts


def hull_pay(c, ship: dict | None = None) -> float:
    """What a won ship fight (and a patrol or salvage sortie) pays in this hull, times a frigate's: battlecruisers
    ×1.25, battleships ×1.6, marauders ×2, titans ×2.5. Only warships: haulers, barges and explorers get ×1."""
    ship = ship or active_ship(c)
    if not ship:
        return 1.0
    h = HULLS[ship["hull"]]
    if h.get("shape") != "frigate":
        return 1.0
    return HULL_PAY.get(h.get("size") or 1, 1.0)


def fight_odds(c, level: int) -> tuple[str, str]:
    """(emoji, word) for how a fight of this enemy level looks for your active ship: a guide, not a rule."""
    mine = ship_level(c) if active_ship(c) else 0
    if level <= mine + 1:
        return "🟢", "fair"
    if level <= mine + 4:
        return "🟡", "tough"
    return "🔴", "deadly"


def ship_combat(c, ship: dict | None = None) -> dict[str, int]:
    """Your active ship's fight stats (what the Hangar and the web pages show)."""
    return {k: v for k, v in ship_fight(c, ship)[0].items() if not k.startswith("_")}


def ship_abilities(c) -> list[str]:
    return ship_fight(c)[1]


SHIP_POOLS = {  # enemy ships in space, by where you are (and whether the site is drone-themed)
    "high": ["rogue_drone", "reaver_scout", "scav_raider", "rogue_drone_pack", "reaver_frigate", "reaver_destroyer"],
    "high_drone": ["rogue_drone", "rogue_drone_pack", "scav_raider", "drone_hive"],
    "low": ["reaver_frigate", "reaver_destroyer", "drone_hive", "reaver_cruiser", "reaver_logi", "reaver_bc"],
    "low_drone": ["rogue_drone_pack", "drone_hive", "reaver_logi", "drone_mothership"],
    "null": ["reaver_cruiser", "reaver_logi", "reaver_bc", "reaver_bs", "drone_mothership", "reaver_dread"],
    "null_drone": ["drone_hive", "reaver_logi", "drone_mothership", "reaver_bs"],
    "wormhole": ["sleeper_sentry", "sleeper_watchman", "sleeper_guardian", "sleeper_preserver", "sleeper_awakened",
                 "sleeper_hierophant"],
}
SHIP_SQUAD = 0.0  # enemy ships don't get tougher per squadmate (foot fights do: crews there heal and combo)
SHIP_SQUAD_ENEMIES = 0.6  # ...and each squadmate after the first brings only this share of a solo pilot's enemies


def ship_squad_budget(size: int) -> float:
    """Enemy budget scale for a squad of ships: flying together makes a fight easier, like a fleet should."""
    return (1 + SHIP_SQUAD_ENEMIES * (max(1, size) - 1)) / max(1, size)
DRONE_THEMED = {"scrap_drone", "rogue_ai", "drone_swarm", "sentinel_drone"}


INTEL_NAMES_AT = 3  # Exploration level that also names the ships you'll likely meet and the best weapon
EWAR_TAGS = {"sh_web": "🕸️ webs", "sh_neut": "⚡ neutralizers", "sh_ecm": "📡 ECM", "sh_painter": "🎯 painters",
             "sh_disrupt": "📡 tracking disruptors", "sh_remote_repair": "🔧 logistics", "emp": "⚡ EMP",
             "static_field": "⚡ static fields"}


def site_intel(c, site: dict, level: float, s: dict | None = None) -> list[str]:
    """What you know before engaging a ship fight: the enemies' tank, weapons and tricks. Explorers (Exploration
    level 3+) also see which ships and which of your weapons suits them best."""
    from .combat import enemy_look
    from .professions import prof
    s = s or system(c)
    ids = ship_enemy_pool(s, site, level)
    by = {e["id"]: e for e in ENEMIES}
    likely = sorted((by[i] for i in ids if i in by and by[i]["level"] <= level + 1), key=lambda e: e["level"])[-4:] \
        or sorted((by[i] for i in ids if i in by), key=lambda e: e["level"])[:1]
    if not likely:
        return []
    tank = {L: 0.0 for L in "sah"}
    guns: dict[str, float] = {}
    tags: list[str] = []
    adaptive = False
    for e in likely:
        layers, mix = enemy_look(e)
        for L, v in zip("sah", layers):
            tank[L] += v / len(likely)
        for f, v in mix.items():
            guns[f] = guns.get(f, 0) + v / len(likely)
        for a in e["abilities"]:
            if a in EWAR_TAGS and EWAR_TAGS[a] not in tags:
                tags.append(EWAR_TAGS[a])
        adaptive = adaptive or bool(e.get("passives", {}).get("adaptive"))
    main = max("sa", key=lambda L: tank[L])
    word = ("adaptive (they harden against a single weapon type: mix weapons)" if adaptive
            else f"mostly {'shield' if main == 's' else 'armor'}-tanked" if tank[main] >= 0.42 else "mixed tanks")
    icons = {"laser": "🔆 lasers", "gun": "🟡 guns", "missile": "🚀 missiles"}
    out = [f"🛰️ **Intel:** {word} · they fly " + ", ".join(icons[f] for f, _ in sorted(guns.items(), key=lambda x: -x[1]))
           + (f" · watch for {', '.join(tags)}" if tags else "")]
    if prof(c, "exploration")["level"] >= INTEL_NAMES_AT:
        best = ("a mix of weapon types" if adaptive else ("🔆 lasers" if main == "s" else "🟡 guns")
                if tank[main] >= 0.42 else "🚀 missiles")
        out.append(f"-# 🧭 Explorer's read: likely {', '.join(e['name'] for e in likely)} · bring {best}")
    else:
        out.append(f"-# 🧭 Exploration level {INTEL_NAMES_AT}+ also names the ships and the weapon to bring.")
    return out


def ship_enemy_pool(s: dict, site: dict | None = None, level: float = 0) -> list[str]:
    """Which enemy ships turn up in this system (Sleepers in wormholes; rogue drones at drone sites). A ship far
    too big for the local pirates draws heavier ones from deeper space instead of swarms of pumped-up frigates."""
    if (site or {}).get("ship_pool"):  # a boss site brings its own
        return site["ship_pool"]
    if s.get("id", "").startswith("wh-") or s.get("wormhole"):
        return SHIP_POOLS["wormhole"]
    sec = s.get("sec", 0.0)
    region = "high" if sec >= 0.5 else "low" if sec > 0 else "null"
    foot = set((site or {}).get("enemies") or [])
    drones = len(foot & DRONE_THEMED) * 2 > len(foot) if foot else False
    pool = list(SHIP_POOLS[region + ("_drone" if drones else "")])
    by_id = {e["id"]: e["level"] for e in ENEMIES}
    for deeper in ("low", "null"):
        if level > max(by_id[x] for x in pool) + 3 and deeper != region:
            pool += [x for x in SHIP_POOLS[deeper + ("_drone" if drones else "")] if x not in pool]
    return pool


SHIP_STATS = {"ship_hp": ("hp",), "ship_def": ("def",), "ship_dmg": ("str", "mag"), "ship_acc": ("acc",),
              "ship_crit": ("crit",), "ship_critdmg": ("critdmg",), "ship_spd": ("spd",), "ship_eva": ("eva",),
              "ship_res": ("res",), "ship_cap": ("cap",), "ship_cap_regen": ("cap_regen",)}  # License board perk -> fight stats it adds in your ship
SHIP_PASSIVES = ("drones", "remote_repair", "pierce", "aura_guard")  # License board perks used as fight passives


def ship_passives(c) -> dict[str, float]:
    """Fight passives your ship gives (drones, remote repair, ...): License board perks, faction ones only in a
    hull of that faction."""
    ship = active_ship(c)
    if not ship:
        return {}
    h = HULLS[ship["hull"]]
    fac, size = h.get("faction"), h.get("size", 1)
    out = {}
    for key in SHIP_PASSIVES:
        v = perk(c, key) + (perk(c, f"{fac}.{key}") + perk(c, f"{fac}.s{size}.{key}") if fac else 0)
        if v:
            out[key] = v
    return out


def add_cargo(c, item: str, qty: int) -> int:
    """Puts up to qty in the hold. Returns how many fit."""
    vol = COMMODITIES[item]["vol"]
    fits = min(qty, int(cargo_free(c) / vol + 1e-9))
    if fits > 0:
        c.cargo[item] = c.cargo.get(item, 0) + fits
    return max(0, fits)


def take_cargo(c, item: str, qty: int) -> bool:
    if c.cargo.get(item, 0) < qty:
        return False
    c.cargo[item] -= qty
    if not c.cargo[item]:
        del c.cargo[item]
    return True


def buy_hull(c, hull: str) -> tuple[bool, str]:
    h = HULLS.get(hull)
    if h and h.get("crafted"):
        return False, f"No shipyard sells the {h['name']}: buy its blueprint at an industry office and build it."
    if not h or not h.get("shipyard") or h.get("price") is None:
        return False, "That hull isn't for sale."
    if not has_service(c, "shipyard"):
        return False, "There's no shipyard at this station."
    if not quest_hull_unlocked(c, hull):
        return False, f"The {h['name']} is unlocked by finishing 📖 **{h['quest_name']}**."
    if not sold_here(c, hull):
        f = FACTIONS[h["faction"]]
        return False, f"Only {f['name']} shipyards sell the {h['name']}."
    if h.get("faction") and not good_standing(c, h["faction"]):
        return False, (f"The {FACTIONS[h['faction']]['name']} sells its warships to friends only: you need "
                       f"+{GOOD_STANDING} standing (you have {standing(c, h['faction']):+.2f}).")
    ok, why = can_fly(c, hull)
    if not ok:
        return False, why
    if c.gold < h["price"]:
        return False, f"A {h['name']} costs **{h['price']:,} Cr**; you have {c.gold:,}."
    c.gold -= h["price"]
    ship = new_ship(hull)
    ship["at"] = c.docked
    c.ships.append(ship)
    if active_ship(c) is None:
        board_ship(c, len(c.ships) - 1)
    return True, (f"Bought a **{h['name']}** ({h['class']}) for {h['price']:,} Cr. It's parked in this station's "
                  "hangar.")


def quest_hull_unlocked(c, hull: str) -> bool:
    """A story arc's unique ship (q_<arc>) is for sale only to pilots who finished that arc."""
    arc = HULLS[hull].get("quest")
    return not arc or bool(c.flags.get("quests", {}).get(arc, {}).get("done"))


def sold_here(c, hull: str) -> bool:
    """Faction hulls are sold only at that faction's own shipyards; the rest at any shipyard. Story ships only once
    you've finished their arc."""
    h = HULLS[hull]
    st = station(c)
    return quest_hull_unlocked(c, hull) and bool(st) and "shipyard" in st["services"] and (not h.get("faction") or st["owner"] == h["faction"])


def buy_part(c, part: str) -> tuple[bool, str]:
    p = PARTS.get(part)
    if not p or p.get("price") is None or p.get("crafted"):
        return False, ("That part isn't sold in shops: it's built from an advanced blueprint. Buy one from another "
                       "pilot on the 🏪 Exchange, or build it in 🏭 Industry.")
    if not (has_service(c, "outfit") or has_service(c, "shipyard")):
        return False, "No outfitter or shipyard here."
    if c.gold < p["price"]:
        return False, f"The {p['name']} costs **{p['price']:,} Cr**; you have {c.gold:,}."
    c.gold -= p["price"]
    store_add(c, c.docked, part)
    return True, f"Bought a **{p['name']}** for {p['price']:,} Cr. It's in this station's storage: fit it from the Hangar."


def fit_part(c, part: str) -> tuple[bool, str]:
    ship = active_ship(c)
    if not ship:
        return False, "You need a ship."
    if not c.docked:
        return False, "You can only refit while docked at a station."
    if not stored(c, c.docked, part):
        return False, "You don't have that part in storage here."
    kind = PARTS[part]["type"]
    if PARTS[part].get("license") and not perk(c, PARTS[part]["license"]):
        return False, f"Fitting the {PARTS[part]['name']} needs its node on the 🚀 License board (LP)."
    slot = part_slot(part)
    fitted = ship.setdefault(fit_key(part), [])
    swapped = ""
    if slot == "charge":  # one charge per weapon family: loading a new one unloads the old
        fam = PARTS[part]["charge"]["weapon"]
        old = next((p for p in fitted if PARTS[p]["charge"]["weapon"] == fam), None)
        if old:
            fitted.remove(old)
            store_add(c, c.docked, old)
            swapped = f" The {PARTS[old]['name']} went back into storage."
    elif not slot_free(c, ship, slot):
        return False, (f"All {slot} slots on the {ship['name']} are full "
                       f"({HULLS[ship['hull']]['slots'].get(slot, 0)}). Remove a {slot}-slot module first.")
    store_take(c, c.docked, part)
    fitted.append(part)
    warn = " Rigs are permanent: pulling it out destroys it." if kind == "rig" else ""
    return True, f"Fitted the **{PARTS[part]['name']}** to the {ship['name']}.{warn}{swapped}"


def unfit_part(c, part: str) -> tuple[bool, str]:
    ship = active_ship(c)
    if not ship:
        return False, "You need a ship."
    if not c.docked:
        return False, "You can only refit while docked at a station."
    kind = PARTS.get(part, {}).get("type")
    if not kind or part not in ship.get(fit_key(part), []):
        return False, "That isn't fitted."
    ship[fit_key(part)].remove(part)
    if cargo_volume(c) > cargo_capacity(c):
        ship[fit_key(part)].append(part)
        return False, "Your cargo wouldn't fit without that part. Sell or move some cargo first."
    if kind == "rig":
        return True, f"Pulled the **{PARTS[part]['name']}**. Rigs don't survive removal: it's scrap now."
    store_add(c, c.docked, part)
    return True, f"Unfitted the **{PARTS[part]['name']}** and put it in this station's storage."


# ---------------------------------------------------------------- hull damage
REPAIR_RATE = 0.12  # a full repair costs this share of the hull's price...
REPAIR_FLOOR = 300  # ...or at least this much per hull size (hulls with no price: the Rustwing, the Skiff)
GAS_DMG = (0.08, 0.14)  # hull lost to one gas pocket in high-sec; up to double in null and wormholes


def hull_integrity(ship: dict | None) -> float:
    """How much of a ship's hull is left, 0..1. Damage stays until you pay for repairs at a station."""
    return 1.0 if not ship else max(0.0, 1.0 - ship.get("dmg", 0.0))


def damage_hull(c, frac: float) -> bool:
    """Your active ship takes hull damage (a share of its hull). True if the hull gave out."""
    ship = active_ship(c)
    if not ship or frac <= 0:
        return False
    ship["dmg"] = round(min(1.0, ship.get("dmg", 0.0) + frac), 4)
    return ship["dmg"] >= 1.0


def set_hull(c, integrity: float) -> None:
    """After a ship fight: the hull is left where the fight left it (a survivor always keeps a sliver)."""
    ship = active_ship(c)
    if not ship:
        return
    dmg = round(max(0.0, min(0.99, 1.0 - integrity)), 4)
    if dmg > 0:
        ship["dmg"] = dmg
    else:
        ship.pop("dmg", None)


def gas_damage(c, rng: random.Random) -> float:
    """Hull lost to one gas pocket: worse in dangerous space, softer on bigger hulls."""
    sec = max(0.0, min(1.0, system(c).get("sec", 0.0)))
    ship = active_ship(c)
    size = HULLS[ship["hull"]].get("size", 1) if ship else 1
    return rng.uniform(*GAS_DMG) * (1 + 0.5 * (sec < 0.5) + 0.5 * (sec < 0.2)) / (1 + 0.25 * (size - 1))


HEAT_REPAIR = 0.04  # each overheat's wear costs this share of a full hull repair to fix


def needs_repair(ship: dict) -> bool:
    """Hull damage, or modules worn by overheating."""
    return bool(ship.get("dmg") or ship.get("heat"))


def repair_cost(ship: dict, c=None) -> int:
    h = HULLS[ship["hull"]]
    full = max(REPAIR_FLOOR * h.get("size", 1), (h.get("price") or 0) * REPAIR_RATE)
    if c is not None and c.docked and territory(c) == "home":
        full *= 1 - HOME_REPAIR
    return math.ceil(full * (ship.get("dmg", 0.0) + HEAT_REPAIR * ship.get("heat", 0)))


def repair_ships(c) -> tuple[bool, str]:
    """Pay to repair your ships at this station: the one you're flying first, as far as your credits go."""
    if not c.docked:
        return False, "Dock at a station to repair."
    me = active_ship(c)
    hurt = sorted((c.ships[i] for i in ships_here(c) if needs_repair(c.ships[i])), key=lambda s: s is not me)
    if not hurt:
        return False, "Your ships here are in perfect shape."
    fixed, spent = [], 0
    for s in hurt:
        cost = repair_cost(s, c)
        if cost <= c.gold:
            c.gold -= cost
            spent += cost
            s.pop("dmg", None)
            s.pop("heat", None)
            fixed.append(s["name"])
        elif c.gold > 0 and s.get("dmg"):
            s["dmg"] = round(s["dmg"] * (1 - c.gold / cost), 4)
            spent += c.gold
            c.gold = 0
            fixed.append(f"{s['name']} (partly, to {hull_integrity(s):.0%})")
            break
        else:
            break
    if not fixed:
        return False, f"You can't afford it: {repair_cost(hurt[0], c):,} Cr for the {hurt[0]['name']}."
    return True, f"🔧 Repaired the {', '.join(fixed)} for **{spent:,} Cr**."


def board_ship(c, index: int) -> None:
    """Make ship index the active one. Each ship keeps its own hold: the one you leave takes its cargo with it."""
    old, new = active_ship(c), c.ships[index]
    c.active_ship = index
    new.pop("at", None)  # the ship you fly goes where you go
    if old is new:
        return
    held = new.pop("cargo", None) or {}
    if old is not None:
        old["cargo"] = c.cargo
        old["at"] = home_station(c)  # the one you step out of stays parked here
    else:  # no ship before: whatever you carried goes aboard
        for item, n in c.cargo.items():
            held[item] = held.get(item, 0) + n
    c.cargo = held


def ship_hold(c, ship: dict) -> dict:
    """What's in a ship's hold (the one you're flying, or a parked one)."""
    return c.cargo if ship is active_ship(c) else ship.get("cargo", {})


def switch_ship(c, index: int) -> tuple[bool, str]:
    if not 0 <= index < len(c.ships):
        return False, "No such ship."
    if not c.docked:
        return False, "You can only switch ships while docked at a station."
    from .sorties import away
    if away(c):
        return False, away(c)
    if index not in ships_here(c):
        at = STATIONS.get(c.ships[index].get("at"), {}).get("name", "another station")
        return False, f"The {c.ships[index]['name']} is parked at **{at}**: fly there to board it."
    ok, why = can_fly(c, c.ships[index]["hull"])
    if not ok:
        return False, why
    board_ship(c, index)
    held = cargo_volume(c)
    return True, (f"You're now flying the **{c.ships[index]['name']}**"
                  + (f" ({held:,.0f} m³ already in its hold)." if held else ".")
                  + " Each ship keeps its own cargo.")


def grant_rustwing(c) -> bool:
    """Juno's Last Run reward: her ship, the level cap lifted, and the Reach opened up. False if already done."""
    if c.flags.get("rustwing"):
        return False
    c.flags["rustwing"] = True
    if not any(s["hull"] == "rustwing" for s in c.ships):
        c.ships.append(new_ship("rustwing", "Rustwing", fitted=True))
    board_ship(c, next(i for i, s in enumerate(c.ships) if s["hull"] == "rustwing"))
    return True


INSURE_PREMIUM = 0.15  # of the hull's value, paid once...
INSURE_PAYOUT = 0.60  # ...and this much of its value back when it's destroyed. One payout; then insure the next ship.


def hull_worth(ship: dict) -> int:
    h = HULLS[ship["hull"]]
    if h.get("price") and not h.get("crafted"):
        return h["price"]
    from .exchange import value  # crafted hulls (marauders, titans): what one is worth to build, not a shop price
    worth = value("ship", ship["hull"])
    return worth if worth >= 100 else 0


def insurance(ship: dict) -> tuple[int, int]:
    """(premium, payout) to insure this ship. Hulls with no value (Rustwing, Skiff) can't be insured."""
    value = hull_worth(ship)
    return round(value * INSURE_PREMIUM), round(value * INSURE_PAYOUT)


def insured(ship: dict, now: float = 0) -> bool:
    """Covered until it's destroyed: no expiry, no renewals. (Old 14-day policies still running count too.)"""
    return bool(ship.get("insured")) or ship.get("insured_until", 0) > now


def insure_ship(c, now: float) -> tuple[bool, str]:
    """Insure the ship you're flying, at a station: paid once, covers it until it's destroyed."""
    ship = active_ship(c)
    if not c.docked or not ship:
        return False, "Dock at a station in the ship you want to insure."
    premium, payout = insurance(ship)
    if not premium:
        return False, "Nobody insures that hull: it's worth nothing on the market."
    if insured(ship, now):
        return False, f"**{ship['name']}** is already insured until it's destroyed."
    if c.gold < premium:
        return False, f"Insurance costs **{premium:,} Cr**; you have {c.gold:,}."
    c.gold -= premium
    ship["insured"] = True
    ship.pop("insured_until", None)
    return True, (f"📜 **{ship['name']}** is insured for {premium:,} Cr, paid once. It's covered until it's destroyed: "
                  f"then you get **{payout:,} Cr** back.")


def lose_ship(c, now: float, rng: random.Random) -> tuple[dict, dict | None]:
    """Your active ship is destroyed with everything in its hold. Some cargo may survive in the wreck.

    Returns (what was lost, the wreck to put in space or None). If it was your last ship, the clone vats
    issue you a Calder Skiff so you can fly again."""
    ship = active_ship(c)
    out = {"ship": None, "cargo": {}, "floating": {}, "skiff": False}
    if not ship:
        return out, None
    floating = {}
    keep = min(0.9, WRECK_CHANCE + perk(c, "wreck_keep"))  # Salvaging: Hardened Cargo Pods
    for item, n in c.cargo.items():
        if n > 0 and rng.random() < keep:
            floating[item] = max(1, int(n * rng.uniform(0.25, 0.75)))
    out.update(ship=ship["name"], cargo=dict(c.cargo), floating=floating)
    if c.flags.pop("aboard_parts", None):  # so do modules found in fights you hadn't docked with
        out["parts"] = True
    if insured(ship, now):
        out["insurance"] = insurance(ship)[1]
        c.gold += out["insurance"]
    c.cargo = {}
    c.ships.pop(c.active_ship)
    c.active_ship = -1  # you're in a pod now: die() puts you in a ship where you wake up
    wreck = None
    if floating:
        wreck = {"system": c.location, "name": f"Wreck of {c.name}'s {ship['name']}", "items": floating,
                 "expires": now + WRECK_MINUTES * 60}
    return out, wreck


def die(c, now: float, rng: random.Random | None = None, pos: dict | None = None,
        on_foot: bool = False) -> tuple[dict, dict | None]:
    """Your squad was wiped: you wake up in your clone. Returns (lost, wreck).

    In a ship fight your ship is destroyed. On foot it isn't: it's flown back to wherever your clone wakes up,
    hold and all. pos: your clone's control tower, if it's online (then you wake up there, in wormhole space)."""
    rng = rng or random.Random()
    where = system(c)["name"]
    kept = active_ship(c) if on_foot else None
    if kept:  # the ship you fly goes where you go, so it simply comes along to the clone
        ship, wreck = {"ship": None, "cargo": {}, "floating": {}, "skiff": False, "towed": kept["name"]}, None
    else:
        ship, wreck = lose_ship(c, now, rng)
    lost = c.die(pos=pos)
    lost.update(ship, died_in=where)
    from .relichunt import lose_carried  # relics you were carrying home go down with the ship
    lost["relics"] = lose_carried(c) if ship.get("ship") else []
    c.flags.pop("exp", None)
    if active_ship(c) is None:  # wake up and board a ship parked here, or the clone vats issue you a Skiff
        here = [i for i, s in enumerate(c.ships) if c.docked and s.get("at") == c.docked]
        if not here:
            skiff = new_ship("skiff", fitted=True)
            c.ships.append(skiff)
            here = [len(c.ships) - 1]
            lost["skiff"] = True
        board_ship(c, here[0])
    if lost.get("pos"):
        lost["pos_name"] = J.JSYS[pos["system"]]["name"]
    return lost, wreck


def self_destruct(c, now: float, rng: random.Random | None = None) -> tuple[bool, str, dict | None, dict | None]:
    """Eject and blow up your own ship: the way out of a wormhole with no exit and no probes.
    You always wake in your clone in known space, never at a tower. Returns (ok, message, lost, wreck)."""
    if not in_wormhole(c):
        return False, "Only worth it when you're trapped in wormhole space.", None, None
    if c.docked or not active_ship(c):
        return False, "You need to be in space in a ship.", None, None
    lost, wreck = die(c, now, rng)
    return True, "💥 You eject and your ship's reactor goes critical.\n" + death_note(c, lost), lost, wreck


def death_note(c, lost: dict) -> str:
    """What dying cost you, for the station screen."""
    parts = []
    if lost.get("ship"):
        parts.append(f"your ship (**{lost['ship']}**)" + (" and its cargo" if lost.get("cargo") else "")
                     + (f" with {lost['bps']} blueprint{'s' if lost['bps'] != 1 else ''} aboard" if lost.get("bps") else ""))
    if lost["sp"]:
        parts.append(f"{lost['sp']:,} unspent SP")
    where = (f"your tower's clone bay in {lost['pos_name']}" if lost.get("pos_name") else
             (STATIONS.get(lost["station"]) or STATIONS["port_calder"])["name"])
    cost = "Lost: " + ", ".join(parts) + "." if parts else "Your clone was up to date: nothing lost."
    text = f"🧬 **You died and woke up in your clone at {where}.** {cost}"
    if lost.get("floating"):
        stuff = ", ".join(f"{n} {COMMODITIES[i]['name']}" for i, n in lost["floating"].items())
        text += (f"\n🛰️ Some cargo survived in your **wreck** in {lost.get('died_in', 'space')} ({stuff}). It breaks up "
                 f"in {WRECK_MINUTES // 60} hours, and anyone can loot it.")
    if lost.get("insurance"):
        text += f"\n📜 Your insurance paid out **{lost['insurance']:,} Cr** for the lost ship."
    for line in lost.get("relics", []):
        text += "\n" + line
    if lost.get("towed"):
        text += f"\n🚀 You died on foot, so your ship (**{lost['towed']}**) was flown to your clone, hold and all."
    if lost.get("skiff"):
        text += ("\n🚀 None of your ships is parked here, so the clone vats issued you a **Calder Skiff**. Your other "
                 "ships wait where you left them.")
    return text


def clone_bays() -> list[dict]:
    """Every station with a cloning bay."""
    return [st for st in STATIONS.values() if "clone" in st.get("services", []) and st.get("system") in SYSTEMS]


def nearest_clone(c) -> tuple[dict, list[str]] | None:
    """(the closest station with a cloning bay, the gate route there). None in wormhole space or with no way there."""
    if in_wormhole(c):
        return None
    best = None
    for st in clone_bays():
        path = [] if st["system"] == c.location else route(c.location, st["system"])
        if path is None:
            continue
        if best is None or len(path) < len(best[1]) or (len(path) == len(best[1]) and st["id"] == c.docked):
            best = (st, path)
    return best


# ---------------------------------------------------------------- travel
def route(start: str, dest: str) -> list[str] | None:
    """Shortest gate route, not counting the start. None if there's no way there."""
    if start == dest:
        return []
    prev = {start: None}
    q = deque([start])
    while q:
        s = q.popleft()
        for g in SYSTEMS[s]["gates"]:
            if g not in prev:
                prev[g] = s
                if g == dest:
                    path = [g]
                    while prev[path[-1]] != start:
                        path.append(prev[path[-1]])
                    return path[::-1]
                q.append(g)
    return None


def jump_cost(c) -> int:
    return max(1, round(FUEL_PER_JUMP * (1 - perk(c, "fuel_eff"))))


def gate_camp_chance(system_id: str, c=None) -> float:
    sec = max(0.0, min(1.0, SYSTEMS[system_id]["sec"]))
    hostile = c is not None and territory(c, system_id) == "hostile"
    return min(0.9, GATE_CAMP * (1 - sec) ** 2 * (HOSTILE_CAMPS if hostile else 1))


JUMP_SECONDS = {1: 60, 2: 90, 3: 120, 4: 150, 5: 180}  # one gate jump, by hull size, before warp modules
JUMP_MIN, JUMP_MAX = 20, 180  # no jump is quicker or slower than this
EXPLORER_JUMP = 0.8  # explorers and gas skimmers are built light: their jumps take 80% as long
MAX_WARP = 0.65  # warp modules, rigs and perks together cut jump time by at most this much


def gate_distance(a: str, b: str) -> float:
    """How far apart the gates between two systems are: 0.8 to 1.2 times the usual, the same every trip."""
    key = "|".join(sorted((a, b))).encode()
    return 0.8 + 0.4 * (zlib.crc32(key) % 1001) / 1000


def warp_bonus(c) -> float:
    """How much less time gate jumps take, from fitted warp modules and rigs (and any perk)."""
    ship = active_ship(c)
    return min(MAX_WARP, (ship_bonus(ship)["warp"] if ship else 0.0) + perk(c, "warp_speed"))


def jump_seconds(c, a: str, b: str) -> int:
    """Seconds for one gate jump from system a to b in your current ship."""
    ship = active_ship(c)
    h = HULLS[ship["hull"]] if ship else {}
    base = h.get("jump") or JUMP_SECONDS.get(h.get("size", 1), JUMP_SECONDS[1])
    if h.get("shape") == "explorer":
        base *= EXPLORER_JUMP
    return round(max(JUMP_MIN, min(JUMP_MAX, base * gate_distance(a, b) * (1 - warp_bonus(c)))))


def route_seconds(c, path: list[str], start: str | None = None) -> int:
    prev, total = start or c.location, 0
    for sid in path:
        total += jump_seconds(c, prev, sid)
        prev = sid
    return total


WARP_SECONDS = {1: 15, 2: 20, 3: 25, 4: 30, 5: 40}  # one warp inside a system, by hull size, before modules
WARP_MIN, WARP_MAX = 8, 60


def warp_seconds(c, a: str | None, b: str) -> int:
    """Seconds to warp from where you are (site a, or None) to site b in this system: 0.6 to 1.4 times the
    hull's usual, the same every time for the same two spots. Warp modules and rigs help here too."""
    ship = active_ship(c)
    h = HULLS[ship["hull"]] if ship else {}
    base = WARP_SECONDS.get(h.get("size", 1), WARP_SECONDS[1])
    if h.get("shape") == "explorer":
        base *= EXPLORER_JUMP
    key = "|".join([c.location] + sorted((a or "space", b))).encode()
    dist = 0.6 + 0.8 * (zlib.crc32(key) % 1001) / 1000
    return round(max(WARP_MIN, min(WARP_MAX, base * dist * (1 - warp_bonus(c)))))


def fmt_duration(seconds: float) -> str:
    seconds = max(0, round(seconds))
    m, s = divmod(seconds, 60)
    return f"{m}m {s:02d}s" if m else f"{s}s"


def busy_reason(c) -> str | None:
    """Why you can't start something else right now (mid-warp, mid-jump, in a hack or mining run), or None."""
    if c.transit:
        return ("You're mid-warp: wait until you land." if c.transit.get("kind") == "warp"
                else "You're mid-jump between systems: wait until you arrive.")
    if c.mining and c.mining.get("afk"):
        return "Your lasers are on auto-mine: stop them first (or warp off, which stops them)."
    if c.game:
        what = {"hack": "hack", "mine": "mining run"}.get(c.game.get("type"), "mini-game")
        return f"You're in the middle of a {what}: finish it or warp off first."
    if c.flags.get("exp"):
        return f"You're on foot in **{c.flags['exp']['name']}**: get out first."
    if c.flags.get("sim"):
        from .simulator import busy_text  # imported here: tiny module, keeps universe's imports lean
        return busy_text(c)
    return None


def in_transit(c) -> bool:
    return bool(c.transit)


TRANSIT_MSG = "You're in transit between gates. Wait for the autopilot to arrive."


def hold_ambush(c) -> str | None:
    """Pirates jumped you somewhere fights can't be played (the website): keep the fight, saved, for Discord to
    start (c.flags["ambush"]). Until then you're pinned: no warping, docking or jumping away."""
    if not c.ambush:
        return None
    site, c.ambush = c.ambush, None
    c.flags["ambush"] = dict(site, system=c.location)
    return f"🚨 **{site['name']}!** You're tackled: fight them on the ⚔️ Fight page (or 🎮 Play in Discord)."


def pinned(c) -> str | None:
    """Why you can't move: pirates are holding you (a fight waiting for Discord), or None."""
    a = c.flags.get("ambush")
    if not a:
        return None
    if a.get("system") != c.location or c.docked:  # you were moved (cloned, towed) since: they've lost you
        c.flags.pop("ambush", None)
        return None
    return f"🚨 **{a['name']}** has you tackled: fight them first (⚔️ Fight on the website, or 🎮 Play in Discord)."


def transit_tick(c, now: float, camps: bool = True) -> str | None:
    """Move a trip along: you're in the last system whose jump has finished. Returns the arrival text once the
    whole trip is done (and sets c.ambush if a gate camp was waiting and camps is True), else None."""
    t = c.transit
    if not t:
        return None
    if t.get("kind") == "warp":  # a warp inside the system
        if t["legs"][-1] > now:
            return None
        c.transit, c.site = None, t["to"]
        text = f"🌌 Landed at **{t['name']}**."
        return text + _dock_on_arrival(c) if t.get("dock") else text
    done = sum(1 for end in t["legs"] if end <= now)
    if done:
        c.location = t["path"][min(done, len(t["path"])) - 1]
    if done < len(t["legs"]):  # still jumping (or, with a station picked, warping to it from the last gate)
        return None
    came_from = ([t["from"]] + t["path"])[-2]
    if t.get("station") and not t.get("camp"):  # 🛰️ flew to a station: warped to it from the gate, and docks
        st = STATIONS[t["station"]]
        c.transit, c.site, c.docked = None, f"station:{st['id']}", None
        return (f"🌌 Arrived in **{SYSTEMS[c.location]['name']}** ({sec_label(SYSTEMS[c.location]['sec'])}) and "
                f"warped to **{st['name']}**." + _dock_on_arrival(c))
    c.transit, c.site, c.docked = None, f"gate:{came_from}", None
    text = (f"🌌 Arrived in **{SYSTEMS[c.location]['name']}** "
            f"({sec_label(SYSTEMS[c.location]['sec'])}), at the **{SYSTEMS[came_from]['name']} gate**.")
    if t.get("camp") and camps:
        c.ambush = ambush_site(c, "camp")
        return text + " 🚨 **GATE CAMP!** Pirates were waiting on the gate."
    if t.get("camp"):
        text += " Wrecks litter the gate: a camp was here, but it has moved on."
    return text + " Warp to a station to dock."


NAV_PRACTICE = 0.25  # Navigation rank per gate jump with cargo aboard


def _dock_on_arrival(c) -> str:
    ok, msg = dock(c)
    return " " + msg if ok else f" You couldn't dock: {msg}"


def fly_to_station(c, station_id: str, now: float, rng: random.Random | None = None,
                   towers: list[dict] | None = None, wrecks: list[dict] | None = None) -> tuple[bool, str]:
    """🛰️ Set a station as your destination: the autopilot jumps you through the gates, warps you to the station
    and docks (a gate camp on the way stops the trip there, as ever). In this system it's just warp and dock."""
    st = STATIONS.get(station_id)
    if not st or st.get("pos_id") or st["system"] not in SYSTEMS:
        return False, "Unknown station."
    if c.docked == station_id:
        return False, f"You're already docked at **{st['name']}**."
    if c.transit:
        return False, TRANSIT_MSG
    if st["system"] != c.location:
        ok, msg = travel(c, st["system"], now, rng)
        t = c.transit
        if ok and t and t.get("path") and t["path"][-1] == st["system"] and not t.get("camp"):
            t["station"] = st["id"]  # one more leg: the warp from the gate to the station
            t["legs"].append(t["legs"][-1] + warp_seconds(c, f"gate:{([t['from']] + t['path'])[-2]}",
                                                          f"station:{st['id']}"))
            msg += f" Then on to **{st['name']}** to dock."
        return ok, msg
    notes = []
    if c.docked:
        ok, msg = undock(c)
        if not ok:
            return ok, msg
        notes.append(msg)
    if c.site == f"station:{st['id']}":
        ok, msg = dock(c)
        return ok, " ".join(notes + [msg])
    ok, msg = warp(c, f"station:{st['id']}", now, towers, wrecks)
    if ok and c.transit:
        c.transit["dock"] = True
        msg += " You'll dock when you land."
    return ok, " ".join(notes + [msg])


def travel(c, dest: str, now: float, rng: random.Random | None = None) -> tuple[bool, str]:
    """Start the autopilot along the gate route. Each jump takes jump_seconds(); c.transit holds the trip and
    transit_tick() moves it along. You arrive in space at the destination's gate from the last system.

    With rng, every system you jump into may have a gate camp (likelier in low security): the trip stops
    there, and you meet the camp when you arrive."""
    if c.transit:
        return False, TRANSIT_MSG
    if not c.flags.get("rustwing") or not active_ship(c):
        return False, "You need a ship of your own to leave the system."
    if pinned(c):
        return False, pinned(c)
    if in_wormhole(c):
        return False, "There are no gates in wormhole space. Scan down a wormhole out."
    if dest not in SYSTEMS:
        return False, "Unknown system."
    path = route(c.location, dest)
    if not path:
        return False, "You're already there." if path == [] else "No gate route there."
    if afk_ganked(c, now):
        return False, GANK_MSG
    cost = jump_cost(c) * len(path)
    if c.gold < cost:
        return False, f"Fuel for {len(path)} jump{'s' if len(path) > 1 else ''} costs **{cost} Cr**; you have {c.gold}."
    note = stop_afk(c, now, rng or random.Random())
    if c.ambush:  # pirates found your rig: no leaving until you've fought them
        return True, note
    note = note + "\n" if note else ""
    c.game = None
    camp = None
    if rng:
        for i, sid in enumerate(path):
            dodge = min(0.85, perk(c, "camp_dodge") + HULLS[active_ship(c)["hull"]].get("camp_dodge", 0.0))
            if rng.random() < gate_camp_chance(sid, c) * (1 - dodge):
                camp, path = sid, path[:i + 1]
                break
    cost = jump_cost(c) * len(path)
    c.gold -= cost
    legs, prev, t = [], c.location, now
    for sid in path:
        t += jump_seconds(c, prev, sid)
        legs.append(t)
        prev = sid
    c.transit = {"id": int(now * 1000), "from": c.location, "path": path, "legs": legs, "camp": bool(camp),
                 "cost": cost}
    c.docked, c.site = None, None
    via = " → ".join(SYSTEMS[s]["name"] for s in path)
    text = (f"{note}🚀 Autopilot engaged: {via} ({len(path)} jump{'s' if len(path) > 1 else ''}, {cost} Cr fuel). "
            f"Arriving <t:{int(legs[-1]) + 1}:R>.")
    if any(c.cargo.values()):  # hauling something: Navigation rank (practice, never PP)
        text += practice(c, "navigation", NAV_PRACTICE * len(path))
    return True, text


def threat_step(c) -> float:
    """How much each mining/hacking action raises the chance of pirates showing up. Wormholes count as 0.0."""
    sec = max(0.0, min(1.0, system(c).get("sec", 0.0)))
    return AMBUSH_RATE * (1 - sec) ** 2 * (HOSTILE_THREAT if territory(c) == "hostile" else 1)


def threat_label(threat: float) -> str:
    if threat < 0.04:
        return "🟢 Local is quiet"
    if threat < 0.12:
        return "🟡 Chatter on local"
    if threat < 0.25:
        return "🟠 Ships on directional scan"
    return "🔴 Hostiles inbound"


def sec_band(s: dict) -> str:
    """"high" (0.5+), "low" (above 0), "null" (0 and below) or "wh" (a wormhole system)."""
    if s.get("wh_class"):
        return "wh"
    sec = s.get("sec", 0.0)
    return "high" if sec >= 0.5 else "low" if sec > 0 else "null"


def band_pay(s: dict) -> float:
    """What fights in this system pay, times a high-sec fight: low-sec ×2, null-sec ×3, wormholes ×3."""
    return BAND_PAY[sec_band(s)]


def danger_floor(s: dict) -> int:
    """The lowest enemy level any fight in this system can have. High-sec (0.5+) is free; low-sec fights are at
    least 20 (a little more the lower the security), null-sec 30 and wormholes 40 (or their class level)."""
    b = sec_band(s)
    floor = BAND_FLOOR[b]
    if b == "low":
        floor += round(max(0.0, 0.4 - s.get("sec", 0.0)) * 10)  # 20 at 0.4 up to 23 at 0.1
    return max(floor, s.get("level", 0))


ANOMALY_SIZES = ["Minor", "", "Major", "Fortified"]


def anomaly_levels(sec: float) -> tuple[int, int]:
    """Combat anomalies roll a level in this range: high-sec has small ones a starter ship can take and bigger
    ones for frigates; low and null-sec range from cruiser work to battleship fleets."""
    if sec >= 0.5:
        return 2, 9
    return (BAND_FLOOR["low"], BAND_FLOOR["low"] + 8) if sec > 0 else (BAND_FLOOR["null"], BAND_FLOOR["null"] + 10)


PATROL_PAY = 0.8  # always-on high-sec pirate patrols pay a little less than an anomaly, but never run out


def patrol_level(sec: float) -> int:
    """Enemy level of the pirate patrol every high-sec system always has: 1 in a 1.0 system up to 4 at 0.5,
    so a starter ship has something to shoot for LP at any time."""
    return max(1, round((1 - max(0.5, min(1.0, sec))) * 8))


def space_danger(sec: float) -> int:
    """Enemy level of pirates who jump you here (anomalies: +2). High-sec stays starter-friendly: a Rustwing can
    take a 1.0 system's pirates; low-sec and null-sec need warships."""
    if sec >= 0.5:
        return max(1, round((1 - min(1.0, sec)) * 8))
    return danger_floor({"sec": sec})


ESCAPE_BASE = {1: 0.6, 2: 0.45, 3: 0.35, 4: 0.25, 5: 0.12}  # chance to warp off when jumped, by hull size
ESCAPE_MODS = {"afterburner": 0.1, "afterburner_t2": 0.15, "warp_accelerator": 0.12, "warp_accelerator_t2": 0.18}
ESCAPE_CAMP = 0.15  # a gate camp was waiting for you: harder to slip
ESCAPE_MAX = 0.9


# Warp scramblers: tacklers pin you down, a Warp Core Stabilizer (or a blockade runner's hull) cancels points.
SCRAMBLERS = {"reaver_scout": 1, "scav_raider": 1, "reaver_frigate": 1, "reaver_destroyer": 1, "reaver_cruiser": 1,
              "reaver_dread": 2, "sleeper_watchman": 1, "sleeper_archon": 2}
MAX_HEAT = 3  # overheats before the modules need a station repair
OVERHEAT_HULL = 0.03  # overheating scorches the hull a little


def scram_points(enemy_ids) -> int:
    """How hard these enemies hold you in place."""
    return sum(SCRAMBLERS.get(e, 0) for e in enemy_ids)


def warp_stability(ship: dict | None) -> int:
    """Scram points your ship shrugs off: Warp Core Stabilizers, plus a blockade runner's hull."""
    return int(ship_bonus(ship)["stab"]) if ship else 0


def site_scram(c, site: dict) -> int:
    """Scram points on you before an ambush starts: pirates outside high-sec bring a tackler, gate camps two."""
    if not site.get("ambush"):
        return 0
    if in_wormhole(c):
        return 1
    sec = system(c).get("sec", 1.0)
    if sec >= 0.5:
        return 0
    return 2 if site.get("name", "").endswith("gate camp") else 1


def heat(ship: dict | None) -> int:
    return (ship or {}).get("heat", 0)


def escape_chance(c, site: dict) -> float:
    """Your odds of warping off before pirates lock you down: small hulls align fastest, an afterburner and a warp
    accelerator help, and so does the Navigation board's gate-camp training."""
    ship = active_ship(c)
    if not ship:
        return 0.0
    p = ESCAPE_BASE.get(HULLS[ship["hull"]].get("size", 1), 0.12)
    fitted = set(ship.get("upgrades", []))
    for group in (("afterburner", "afterburner_t2"), ("warp_accelerator", "warp_accelerator_t2")):
        p += max((ESCAPE_MODS[m] for m in group if m in fitted), default=0.0)
    p += 2 * perk(c, "camp_dodge") + HULLS[ship["hull"]].get("escape", 0.0)
    if site.get("name", "").endswith("gate camp"):
        p -= ESCAPE_CAMP
    return round(max(0.05, min(ESCAPE_MAX, p)), 2)


def warp_off(c, site: dict, rng: random.Random) -> tuple[bool, str]:
    """Try to warp away from an ambush. Made it: you're off grid at a safe spot in the system (cargo and all).
    Didn't: they've got you, and the fight starts now."""
    chance = escape_chance(c, site)
    scram = site_scram(c, site)
    if scram > warp_stability(active_ship(c)):
        return False, (f"🔒 **Warp scrambled!** A tackler has a point on you ({scram} point{'s' if scram > 1 else ''}; "
                       "a Warp Core Stabilizer cancels them). Fight your way out.")
    if rng.random() < chance:
        c.site, c.game = None, None
        return True, (f"💨 **You warp off** before they can lock you down ({chance:.0%} chance). You drop out at a "
                      f"safe spot in {system(c)['name']}, cargo and all.")
    return False, f"🔒 **Warp scrambled!** ({chance:.0%} chance) They've got a point on you: fight your way out."


def ambush_site(c, kind: str = "ambush") -> dict:
    """A fight you didn't pick: pirates on a gate, or jumping you while you mine or hack."""
    s = system(c)
    sec = max(0.0, min(1.0, s.get("sec", 0.0)))
    names = {"camp": "Pirate gate camp", "ambush": "Pirate ambush"}
    name = "Sleeper response fleet" if in_wormhole(c) else names.get(kind, "Pirate ambush")
    return {"id": "ambush", "kind": "combat", "name": name, "enemies": s.get("enemies"),
            "level": max(s.get("level", 0), space_danger(sec)), "pay": 1.2, "ambush": True}


# ---------------------------------------------------------------- inside a system: sites, warping, docking
def anomalies(system_id: str, day: int) -> list[dict]:
    """Today's anomalies in a system. The same for everyone, and new every day."""
    s = SYSTEMS.get(system_id)
    if not s or not s.get("anomalies"):
        return []
    rng = random.Random(f"{day}:{system_id}")
    out = []
    for i in range(s["anomalies"]):
        kind = rng.choice(["combat", "combat", "ore", "relic"])
        aid = f"a{day % 1000}{system_id[:3]}{i}"
        if kind == "combat":
            label = rng.choice(["Reaver Staging Point", "Drone Swarm", "Ambushed Convoy", "Pirate Refuge", "Derelict Battleship"])
            lo, hi = anomaly_levels(s["sec"])
            level = rng.randint(lo, hi)
            size = ANOMALY_SIZES[min(len(ANOMALY_SIZES) - 1, (level - lo) * len(ANOMALY_SIZES) // (hi - lo + 1))]
            out.append({"id": aid, "kind": "combat", "name": f"{size} {label}".strip(), "enemies": s["enemies"],
                        "level": level, "pay": ANOMALY_PAY})
        elif kind == "ore":
            pool = list(dict.fromkeys(s["belts"] + (["korvium"] if s["sec"] < 0.6 else []) +
                                      (["aetherite"] if s["sec"] < 0.3 else [])))
            ore = rng.choice(pool) if pool else "veldite"
            out.append({"id": aid, "kind": "ore", "name": f"Rich {COMMODITIES[ore]['name']} Pocket", "ore": ore})
        else:
            label = rng.choice(["Derelict Data Cache", "Abandoned Research Hub", "Shattered Relay", "Silent Vault"])
            out.append({"id": aid, "kind": "relic", "name": label})
    return out


def _wreck_sites(wrecks):
    return [{"id": f"wreck:{w['id']}", "kind": "wreck", "name": w["name"], "wreck": w} for w in (wrecks or [])]


def _sig_sites(c, now: float) -> list[dict]:
    """The wormholes here that you've scanned down (or came through)."""
    return [{"id": f"sig:{w['id']}", "kind": "signature", "sig": w, "eol": J.eol(w, now),
             "name": f"Wormhole to {J.label(w['to'])}" + (" (generated)" if w.get("generated") else "")
                     + (" (end of life)" if J.eol(w, now) else "")}
            for w in J.known(c, now)]


def sites(c, now: float, towers: list[dict] | None = None, wrecks: list[dict] | None = None) -> list[dict]:
    """Everywhere you can warp to in this system: {id, kind, name, ...}. wrecks and towers: the ones here."""
    s = system(c)
    if in_wormhole(c):
        j = J.JSYS.get(c.location)
        if not j:
            return []
        out = [{"id": f"belt:{g}", "kind": "belt", "name": J.gas_name(g), "ore": g} for g in j["gases"]]
        for site in j["sites"]:
            if site["kind"] == "relic" or site.get("daily"):  # once a day per pilot
                out.append(dict(site, id=f"anom:{site['id']}", anomaly=f"{j['id']}-{site['id']}"))
            else:
                out.append(dict(site, id=f"site:{site['id']}"))
        by_moon = {t["moon"]: t for t in towers or []}
        from .pos import name as pos_name, size as pos_size, station_id as pos_station
        for t in towers or []:
            if pos_size(t)["dock"] and t.get("id"):
                out.append({"id": f"station:{pos_station(t)}", "kind": "station", "name": f"🏰 {pos_name(t)}",
                            "owner": None, "station": pos_station(t)})
        for i, mat in enumerate(j["moons"]):
            t = by_moon.get(i)
            name = f"Moon {i + 1} · {COMMODITIES[mat]['name']}" + (f" · 🏰 {t['owner_name']}'s tower" if t else "")
            out.append({"id": f"moon:{i}", "kind": "moon", "name": name, "moon": i, "mat": mat, "tower": t})
        from .expeditions import sites_here as exp_sites  # abandoned stations
        from .unknown import sites_here as unknown_sites
        return out + exp_sites(c, now) + unknown_sites(c, now) + _sig_sites(c, now) + _wreck_sites(wrecks)
    out = [{"id": f"station:{st['id']}", "kind": "station", "name": st["name"], "owner": st["owner"],
            "station": st["id"]} for st in s["stations"]]
    out += [{"id": f"gate:{g}", "kind": "gate", "name": f"{SYSTEMS[g]['name']} gate", "to": g} for g in s["gates"]]
    out += [{"id": f"belt:{o}", "kind": "belt", "name": f"{COMMODITIES[o]['name']} belt", "ore": o} for o in s["belts"]]
    for a in anomalies(c.location, day_of(now)):
        out.append(dict(a, id=f"anom:{a['id']}", anomaly=a["id"]))
    from .incursion import sites_here as incursion_sites  # 🦠 a Xeno incursion holding this system
    out += incursion_sites(c.location, now)
    from .beacon import sites_here as beacon_sites  # 🛸 Xeno Leviathans called by a beacon (null-sec)
    out += beacon_sites(c.location, now)
    from .colony import sites_here as colony_sites  # 🪺 Xeno colonies opened with Hive Coordinates
    out += colony_sites(c.location, now)
    from .planets import sites_here as planet_sites  # 🌍 planets you can colonize (and yours)
    out += planet_sites(c.location, c)
    if s.get("sec", 0) >= 0.5:  # beginner LP: a small pirate patrol that's always there and never runs out
        out.append({"id": "site:patrol", "kind": "combat", "name": "Pirate patrol", "enemies": s.get("enemies"),
                    "level": patrol_level(s["sec"]), "pay": PATROL_PAY, "patrol": True})
    out += [dict(site, id=f"site:{site['id']}", kind="combat") for site in s.get("sites", [])]
    from .security import sites_here  # your accepted security missions in this system
    out += sites_here(c)
    from .quests import sites_here as quest_sites  # 📖 your quest fights in this system
    out += quest_sites(c)
    from .expeditions import sites_here as exp_sites  # derelicts and planetary distress calls
    out += exp_sites(c, now)
    from .relichunt import sites_here as relic_sites  # your pinned-down relic hunts (only you can see them)
    out += relic_sites(c)
    from .unknown import sites_here as unknown_sites  # ❔ unknown signatures you've locked
    from .piracy import sites_here as contact_sites  # 🏴‍☠️ haulers and miners to help or rob
    return out + contact_sites(c, now) + unknown_sites(c, now) + _sig_sites(c, now) + _wreck_sites(wrecks)


def here(c, now: float, towers: list[dict] | None = None, wrecks: list[dict] | None = None) -> dict | None:
    """The site you're at, if any."""
    return next((x for x in sites(c, now, towers, wrecks) if x["id"] == c.site), None)


def loot_wreck(c, wreck: dict) -> tuple[bool, str, dict]:
    """Scoop what you can from a wreck. Returns (ok, message, what's left in it)."""
    if c.site != f"wreck:{wreck['id']}":
        return False, "Warp to the wreck first.", wreck["items"]
    if not active_ship(c):
        return False, "You need a ship.", wreck["items"]
    left, got, haul = {}, [], {}
    for item, n in wreck["items"].items():
        k = add_cargo(c, item, n)
        if k:
            got.append(f"{k} {COMMODITIES[item]['name']}")
            haul[item] = k
        if k < n:
            left[item] = n - k
    if not got:
        return False, "Your hold is full.", left
    return True, (f"🛰️ Scooped {', '.join(got)} from the wreck." + (" Your hold is full; some is still in there." if left else "")), left


def site_done(c, anomaly_id: str, now: float) -> bool:
    return c.done.get(anomaly_id) == day_of(now)


CLEARED_HOURS = 6  # a fixed combat site you cleared stays clear (for you) this long, then pirates move back in


def site_key(c, site: dict) -> str:
    """The key a fixed combat site is remembered by once you clear it."""
    return f"{c.location}/{site['id']}"


def mark_cleared(c, site: dict, now: float) -> None:
    """You won at a site. Anomalies are done for the day; fixed combat sites for CLEARED_HOURS. The always-on
    highsec pirate patrol and your own mission sites are left alone (missions vanish when completed anyway)."""
    if site.get("anomaly"):
        mark_done(c, site["anomaly"], now)
    elif site.get("id", "").startswith("site:") and not site.get("patrol"):
        held = {k: v for k, v in c.flags.get("cleared", {}).items() if v > now}  # forget the expired ones
        held[site_key(c, site)] = now + CLEARED_HOURS * 3600
        c.flags["cleared"] = held


def cleared(c, site: dict, now: float) -> bool:
    """Is this site cleared for you, so it leaves your warp list until it respawns?"""
    if site.get("anomaly"):
        return site_done(c, site["anomaly"], now)
    if site.get("kind") in ("derelict", "planet"):
        from .expeditions import done as exp_done, run as exp_run
        eid = (site.get("derelict") or site.get("call") or {}).get("id")
        return bool(eid) and exp_done(c, eid) and not exp_run(c)
    if site.get("id", "").startswith("site:") and not site.get("patrol"):
        return c.flags.get("cleared", {}).get(site_key(c, site), 0) > now
    return False


def mark_done(c, anomaly_id: str, now: float) -> None:
    day = day_of(now)
    c.done = {k: v for k, v in c.done.items() if v == day}  # forget older days
    c.done[anomaly_id] = day


def warp(c, site_id: str, now: float, towers: list[dict] | None = None,
         wrecks: list[dict] | None = None) -> tuple[bool, str]:
    if c.transit:
        return False, TRANSIT_MSG
    if c.docked:
        return False, "Undock first."
    if c.flags.get("exp"):
        return False, f"You're on foot in **{c.flags['exp']['name']}**: get back to your ship first (Leave)."
    if pinned(c):
        return False, pinned(c)
    target = next((x for x in sites(c, now, towers, wrecks) if x["id"] == site_id), None)
    if not target:
        return False, "Nothing there any more."
    if c.site == site_id:
        return False, f"You're already at {target['name']}."
    if afk_ganked(c, now):
        return False, GANK_MSG
    note = stop_afk(c, now, random.Random())
    if c.ambush:  # pirates found your rig: no warping off until you've fought them
        return True, note
    note = note + "\n" if note else ""
    secs = warp_seconds(c, c.site, site_id)
    c.transit = {"id": int(now * 1000), "kind": "warp", "from": c.location, "path": [c.location],
                 "to": site_id, "name": target["name"], "legs": [now + secs], "camp": False}
    c.site, c.game = None, None
    return True, f"{note}🌌 Warping to **{target['name']}**, landing <t:{int(now + secs) + 1}:R>."


def _dock_refusal(c, st: dict) -> str | None:
    """Why a faction's station turns you away (bad standing), or None."""
    if not st["owner"]:
        return None
    v = standing(c, st["owner"])
    name = FACTIONS[st["owner"]]["name"]
    if v <= DOCK_BAN:
        return f"your standing with the {name} is **{v:+.2f}**: you're banned from their stations"
    own_turf = st["owner"] == control_of(st["system"])
    if own_turf and v <= HOSTILE_DOCK and st["id"] != c.clone.get("station"):
        return f"the {name} hold this system and your standing with them is **{v:+.2f}**"
    return None


def dock_fee(c, st: dict | None = None) -> int:
    """The bribe a hostile station wants to let you dock anyway (0 if it would let you in for free)."""
    if st is None:
        st = STATIONS.get((c.site or "").split(":", 1)[1]) if (c.site or "").startswith("station:") else None
    if not st or st.get("pos_id") or not _dock_refusal(c, st):
        return 0
    return int(round(DOCK_FEE * -standing(c, st["owner"]), -2))


def dock(c, pay: bool = False) -> tuple[bool, str]:
    """pay: hand over the docking fee if this station's faction would otherwise turn you away."""
    if c.docked:
        return False, "You're already docked."
    if not (c.site or "").startswith("station:"):
        return False, "Warp to a station first."
    if pinned(c):
        return False, pinned(c)
    st = STATIONS.get(c.site.split(":", 1)[1])
    if not st or st["system"] != c.location:
        return False, "That station isn't here."
    if st.get("pos_id"):
        from .pos import can_dock
        why = can_dock(c, st)
        if why:
            return False, why
    why = _dock_refusal(c, st)
    fee_note = ""
    if why:
        fee = dock_fee(c, st)
        if not pay:
            return False, (f"🛃 **{st['name']}** refuses docking: {why}. They don't trust you, but traffic control "
                           f"will look the other way for a **{fee:,} Cr** docking fee ({DOCK_FEE // 10:,} Cr per -0.1 "
                           "standing). Pay it to dock, then pay 🏛️ **reparations** inside to mend your standing.")
        if c.gold < fee:
            return False, f"🛃 The docking fee is **{fee:,} Cr**; you have {c.gold:,}."
        c.gold -= fee
        fee_note = (f" 🛃 Paid a **{fee:,} Cr** docking fee. Mend your standing with 🏛️ **Reparations** "
                    "(⚖️ Factions) while you're here.")
    c.docked, c.site, c.game = st["id"], None, None
    stored_note = fee_note
    parts = c.flags.pop("aboard_parts", None) or {}
    for pid, n in parts.items():  # 🔧 modules found in fights
        store_add(c, st["id"], pid, n)
    if parts:
        stored_note += f" 🔧 {sum(parts.values())} module{'s' if sum(parts.values()) != 1 else ''} you found went into storage here."
    who = f"{st['player_name']}'s structure" if st.get("pos_id") else owner_name(st["owner"])
    from .relichunt import deliver  # relic hunts are handed in where they were posted
    handed = "".join("\n" + x for x in deliver(c))
    return True, f"🛬 Docked at **{st['name']}** ({who}).{stored_note}{handed}"


def reparation_offer(c) -> tuple[str, float] | None:
    """(faction, how far below 0 you are) if you're docked at a station of a faction that dislikes you."""
    st = STATIONS.get(c.docked) if c.docked else None
    if not st or not st["owner"] or st.get("pos_id"):
        return None
    v = standing(c, st["owner"])
    return (st["owner"], -v) if v < 0 else None


def reparations(c, amount: float) -> tuple[bool, str]:
    """🏛️ Pay the faction that owns this station to raise your standing with it (never past 0). amount in points."""
    offer = reparation_offer(c)
    if not offer:
        return False, "Reparations are paid at the stations of a faction that dislikes you."
    fac, debt = offer
    step = round(min(max(0.1, float(amount)), debt), 2)
    cost = int(round(step * REPARATION))
    if c.gold < cost:
        return False, f"That's **{cost:,} Cr**; you have {c.gold:,}."
    c.gold -= cost
    c.standing[fac] = round(min(0.0, standing(c, fac) + step), 2)
    f = FACTIONS[fac]
    return True, (f"🏛️ Paid **{cost:,} Cr** in reparations to the {f['emoji']} {f['name']}: standing "
                  f"**{c.standing[fac]:+.2f}** (+{step:.2f}).")


def undock(c) -> tuple[bool, str]:
    if not c.docked:
        return False, "You're not docked."
    if not c.flags.get("rustwing") or not active_ship(c):
        return False, "You need a ship of your own to undock."
    if c.flags.get("sim"):
        return False, busy_reason(c)
    from .sorties import away
    if away(c):
        return False, away(c)
    name = STATIONS[c.docked]["name"]
    c.site, c.docked = f"station:{c.docked}", None
    return True, f"🚀 Undocked from **{name}**. You're in space."


def jump_gate(c, now: float, rng: random.Random | None = None) -> tuple[bool, str]:
    if c.transit:
        return False, TRANSIT_MSG
    if c.flags.get("exp"):
        return False, f"You're on foot in **{c.flags['exp']['name']}**: get back to your ship first (Leave)."
    if not (c.site or "").startswith("gate:"):
        return False, "Warp to a gate first."
    return travel(c, c.site.split(":", 1)[1], now, rng)


def analyze(c, site: dict, now: float, rng: random.Random) -> tuple[bool, str]:
    """Hack a relic/data anomaly. Once a day; the better your scanners, the better the odds."""
    if site.get("kind") != "relic":
        return False, "There's nothing to analyze here."
    if site_done(c, site["anomaly"], now):
        return False, "You've already stripped this site today."
    mark_done(c, site["anomaly"], now)
    chance = min(0.9, 0.35 * max(0.5, scan_strength(c)))
    if rng.random() >= chance:
        return True, f"🔐 The cache's security fried your analyzer ({chance:.0%} odds)." + practice(c, "hacking", 0.3)
    pp = practice(c, "hacking", 1.0)  # Hacking rank (practice, never PP)
    sec = system(c).get("sec", 0.5)
    table = [("data_cores", 2, 6), ("neural_lattice", 1, 3)] + ([("sleeper_relics", 1, 2)] if sec < 0.3 else [])
    item, lo, hi = rng.choice(table)
    text = take_loot(c, {item: rng.randint(lo, hi)})
    return True, f"🔓 Cracked it. {text}" + pp


# ---------------------------------------------------------------- market (prices live in game/market.py)
def day_of(now: float) -> int:
    return int(now // 86400)


def market_price(system_id: str, item: str, now: float, pressure: float = 0.0) -> float:
    """The mid price: halfway between what stations sell at and what they pay."""
    return M.mid(system_id, item, now, pressure)


def sales_tax(c) -> float:
    st = station(c)
    if st and st["owner"] == "compact" and good_standing(c, "compact"):
        return 0.0  # the Compact's smugglers' prices
    return order_tax(c)


def order_tax(c) -> float:
    """Tax on order fills (they happen while you're away, so no station perk applies)."""
    return max(0.0, SALES_TAX - perk(c, "sales_tax"))


def buy_price(c, system_id: str, item: str, now: float, pressure: float = 0.0) -> float:
    return M.ask(system_id, item, now, pressure) * (1 - perk(c, "broker")) * (1 - price_discount(c))


def sell_price(c, system_id: str, item: str, now: float, pressure: float = 0.0) -> float:
    bonus = perk(c, "sell_bonus") + (perk(c, "salvage_bonus") if COMMODITIES[item]["cat"] == "salvage" else 0)
    return M.bid(system_id, item, now, pressure) * (1 + bonus) * (1 - sales_tax(c))


def fmt_price(p: float) -> str:
    return f"{p:,.2f}" if p < 10 else f"{p:,.0f}"


def can_buy(item: str) -> bool:
    return COMMODITIES[item]["cat"] in M.BUYABLE and not COMMODITIES[item].get("colony")


def see_market(c, now: float, book=None) -> None:
    """Remember this system's prices: without a market scanner, that's all you know about other systems."""
    book = book or M.MemoryBook()
    c.intel[c.location] = {i: round(M.mid(c.location, i, now, book.get(c.location, i, now)), 2)
                           for i in COMMODITIES if M.traded(i)}
    c.intel[c.location]["_t"] = now


def _bulk(unit: float, qty: int, sign: int, item: str = "") -> tuple[float, float]:
    """(average unit price, pressure change) for trading qty at once: big trades move the price as they go.
    Equipment (probes, fuel, tower kits) comes from stock and doesn't."""
    if COMMODITIES.get(item, {}).get("cat") == "equipment":
        return unit, 0.0
    delta = M.pressure_delta(unit * qty)
    return unit * math.exp(sign * delta / 2), sign * delta


def buy_goods(c, item: str, qty: int, now: float, book=None) -> tuple[bool, str]:
    book = book or M.MemoryBook()
    if not has_service(c, "market"):
        return False, "There's no market here."
    if item not in COMMODITIES or not can_buy(item):
        return False, "Nobody sells that here. Place a buy order and wait for sellers."
    if not active_ship(c):
        return False, "You need a ship's cargo hold to carry goods."
    unit = buy_price(c, c.location, item, now, book.get(c.location, item, now))
    qty = min(qty, int(cargo_free(c) / COMMODITIES[item]["vol"] + 1e-9))
    while qty > 0 and math.ceil(_bulk(unit, qty, 1, item)[0] * qty) > c.gold:
        qty = min(qty - 1, int(qty * 0.9))
    if qty <= 0:
        return False, "You can't afford any, or your hold is full."
    avg, delta = _bulk(unit, qty, 1, item)
    cost = math.ceil(avg * qty)
    c.gold -= cost
    add_cargo(c, item, qty)
    book.add(c.location, item, delta, now)
    moved = f" Your buying pushed the price up {math.exp(delta) - 1:.0%}." if delta >= 0.01 else ""
    return True, f"Bought **{qty:,} {COMMODITIES[item]['name']}** for {cost:,} Cr ({fmt_price(avg)} each).{moved}"


TRADE_PRACTICE_CR = 25_000  # Trade rank: a point of practice per this much sold (at most 3 a sale)


def sell_goods(c, item: str, qty: int, now: float, book=None) -> tuple[bool, str]:
    book = book or M.MemoryBook()
    if not has_service(c, "market"):
        return False, "There's no market here."
    if not M.traded(item):
        return False, "Nobody here will buy that."
    qty = min(qty, mats_on_hand(c, item))  # your hold and this station's storage both count
    if qty <= 0:
        return False, "You don't have any of that here."
    unit = sell_price(c, c.location, item, now, book.get(c.location, item, now))
    avg, delta = _bulk(unit, qty, -1, item)
    total = int(avg * qty)
    _use_mats(c, {item: qty})
    c.gold += total
    book.add(c.location, item, delta, now)
    from . import quests as Q
    Q.note(c, "sell")
    tax = round(sales_tax(c) * 100, 1)
    moved = (f" Dumping that much dropped the price here {1 - math.exp(delta):.0%}; it recovers over a few hours."
             if delta <= -0.01 else "")
    rank = practice(c, "trade", min(3.0, total / TRADE_PRACTICE_CR))  # Trade rank (practice, never PP)
    return True, (f"Sold **{qty:,} {COMMODITIES[item]['name']}** for **{total:,} Cr** "
                  f"({fmt_price(avg)} each after {tax:g}% tax).{moved}{rank}")


REMOTE_FEE = 0.05  # selling goods stored at another station, from wherever you are


def sell_remote(c, st: str, item: str, qty: int, now: float, book=None) -> tuple[bool, str]:
    """Sell goods sitting in your hangar at station st without flying there, for a REMOTE_FEE broker cut."""
    book = book or M.MemoryBook()
    if st not in STATIONS or "market" not in STATIONS[st]["services"]:
        return False, "That station has no market."
    if not M.traded(item):
        return False, "Nobody will buy that."
    have = c.stash.get(st, {}).get(item, 0)
    qty = min(qty, have)
    if qty <= 0:
        return False, f"You have no {COMMODITIES[item]['name']} stored at {STATIONS[st]['name']}."
    sys_id = STATIONS[st]["system"]
    unit = sell_price(c, sys_id, item, now, book.get(sys_id, item, now)) * (1 - REMOTE_FEE)
    avg, delta = _bulk(unit, qty, -1, item)
    total = int(avg * qty)
    hangar = c.stash[st]
    hangar[item] -= qty
    if not hangar[item]:
        del hangar[item]
    if not hangar:
        del c.stash[st]
    c.gold += total
    book.add(sys_id, item, delta, now)
    from . import quests as Q
    Q.note(c, "sell")
    practice(c, "trade", min(3.0, total / TRADE_PRACTICE_CR))
    return True, (f"📡 Sold **{qty:,} {COMMODITIES[item]['name']}** stored at {STATIONS[st]['name']} for "
                  f"**{total:,} Cr** ({fmt_price(avg)} each, after tax and the {REMOTE_FEE:.0%} remote broker fee).")


def remote_goods(c) -> list[tuple[str, str, int]]:
    """(station, item, qty) for goods stored at stations other than this one that their market buys."""
    out = []
    for st, goods in c.stash.items():
        if st == c.docked or st not in STATIONS or "market" not in STATIONS[st]["services"]:
            continue
        for item, n in goods.items():
            if n > 0 and item in COMMODITIES and M.traded(item):
                out.append((st, item, n))
    return out


# ---------------------------------------------------------------- station trading: orders and the station hangar
def order_fee(c) -> float:
    return max(0.0, M.BROKER_FEE - perk(c, "broker") / 2)


def place_order(c, side: str, item: str, code: int, qty: int, now: float) -> tuple[bool, str]:
    """A buy order (credits held in escrow) or a sell order (goods taken from your hold and storage here)."""
    if not has_service(c, "market"):
        return False, "There's no market here."
    if not M.traded(item) or side not in ("buy", "sell") or code not in (0, 1, 2, 3):
        return False, "You can't place that order."
    if side == "buy" and COMMODITIES[item].get("colony"):
        return False, (f"No trader here sells **{COMMODITIES[item]['name']}**: it only comes from 🌍 planet colonies. "
                       "Run a colony, or get it from a pilot who does (🤝 Trade with a pilot).")
    if len(c.orders) >= M.MAX_ORDERS:
        return False, f"You can have {M.MAX_ORDERS} orders at once. Cancel one first."
    price = round(M.preset_price(side, code, c.location, item, now), 2)
    fee_rate = order_fee(c)
    if side == "buy":
        qty = min(qty, int(c.gold / (price * (1 + fee_rate))))
        if qty <= 0:
            return False, "You can't afford that order."
        escrow = math.ceil(price * qty)
        fee = math.ceil(escrow * fee_rate)
        c.gold -= escrow + fee
    else:
        qty = min(qty, mats_on_hand(c, item))  # your hold and this station's storage both count
        if qty <= 0:
            return False, "You don't have any of that here."
        fee = math.ceil(price * qty * fee_rate)
        if c.gold < fee:
            return False, f"The broker fee is {fee:,} Cr."
        c.gold -= fee
        _use_mats(c, {item: qty})
    oid = max([o["id"] for o in c.orders] + [0]) + 1
    c.orders.append({"id": oid, "side": side, "item": item, "qty": qty, "total": qty, "price": price,
                     "station": c.docked, "system": c.location, "placed": now, "checked": now, "frac": 0.0})
    hours = M.eta_hours(side, price, c.location, item, qty, now)
    eta = ("under an hour" if hours < 1 else f"about {hours:.0f} h" if hours < 72
           else "a long time at today's prices")
    return True, (f"📝 {'Buy' if side == 'buy' else 'Sell'} order: **{qty:,} {COMMODITIES[item]['name']}** at "
                  f"{fmt_price(price)} Cr (broker fee {fee:,} Cr). Fills in {eta} if the market holds.")


def settle_orders(c, now: float) -> list[str]:
    """Fill orders for the time that passed. Buy fills go to that station's hangar; sell fills pay you."""
    notes = []
    for o in list(c.orders):
        filled, paid = M.settle(o, now, order_tax(c))
        if filled:
            name = COMMODITIES[o["item"]]["name"]
            where = STATIONS[o["station"]]["name"]
            if o["side"] == "buy":
                hangar = c.stash.setdefault(o["station"], {})
                hangar[o["item"]] = hangar.get(o["item"], 0) + filled
                notes.append(f"📥 Buy order: {filled:,} {name} bought at {where} (in the station hangar there).")
            else:
                c.gold += int(paid)
                notes.append(f"📤 Sell order: {filled:,} {name} sold at {where} for {int(paid):,} Cr.")
        if o["qty"] <= 0:
            c.orders.remove(o)
            notes.append(f"✅ Your {o['side']} order for {COMMODITIES[o['item']]['name']} at "
                         f"{STATIONS[o['station']]['name']} is complete.")
    return notes


def cancel_order(c, oid: int) -> tuple[bool, str]:
    o = next((o for o in c.orders if o["id"] == oid), None)
    if not o:
        return False, "No such order."
    if o["station"] != c.docked:
        return False, f"Cancel it at {STATIONS[o['station']]['name']}, where it was placed."
    c.orders.remove(o)
    name = COMMODITIES[o["item"]]["name"]
    if o["side"] == "buy":
        refund = int(o["qty"] * o["price"])
        c.gold += refund
        return True, f"Cancelled. {refund:,} Cr of escrow refunded (the broker fee isn't)."
    hangar = c.stash.setdefault(o["station"], {})
    hangar[o["item"]] = hangar.get(o["item"], 0) + o["qty"]
    return True, f"Cancelled. {o['qty']:,} {name} went to the station hangar."


def _fmt_moved(moved: dict) -> str:
    return ", ".join(f"{n:,} {COMMODITIES[i]['name']}" for i, n in moved.items())


def store_cargo(c, item: str | None = None, qty: int | None = None) -> tuple[bool, str]:
    """Move cargo from your ship's hold into this station's storage, where it stays until you come back for it.
    item None: everything; qty None: the whole stack."""
    if not c.docked:
        return False, "Dock at a station to store cargo."
    if not c.cargo:
        return False, "Your hold is empty."
    items = [item] if item else list(c.cargo)
    hangar = c.stash.setdefault(c.docked, {})
    moved = {}
    for i in items:
        n = c.cargo.get(i, 0) if qty is None else min(qty, c.cargo.get(i, 0))
        if n <= 0:
            continue
        take_cargo(c, i, n)
        hangar[i] = hangar.get(i, 0) + n
        moved[i] = n
    if not hangar:
        c.stash.pop(c.docked, None)
    if not moved:
        return False, "You don't have that aboard."
    return True, f"🏬 Stored {_fmt_moved(moved)} at **{STATIONS[c.docked]['name']}**."


def load_cargo(c, item: str | None = None, qty: int | None = None) -> tuple[bool, str]:
    """Move items from this station's storage into your ship's hold, as much as fits."""
    if not c.docked:
        return False, "Dock at a station to load from its storage."
    hangar = c.stash.get(c.docked, {})
    if not hangar:
        return False, "Your storage here is empty."
    if not active_ship(c):
        return False, "You need a ship to carry it."
    moved, full = {}, False
    for i in ([item] if item else list(hangar)):
        want = hangar.get(i, 0) if qty is None else min(qty, hangar.get(i, 0))
        if want <= 0:
            continue
        k = add_cargo(c, i, want)
        if k:
            moved[i] = k
            hangar[i] -= k
            if not hangar[i]:
                del hangar[i]
        full = full or k < want
    if not hangar:
        c.stash.pop(c.docked, None)
    if not moved:
        return False, "Your hold is full." if full else "That isn't in storage here."
    return True, f"📦 Loaded {_fmt_moved(moved)}." + (" Your hold is full: the rest stays in storage." if full else "")


def jettison(c, item: str) -> tuple[bool, str]:
    """Dump a stack out of the hold, in space. It's gone."""
    if c.docked:
        return False, "Store it at the station instead: you can only jettison in space."
    if c.transit:
        return False, TRANSIT_MSG
    n = c.cargo.get(item, 0)
    if not n:
        return False, "You don't have that aboard."
    take_cargo(c, item, n)
    return True, f"🗑️ Jettisoned {n:,} {COMMODITIES[item]['name']}. It drifts off into the dark."


def collect_stash(c) -> tuple[bool, str]:
    """Move what's in this station's hangar into your ship's hold."""
    hangar = c.stash.get(c.docked or "", {})
    if not hangar:
        return False, "Your hangar here is empty."
    if not active_ship(c):
        return False, "You need a ship to carry it."
    got = []
    for item, n in list(hangar.items()):
        k = add_cargo(c, item, n)
        if k:
            got.append(f"{k:,} {COMMODITIES[item]['name']}")
        hangar[item] = n - k
        if not hangar[item]:
            del hangar[item]
    if not hangar:
        c.stash.pop(c.docked, None)
    if not got:
        return False, "Your hold is full."
    return True, "📦 Loaded " + ", ".join(got) + (". Some is still in the hangar (hold full)." if hangar else ".")


# ---------------------------------------------------------------- mining and refining
def mineable(c) -> list[str]:
    """Ores in this system's belts that you're licensed to mine."""
    return [o for o in system(c).get("belts", []) if licensed(c, o)]


def licensed(c, ore: str) -> bool:
    return not COMMODITIES[ore].get("unlock") or bool(perk(c, COMMODITIES[ore]["unlock"]))


# ---------------------------------------------------------------- belts run dry: a shared daily stock per belt
BELT_SIZE = {"high": 3000, "low": 5000, "null": 8000, "wormhole": 15000}  # ore a belt holds each day (wormholes: the big ones)


class MemoryBelts:
    """Belt stock kept in memory (tests, or a bot without a database). The database replaces it (BELTS)."""
    def __init__(self):
        self._mined: dict[tuple[str, str], tuple[int, int]] = {}  # (system, ore) -> (day, units mined)

    def mined(self, system: str, ore: str, day: int) -> int:
        d, n = self._mined.get((system, ore), (day, 0))
        return n if d == day else 0

    def add_mined(self, system: str, ore: str, day: int, units: int) -> None:
        self._mined[(system, ore)] = (day, self.mined(system, ore, day) + units)


BELTS = MemoryBelts()  # game.db.Database puts itself here, so every player mines the same belts


def belt_size(system_id: str) -> int:
    if system_id not in SYSTEMS:
        return BELT_SIZE["wormhole"]
    sec = SYSTEMS[system_id]["sec"]
    return BELT_SIZE["high" if sec >= 0.5 else "low" if sec > 0 else "null"]


def belt_left(system_id: str, ore: str, now: float) -> int:
    """Ore still in this belt today (everyone mines the same belt; it regrows at midnight UTC)."""
    return max(0, belt_size(system_id) - BELTS.mined(system_id, ore, day_of(now)))


def belt_take(system_id: str, ore: str, units: int, now: float) -> int:
    units = min(units, belt_left(system_id, ore, now))
    if units > 0:
        BELTS.add_mined(system_id, ore, day_of(now), units)
    return max(0, units)


def belt_regrows(now: float) -> int:
    return (day_of(now) + 1) * 86400


def belt_note(system_id: str, ore: str, now: float) -> str:
    left = belt_left(system_id, ore, now)
    if not left:
        return f"mined out, regrows <t:{belt_regrows(now)}:R>"
    return f"{left / belt_size(system_id):.0%} left"


MINING_PP_CR = 3000  # Mining PP: one per this much ore value mined
TRADE_PP_CR = 6000  # Trade PP: one per this much sold
NAV_PP_JUMP = 0.25  # Navigation PP per gate jumped
SCAN_PP = 0.5  # Exploration PP per signature resolved
DIPLO_PP = 1.5  # Diplomacy PP per point of standing gained
WH_PP = 0.25  # Exploration PP per wormhole jumped


AFK_GAME_MINUTES = 7.5  # auto-mining earns one played mining game's worth every this many minutes...
AFK_GAME_POINTS = 11  # ...a decent player's game: about 11 richness points (x laser unit) over 8 cycles
AFK_MAX_HOURS = 4  # the lasers shut down after this long: come back and restart them
GANK_MIN_MINUTES = 20  # outside high-sec, gankers can find an auto-mining rig, but never in its first 20 minutes
GANK_MSG = ("🚨 **Pirates have your mining rig tackled!** You can't warp, jump or dock until you deal with them: "
            "press ⚔️ **Fight the gankers** when you're ready.")


def gank_at(c, start: float, rng: random.Random) -> float | None:
    """When gankers will jump an auto-mining run started now, or None if they won't (high-sec, or not before the
    lasers shut down). Pirates find an unattended rig at the same rate they'd find you playing the mining game,
    but never sooner than GANK_MIN_MINUTES."""
    sec = system(c).get("sec", 1.0)
    if not in_wormhole(c) and sec >= 0.5:
        return None
    step = AMBUSH_RATE if in_wormhole(c) else threat_step(c)
    if step <= 0:
        return None
    survive_game = 1.0
    for k in range(1, (c.game or {}).get("cycles", 8) + 1):
        survive_game *= max(0.0, 1 - k * step)
    if survive_game <= 0:
        minutes = GANK_MIN_MINUTES
    else:
        per_minute = survive_game ** (1 / AFK_GAME_MINUTES)  # chance the rig goes unnoticed for another minute
        minutes = max(GANK_MIN_MINUTES, math.log(max(1e-12, rng.random())) / math.log(per_minute))
    if minutes >= AFK_MAX_HOURS * 60:
        return None
    return start + minutes * 60


def afk_ganked(c, now: float) -> bool:
    """Gankers have tackled this pilot's auto-mining rig (the lasers are stopped and they can't leave)."""
    run = c.mining
    return bool(run and run.get("afk") and run.get("gank_at") and now >= run["gank_at"])


def afk_units(c, now: float) -> int:
    """Ore an auto-mining run has cut so far (before hold space and what's left in the belt)."""
    run = c.mining
    if not run or not run.get("afk"):
        return 0
    end = min(now, run["gank_at"]) if run.get("gank_at") else now  # the lasers stop when gankers tackle you
    minutes = min(max(0.0, end - run["start"]) / 60, AFK_MAX_HOURS * 60)
    return int(minutes / AFK_GAME_MINUTES * AFK_GAME_POINTS * run["cycles"] / 8 * run["unit"])


def afk_ambushed(c, run: dict, now: float, rng: random.Random) -> bool:
    """Pirates find an unattended rig at the same rate they'd find you playing the mining game for as long."""
    step = threat_step(c)
    if step <= 0:
        return False
    survive_game = 1.0
    for k in range(1, run["cycles"] + 1):
        survive_game *= max(0.0, 1 - k * step)
    games = min(max(0.0, now - run["start"]) / 60, AFK_MAX_HOURS * 60) / AFK_GAME_MINUTES
    return rng.random() > survive_game ** games


AFK_PRACTICE_CR = 40_000  # Mining rank from auto-mining: a point per this much ore (half what mining by hand gives)


def stop_afk(c, now: float, rng: random.Random | None = None) -> str:
    """Shut the lasers down and bank the ore: into the hold, as far as it and the belt go. "" if not auto-mining."""
    run = c.mining
    if not run or not run.get("afk"):
        return ""
    want = afk_units(c, now)
    ganked = afk_ganked(c, now)
    c.mining = None
    if c.location != run["system"] or not active_ship(c):
        return ""
    if run.get("belt"):
        want = min(want, belt_left(run["system"], run["ore"], now))
    got = add_cargo(c, run["ore"], want) if want > 0 else 0
    if run.get("belt") and got:
        belt_take(run["system"], run["ore"], got, now)
    ore = COMMODITIES[run["ore"]]
    note = (f"⛏️ Auto-mining stopped: **{got:,} {ore['name']}** went into your hold"
            + (" (it's full)" if got < want else "") + ".")
    note += practice(c, "mining", min(3.0, got * ore["price"] / AFK_PRACTICE_CR))  # unattended: half the practice
    if ganked:  # they've been sitting on you: the fight starts now, no slipping away first
        c.ambush = dict(ambush_site(c, "ambush"), name="Gankers on your mining rig", gank=True)
        note += "\n🚨 **You turn to face the gankers.**"
    elif "gank_at" not in run and rng and afk_ambushed(c, run, now, rng):  # high-sec (and runs from before gankers)
        c.ambush = ambush_site(c, "ambush")
        note += "\n🚨 **Pirates found your unattended rig!** You're tackled: fight your way out."
    return note


def finish_old_run(c) -> str:
    """Saves from before the mining mini-game may still have a timed mining run going: pay it out, full, once."""
    if c.mining and c.mining.get("afk"):
        return ""  # a current auto-mining run: it keeps going
    run, c.mining = c.mining, None
    if not run or run.get("ore") not in COMMODITIES or not active_ship(c):
        return ""
    got = add_cargo(c, run["ore"], int(OLD_RUN_UNITS * max(0.5, mining_power(c, run["ore"])) * run.get("mult", 1.0)))
    return f"⛏️ Your old mining run finished: **{got:,} {COMMODITIES[run['ore']]['name']}** went into your hold." if got else ""


def refine(c, ore: str) -> tuple[bool, str]:
    if not has_service(c, "refinery"):
        return False, "There's no refinery here."
    info = COMMODITIES.get(ore)
    if not info or "refine" not in info:
        return False, "That can't be refined."
    batches = c.cargo.get(ore, 0) // 10
    if batches <= 0:
        return False, "Refining takes ore in batches of 10."
    from .pos import bonus
    mult = 1 + perk(c, "refine_yield") + bonus(c, "refine")
    take_cargo(c, ore, batches * 10)
    out = []
    for m, n in info["refine"].items():
        qty = int(batches * n * mult)
        c.cargo[m] = c.cargo.get(m, 0) + qty  # minerals are smaller than the ore, so they always fit
        out.append(f"{qty:,} {COMMODITIES[m]['name']}")
    pp = ""
    from . import quests as Q
    Q.note(c, "refine")
    return True, (f"🔥 Refined {batches * 10:,} {info['name']} into **{', '.join(out)}** "
                  f"({round(mult * 100)}% yield)." + pp)


# ---------------------------------------------------------------- station storage
# Everything you own that isn't flying with you sits in a station: spare parts and crafted gear (c.store), raw goods
# (c.stash, see the Cargo screen), parked ships (ship["at"]) and blueprints (c.bps, each with "at").
def home_station(c) -> str:
    """Where your things go when there's no better place: where you're docked, else your clone's station."""
    return c.docked or c.clone.get("station") or "port_calder"


def storage(c, st: str) -> dict:
    return c.store.setdefault(st, {})


def stored(c, st: str | None, item: str) -> int:
    return int(c.store.get(st, {}).get(item, 0)) if st else 0


def store_add(c, st: str, item: str, n: int = 1) -> None:
    box = storage(c, st)
    box[item] = box.get(item, 0) + n


def store_take(c, st: str | None, item: str, n: int = 1) -> bool:
    if stored(c, st, item) < n:
        return False
    box = c.store[st]
    box[item] -= n
    if not box[item]:
        del box[item]
    if not box:
        del c.store[st]
    return True


def parts_here(c) -> list[str]:
    """Part ids in storage where you're docked."""
    return [k for k in c.store.get(c.docked, {}) if k in PARTS] if c.docked else []


def ships_here(c) -> list[int]:
    """Indices of the ships you could fly from here: the one you're in, and any parked at this station."""
    return [i for i, s in enumerate(c.ships) if i == c.active_ship or (c.docked and s.get("at") == c.docked)]


def take_stored(c, item: str) -> tuple[bool, str]:
    """Pick up crafted gear or supplies from storage here into your own gear."""
    from .character import MAX_SUPPLY  # imported here: character imports this module
    if not c.docked:
        return False, "Dock at the station where it's stored."
    if item not in ITEMS or not stored(c, c.docked, item):
        return False, "That isn't stored here."
    name = ITEMS[item]["name"]
    if ITEMS[item]["slot"] == "supply":
        n = min(stored(c, c.docked, item), MAX_SUPPLY - c.supplies.get(item, 0))
        if n <= 0:
            return False, f"You already carry the most {name} you can ({MAX_SUPPLY})."
        store_take(c, c.docked, item, n)
        c.supplies[item] = c.supplies.get(item, 0) + n
        return True, f"Took **{n} {name}** from storage."
    if item in c.gear:
        return False, f"You already own a {name}. It can stay in storage (or be sold on the market, soon)."
    store_take(c, c.docked, item)
    c.gear.append(item)
    return True, f"Took the **{name}** from storage. Equip it from 🎒 My gear."


def migrate_storage(c) -> None:
    """Saves from before per-station storage (once, on load): spare parts, parked ships and blueprints move to the
    station you're at (or your clone's), blueprints you bought become originals, and running jobs deliver there."""
    home = home_station(c)
    for p in c.parts or []:
        if p in PARTS:
            store_add(c, home, p)
    c.parts = []
    for i, s in enumerate(c.ships):
        if i != c.active_ship:
            s.setdefault("at", home)
    levels = c.flags.pop("bp_lvl", {})
    for b in dict.fromkeys(c.blueprints or []):
        if b in BLUEPRINTS:
            c.bps.append(new_bp(c, b, "bpo", home, lvl=int(levels.get(b, 0))))
    c.blueprints = []
    for j in c.jobs:
        j.setdefault("station", home)
        j.setdefault("kind", "research" if j.get("research") else "build")
        if j["kind"] == "research" and "uid" not in j:
            bpo = next((b for b in c.bps if b["bp"] == j["bp"] and b["kind"] == "bpo"), None)
            j["uid"] = bpo["uid"] if bpo else None


# ---------------------------------------------------------------- blueprints: originals and copies
# An original (BPO) can't build anything: copy it (a timed job) into copies (BPCs) with a few runs each, and build
# from those. Research levels an original up; copies made from it carry its level. Each build uses one run.
COPY_RUNS = {"goods": 10, "supply": 10, "gear": 4, "upgrade": 5, "rig": 3, "charge": 5, "hull": 2, "capital": 1}
COPY_TIME = 0.4  # a copy takes this share of one build's time, per run
COPY_FEE = 0.04  # and costs this share of the original's price, per run


def bp_class(bp_id: str) -> str:
    kind, pid, _ = BLUEPRINTS[bp_id]["makes"]
    if kind == "item":
        return "supply" if ITEMS[pid]["slot"] == "supply" else "gear"
    if kind == "part":
        return PARTS[pid]["type"]
    if kind == "hull":
        return "capital" if HULLS[pid].get("crafted") else "hull"
    return "goods"


def copy_runs(bp_id: str) -> int:
    return COPY_RUNS[bp_class(bp_id)]


def new_bp(c, bp_id: str, kind: str, at: str, runs: int | None = None, lvl: int = 0) -> dict:
    c.flags["bp_uid"] = uid = int(c.flags.get("bp_uid", 0)) + 1
    # 📜 Blueprints have no location: you own them and can use them at any industry office ("at" is kept, always
    # None, for old saves and code that reads it).
    return {"uid": uid, "bp": bp_id, "kind": kind, "runs": runs if kind == "bpc" else None, "lvl": lvl, "at": None}


def bp_get(c, uid) -> dict | None:
    try:
        uid = int(uid)
    except (TypeError, ValueError):
        return None
    return next((b for b in c.bps if b["uid"] == uid), None)


def bps_here(c, kind: str | None = None) -> list[dict]:
    """Blueprints you can use here: all of them, at any station (they have no location)."""
    return [b for b in c.bps if c.docked and b["bp"] in BLUEPRINTS and (kind is None or b["kind"] == kind)]


def bp_busy(c, uid: int) -> bool:
    return any(j.get("uid") == uid for j in c.jobs)


def bp_label(b: dict) -> str:
    name = product_name(b["bp"])
    lvl = f" 🔬{b['lvl']}" if b.get("lvl") else ""
    if b["kind"] == "bpo":
        return f"📘 Original: {name}{lvl}"
    return f"📄 Copy: {name}{lvl} · {b['runs']} run{'s' if b['runs'] != 1 else ''}"


def job_slots(c) -> int:
    return 1 + int(perk(c, "job_slots"))


def build_jobs(c) -> list[dict]:
    return [j for j in c.jobs if j.get("kind", "build") == "build"]


def job_mats(c, bp_id: str, lvl: int = 0) -> dict[str, int]:
    from .pos import bonus
    eff = min(0.6, perk(c, "material_eff") + lvl * (RESEARCH_ME + perk(c, "research_me")) + bonus(c, "mats"))
    return {m: max(1, math.ceil(n * (1 - eff))) for m, n in BLUEPRINTS[bp_id]["mats"].items()}


def job_minutes(c, bp_id: str, lvl: int = 0) -> float:
    from .pos import bonus
    return BLUEPRINTS[bp_id]["minutes"] * (1 - min(0.7, perk(c, "time_eff") + lvl * RESEARCH_TE + bonus(c, "build_time")))


def mats_on_hand(c, item: str) -> int:
    """Materials for a job here: what's stored at this station plus what's in your hold."""
    return c.stash.get(c.docked, {}).get(item, 0) + c.cargo.get(item, 0) if c.docked else c.cargo.get(item, 0)


def _use_mats(c, mats: dict[str, int]) -> None:
    hangar = c.stash.get(c.docked, {})
    for m, n in mats.items():
        from_station = min(n, hangar.get(m, 0))
        if from_station:
            hangar[m] -= from_station
            if not hangar[m]:
                del hangar[m]
        if n - from_station:
            take_cargo(c, m, n - from_station)
    if c.docked in c.stash and not c.stash[c.docked]:
        del c.stash[c.docked]


# ---------------------------------------------------------------- blueprint drops
# Ship fights and hacking sites can drop blueprints: mostly copies with a few runs, now and then an original.
# Harder places drop better tiers. A drop rides in your ship until you dock (then it's stored at that station),
# and it's lost if your ship is destroyed first.
BP_DROP_FIGHT = 0.08  # chance per pilot per won ship fight
BP_DROP_HACK = (0.15, 0.40)  # per hack: stopped early / cracked the core
BPO_SHARE = 1 / 12  # share of drops that are originals
BP_TIER_ODDS = [  # (up to this enemy level, {tier: weight})
    (5, {1: 90, 2: 10}),
    (9, {1: 65, 2: 30, 3: 5}),
    (15, {1: 25, 2: 45, 3: 30}),
    (22, {2: 25, 3: 60, 4: 15}),
    (999, {3: 45, 4: 40, 5: 5, 6: 10}),
]
TIER_NAMES = {1: "basic", 2: "standard", 3: "advanced", 4: "marauder", 5: "titan", 6: "Sleeper tech (Tech III)",
              7: "Xeno exotic"}
EXOTIC_BPS = ("bp_xeno_spore_launcher", "bp_xeno_carapace", "bp_xeno_nerve_link")  # only Xeno colonies and Leviathans


def roll_exotic(rng: random.Random, chance: float) -> tuple[str, str, int] | None:
    """A Xeno exotic plan (always a copy) or None."""
    if rng.random() >= chance:
        return None
    bp_id = rng.choice(EXOTIC_BPS)
    return bp_id, "bpc", rng.randint(1, max(1, copy_runs(bp_id) // 2))


def bp_tier(bp_id: str) -> int:
    """1 basic (supplies, starter gear, goods, Tech I modules) · 2 standard (better modules, small hulls) · 3 advanced
    (needs Advanced Industry: rigs, heavy gear) · 4 marauders · 5 titans. A blueprint can set its own "tier"."""
    bp = BLUEPRINTS[bp_id]
    if bp.get("tier"):
        return int(bp["tier"])
    kind, pid, _ = bp["makes"]
    if kind == "hull" and HULLS[pid].get("crafted"):
        return 5 if HULLS[pid].get("size", 1) >= 5 else 4
    if bp.get("needs") == "bp_tier2":
        return 3
    return 2 if kind == "hull" or bp["price"] > 1000 else 1


def area_level(c) -> int:
    """How dangerous this place is, as an enemy level: what hacking sites here count as for drops."""
    s = system(c)
    return max(danger_floor(s), space_danger(s.get("sec", 0.0)) + 2)


def roll_blueprint(level: float, rng: random.Random, chance: float) -> tuple[str, str, int | None] | None:
    """(blueprint id, "bpo"/"bpc", runs) or None. Higher levels drop better tiers."""
    if rng.random() >= chance:
        return None
    odds = next(o for top, o in BP_TIER_ODDS if level <= top)
    tiers = [t for t in odds if any(bp_tier(b) == t for b in BLUEPRINTS)]
    tier = rng.choices(tiers, weights=[odds[t] for t in tiers])[0]
    bp_id = rng.choice(sorted(b for b in BLUEPRINTS if bp_tier(b) == tier
                              and not BLUEPRINTS[b].get("wardrobe")))  # clothing plans: fights on foot only
    if rng.random() < BPO_SHARE and not (BLUEPRINTS[bp_id].get("invented_from") or BLUEPRINTS[bp_id].get("drop_only")):
        # no Tech II or Tech III originals exist
        return bp_id, "bpo", None
    return bp_id, "bpc", rng.randint(max(1, copy_runs(bp_id) // 2), copy_runs(bp_id))


def site_loot(site: dict | None, rng: random.Random) -> dict:
    """The extra haul a deep site guarantees (or may give): {item: n}."""
    out = {}
    for item, chance, lo, hi in (site or {}).get("loot", []):
        if rng.random() < chance:
            out[item] = out.get(item, 0) + rng.randint(lo, hi)
    return out


STRUCTURE_PLAN_BPO = 0.1  # share of boss plan drops that are originals


def roll_structure_plan(site: dict | None, rng: random.Random) -> tuple[str, str, int | None] | None:
    """A Sleeper Citadel Core may drop a structure plan (kits, add-ons, defenses, structure rigs)."""
    if not (site or {}).get("plans") or rng.random() >= site["plans"]:
        return None
    plans = sorted(b for b, v in BLUEPRINTS.items() if v["makes"][0] == "goods"
                   and COMMODITIES[v["makes"][1]]["cat"] == "structure")
    bp_id = rng.choice(plans)
    if rng.random() < STRUCTURE_PLAN_BPO:
        return bp_id, "bpo", None
    return bp_id, "bpc", rng.randint(1, max(1, copy_runs(bp_id)))


T2_DROP = 0.01  # chance per pilot per won ship fight of a random Tech II module


def t2_modules() -> list[str]:
    """Every Tech II module (the parts invented Tech II blueprints make)."""
    return sorted({bp["makes"][1] for bp in BLUEPRINTS.values()
                   if bp.get("invented_from") and bp["makes"][0] == "part" and bp["makes"][1] in PARTS})


def roll_t2_module(c, rng: random.Random, chance: float = T2_DROP) -> str:
    """A won ship fight may drop a Tech II module: into storage if docked, else aboard until you dock (lost with the
    ship). Returns a line for the player ("" for nothing)."""
    if rng.random() >= chance:
        return ""
    pid = rng.choice(t2_modules())
    if c.docked:
        store_add(c, c.docked, pid, 1)
        where = "stored here"
    else:
        held = c.flags.setdefault("aboard_parts", {})
        held[pid] = held.get(pid, 0) + 1
        where = "aboard: it's stored at the next station you dock at"
    from .brag import brag
    brag(c, f"pulled a Tech II module out of a wreck: **{PARTS[pid]['name']}**")
    return f"🌟🔧 **Tech II module found: {PARTS[pid]['name']}!** It's {where}."


def grant_blueprint(c, drop: tuple[str, str, int | None], shout: bool = True) -> str:
    """Adds a dropped blueprint to your blueprints (usable at any industry office). Returns a line for the player. A rare one
    is announced in the loot channel (shout=False for rewards and purchases, which aren't finds)."""
    bp_id, kind, runs = drop
    from .brag import brag, cool_blueprint
    if shout and cool_blueprint(bp_id, kind):
        brag(c, f"found a blueprint {'original' if kind == 'bpo' else 'copy'}: **{product_name(bp_id)}** "
                f"({TIER_NAMES[bp_tier(bp_id)]})")
    b = new_bp(c, bp_id, kind, None, runs=runs)
    c.bps.append(b)
    star = "🌟 " if kind == "bpo" or bp_tier(bp_id) >= 4 else ""
    return (f"{star}📜 **Blueprint found:** {bp_label(b)} ({TIER_NAMES[bp_tier(bp_id)]}): it's yours, ready at any "
            "industry office.")


# ---------------------------------------------------------------- research: make a blueprint cheaper and faster
RESEARCH_ME = 0.03  # materials saved per research level
RESEARCH_TE = 0.05  # build time saved per research level
RESEARCH_MAX = 5  # levels (Advanced Research raises it)
RESEARCH_MINUTES = 20  # per level being researched
RESEARCH_CORES = 2  # data cores per level being researched
RESEARCH_PRICE = 0.25  # credits per level: this share of the blueprint's price


def _lab(c) -> float:
    from .pos import bonus
    return bonus(c, "science_time")


def research_cap(c) -> int:
    return RESEARCH_MAX + int(perk(c, "research_cap"))


def research_slots(c) -> int:
    """Science slots: copying and research share them."""
    return 1 + int(perk(c, "research_slots"))


def research_jobs(c) -> list[dict]:
    """Science jobs (research, copying and invention)."""
    return [j for j in c.jobs if j.get("kind") in ("research", "copy", "invent") or j.get("research")]


def research_cost(c, b: dict) -> tuple[int, int, float]:
    """(credits, data cores, minutes) to research an original's next level."""
    nxt = b["lvl"] + 1
    cheap = 1 - min(0.5, perk(c, "research_cost"))
    return (job_fee(c, round(BLUEPRINTS[b["bp"]]["price"] * RESEARCH_PRICE * nxt * cheap)),
            max(1, math.ceil(RESEARCH_CORES * nxt * cheap)),
            RESEARCH_MINUTES * nxt * (1 - min(0.7, perk(c, "research_speed") + _lab(c))))


def copy_cost(c, b: dict) -> tuple[int, float, int]:
    """(credits, minutes, runs) to copy an original."""
    runs = copy_runs(b["bp"])
    bp = BLUEPRINTS[b["bp"]]
    fee = job_fee(c, max(10, round(bp["price"] * COPY_FEE * runs)))
    minutes = max(1.0, BLUEPRINTS[b["bp"]]["minutes"] * (1 - min(0.7, perk(c, "time_eff") + b["lvl"] * RESEARCH_TE))
                  * COPY_TIME * runs * (1 - min(0.7, perk(c, "research_speed") + _lab(c))))
    return fee, minutes, runs


def _science_check(c, b: dict | None) -> str | None:
    if not b or b["kind"] != "bpo":
        return "That isn't one of your blueprint originals."
    if not has_service(c, "industry"):
        return "There's no industry office here."
    if bp_busy(c, b["uid"]):
        return "That original is already being copied or researched."
    if len(research_jobs(c)) >= research_slots(c):
        return f"All your science slots ({research_slots(c)}) are busy."
    return None


def start_research(c, uid, now: float) -> tuple[bool, str]:
    b = bp_get(c, uid)
    why = _science_check(c, b)
    if why:
        return False, why
    if b["lvl"] >= research_cap(c):
        return False, f"That original is fully researched (level {research_cap(c)})."
    cr, cores, minutes = research_cost(c, b)
    if c.cargo.get("data_cores", 0) < cores:
        return False, f"Research needs **{cores} Data Cores** in your hold (hack relic sites or buy them)."
    if c.gold < cr:
        return False, f"Research costs **{cr:,} Cr**; you have {c.gold:,}."
    take_cargo(c, "data_cores", cores)
    c.gold -= cr
    c.jobs.append({"kind": "research", "bp": b["bp"], "uid": b["uid"], "station": c.docked,
                   "start": now, "done_at": now + minutes * 60})
    return True, (f"🔬 Researching **{product_name(b['bp'])}** to level {b['lvl'] + 1}, "
                  f"done <t:{int(now + minutes * 60)}:R>.")


# ---------------------------------------------------------------- invention: Tech I copy -> Tech II copy
def t2_of(bp_id: str) -> str | None:
    """The Tech II blueprint you can invent from this Tech I one."""
    return next((b for b, bp in BLUEPRINTS.items() if bp.get("invented_from") == bp_id), None)


def invent_cost(c, b: dict) -> tuple[str, int, int, float, float, int]:
    """(Tech II blueprint, fee, Data Cores, minutes, chance, runs) for inventing from copy b."""
    t2 = t2_of(b["bp"])
    bp = BLUEPRINTS[t2]
    fee = job_fee(c, max(10, round(bp["price"] * INVENT_FEE * (1 - perk(c, "research_cost")))))
    from .pos import bonus
    minutes = bp["minutes"] * (1 - min(0.7, perk(c, "research_speed") + bonus(c, "science_time")))
    chance = min(0.95, INVENT_BASE + INVENT_PER_LEVEL * (b.get("lvl") or 0) + bonus(c, "invent"))
    return t2, fee, INVENT_CORES, minutes, chance, invent_runs(t2)


def start_invent(c, uid, now: float, rng: random.Random | None = None) -> tuple[bool, str]:
    b = bp_get(c, uid)
    if not b or b["kind"] != "bpc":
        return False, "Invention works from a blueprint copy (📄), not an original."
    if not t2_of(b["bp"]):
        return False, "There's no Tech II version of that blueprint."
    if not has_service(c, "industry"):
        return False, "There's no industry office here."
    if len(research_jobs(c)) >= research_slots(c):
        return False, f"All your science slots ({research_slots(c)}) are busy."
    t2, fee, cores, minutes, chance, runs = invent_cost(c, b)
    if c.cargo.get("data_cores", 0) < cores:
        return False, f"Invention needs **{cores} Data Cores** in your hold (hack relic sites or buy them)."
    if c.gold < fee:
        return False, f"Invention costs **{fee:,} Cr**; you have {c.gold:,}."
    take_cargo(c, "data_cores", cores)
    c.gold -= fee
    b["runs"] -= 1  # uses one run of the Tech I copy
    if b["runs"] <= 0:
        c.bps.remove(b)
    ok = (rng or random.Random()).random() < chance
    c.jobs.append({"kind": "invent", "bp": t2, "station": c.docked, "runs": runs, "ok": ok,
                   "start": now, "done_at": now + minutes * 60})
    return True, (f"🧪 Inventing **{product_name(t2)}** ({chance:.0%} chance), done <t:{int(now + minutes * 60)}:R>. "
                  "It used one run of your copy.")


def start_copy(c, uid, now: float) -> tuple[bool, str]:
    b = bp_get(c, uid)
    why = _science_check(c, b)
    if why:
        return False, why
    fee, minutes, runs = copy_cost(c, b)
    if c.gold < fee:
        return False, f"Copying costs **{fee:,} Cr**; you have {c.gold:,}."
    c.gold -= fee
    c.jobs.append({"kind": "copy", "bp": b["bp"], "uid": b["uid"], "station": c.docked, "runs": runs,
                   "lvl": b["lvl"], "start": now, "done_at": now + minutes * 60})
    return True, (f"📄 Copying **{product_name(b['bp'])}** ({runs} run{'s' if runs != 1 else ''}), "
                  f"done <t:{int(now + minutes * 60)}:R>. The copy joins your blueprints.")


def product_name(bp_id: str) -> str:
    kind, pid, qty = BLUEPRINTS[bp_id]["makes"]
    src = {"item": ITEMS, "part": PARTS, "hull": HULLS, "goods": COMMODITIES}[kind]
    return (f"{qty}× " if qty > 1 else "") + src[pid]["name"]


def buy_blueprint(c, bp_id: str) -> tuple[bool, str]:
    bp = BLUEPRINTS.get(bp_id)
    if not bp:
        return False, "No such blueprint."
    if bp.get("invented_from"):
        return False, "Tech II blueprints aren't for sale: invent them from a Tech I copy."
    if bp.get("drop_only"):
        return False, "Tech III plans aren't for sale: they're recovered from the deepest fights, as copies."
    if not has_service(c, "industry"):
        return False, "There's no industry office here."
    made = HULLS.get(bp["makes"][1]) if bp["makes"][0] == "hull" else None
    if made and made.get("faction") and not good_standing(c, made["faction"]):
        return False, (f"The {FACTIONS[made['faction']]['name']} only licenses its {made['class']} plans to friends: you "
                       f"need +{GOOD_STANDING} standing (you have {standing(c, made['faction']):+.2f}).")
    if c.gold < bp["price"]:
        return False, f"That blueprint costs **{bp['price']:,} Cr**; you have {c.gold:,}."
    c.gold -= bp["price"]
    c.bps.append(new_bp(c, bp_id, "bpo", c.docked))
    return True, (f"Bought the original: **{product_name(bp_id)}**. It's stored here. Originals can't build: "
                  f"copy it first ({copy_runs(bp_id)} runs per copy).")


def start_job(c, uid, now: float) -> tuple[bool, str]:
    """Build from one of your copies: uses one of its runs."""
    b = bp_get(c, uid)
    if not b:
        return False, "You don't have that blueprint."
    if b["kind"] != "bpc":
        return False, "Originals can't build anything: copy it first, then build from the copy."
    bp = BLUEPRINTS[b["bp"]]
    if not has_service(c, "industry"):
        return False, "There's no industry office here."
    if bp.get("needs") and not perk(c, bp["needs"]):
        return False, "You need an Industry license node to run that blueprint."
    made = HULLS.get(bp["makes"][1]) if bp["makes"][0] == "hull" else None
    if made and made.get("size", 1) >= 5:
        from .pos import bonus
        if not bonus(c, "capital"):
            return False, ("Titans are too big for any NPC station: build them at a **Citadel or Fortress** in "
                           "wormhole space with a Manufacturing Array (online).")
    if len(build_jobs(c)) >= job_slots(c):
        return False, f"All your job slots ({job_slots(c)}) are busy."
    mats = job_mats(c, b["bp"], b["lvl"])
    short = [f"{n - mats_on_hand(c, m):,} {COMMODITIES[m]['name']}" for m, n in mats.items() if mats_on_hand(c, m) < n]
    if short:
        return False, "Missing materials (from this station's storage or your hold): " + ", ".join(short)
    fee = job_fee(c, bp["fee"])
    if c.gold < fee:
        return False, f"The station fee is {fee:,} Cr; you have {c.gold:,}."
    _use_mats(c, mats)
    c.gold -= fee
    b["runs"] -= 1
    left = b["runs"]
    if left <= 0:
        c.bps.remove(b)
    minutes = job_minutes(c, b["bp"], b["lvl"])
    c.jobs.append({"kind": "build", "bp": b["bp"], "station": c.docked, "start": now, "done_at": now + minutes * 60})
    from . import quests as Q
    Q.note(c, "build")
    return True, (f"🏭 Job started: **{product_name(b['bp'])}**, ready <t:{int(now + minutes * 60)}:R> here. "
                  + (f"The copy has {left} run{'s' if left != 1 else ''} left." if left > 0 else "That used up the copy."))


def _deliver(c, job: dict) -> str:
    """Puts a finished build's product in the storage of the station the job ran at."""
    kind, pid, qty = BLUEPRINTS[job["bp"]]["makes"]
    st = job["station"]
    if kind == "goods":
        hangar = c.stash.setdefault(st, {})
        hangar[pid] = hangar.get(pid, 0) + qty
    elif kind == "hull":
        for _ in range(qty):
            ship = new_ship(pid)
            ship["at"] = st
            c.ships.append(ship)
    else:
        store_add(c, st, pid, qty)
    return product_name(job["bp"])


JOB_PRACTICE = {"build": 1.0, "research": 1.0, "invent": 1.0, "copy": 0.5}  # rank per finished job


def collect_jobs(c, now: float) -> list[str]:
    """Finishes every job that's done, at the station it ran at. Returns a line per job."""
    done, left = [], []
    for job in c.jobs:
        if job["done_at"] > now:
            left.append(job)
            continue
        st = job.get("station") or home_station(c)
        where = STATIONS.get(st, {}).get("name", st)
        kind = job.get("kind") or ("research" if job.get("research") else "build")
        if kind == "research":
            b = bp_get(c, job.get("uid"))
            if b:
                b["lvl"] += 1
                done.append(f"🔬 Research done at {where}: **{product_name(b['bp'])}** original is now level "
                            f"{b['lvl']} (-{b['lvl'] * (RESEARCH_ME + perk(c, 'research_me')):.0%} materials, "
                            f"-{b['lvl'] * RESEARCH_TE:.0%} time)")
        elif kind == "invent":
            if job.get("ok"):
                c.bps.append(new_bp(c, job["bp"], "bpc", st, runs=job["runs"]))
                done.append(f"🧪 Invention worked at {where}: a **Tech II copy of {product_name(job['bp'])}** "
                            f"({job['runs']} run{'s' if job['runs'] != 1 else ''})")
            else:
                done.append(f"🧪 Invention failed at {where}: **{product_name(job['bp'])}**. The Data Cores are spent.")
        elif kind == "copy":
            c.bps.append(new_bp(c, job["bp"], "bpc", st, runs=job["runs"], lvl=job.get("lvl", 0)))
            done.append(f"📄 Copy done at {where}: **{product_name(job['bp'])}** ({job['runs']} runs)")
        else:
            got = _deliver(c, dict(job, station=st))
            done.append(f"🏭 Built at {where}: **{got}** (in that station's storage)")
        pid = "industry" if kind == "build" else "research"  # finishing a job: rank (practice, never PP)
        rank = practice(c, pid, JOB_PRACTICE.get(kind, 1.0)).strip()
        if rank:
            done.append(rank)
    c.jobs = left
    return done


# ---------------------------------------------------------------- loot
def roll_loot(enemy_ids: list[str], rng: random.Random) -> dict[str, int]:
    by_id = {e["id"]: e for e in ENEMIES}
    loot: dict[str, int] = {}
    for eid in enemy_ids:
        for item, chance, lo, hi in by_id.get(eid, {}).get("loot", []):
            if rng.random() < chance:
                loot[item] = loot.get(item, 0) + rng.randint(lo, hi)
    return loot


# 🏴‍☠️ Lawless-space loot: fights in low-sec and null-sec also drop goods found nowhere else, worth far more than
# high-sec salvage. Alloys and wreckage refine into minerals (worth more refined); isotopes and black boxes sell.
# item: (chance per enemy, lo, hi). Null-sec drops both tables; wormholes have their own Sleeper loot.
BAND_LOOT = {"low": {"plundered_alloys": (0.6, 4, 10), "contraband_isotopes": (0.25, 1, 3)},
             "null": {"capital_wreckage": (0.5, 3, 8), "black_box_cores": (0.2, 1, 3)}}


def band_loot(c, enemies: int, rng: random.Random) -> dict[str, int]:
    """Extra drops for a won fight in low-sec or null-sec space."""
    band = sec_band(system(c))
    tables = [BAND_LOOT["low"]] + ([BAND_LOOT["null"]] if band == "null" else []) if band in ("low", "null") else []
    out: dict[str, int] = {}
    for table in tables:
        for item, (chance, lo, hi) in table.items():
            for _ in range(enemies):
                if rng.random() < chance:
                    out[item] = out.get(item, 0) + rng.randint(lo, hi)
    return out


SALVAGE_PP_CR = 1500  # Salvaging PP: one per this much salvage recovered


def salvage_drops(c, drops: dict[str, int], enemies: int, rng: random.Random) -> dict[str, int]:
    """What your salvage gear adds to a won ship fight's drops (Salvaging board)."""
    out = dict(drops)
    more = perk(c, "salvage_yield")
    if more:
        out = {k: (max(1, round(n * (1 + more))) if COMMODITIES[k]["cat"] == "salvage" else n) for k, n in out.items()}

    def add(item, n):
        if n > 0:
            out[item] = out.get(item, 0) + n
    if perk(c, "salvage_drones"):
        add("salvaged_parts", sum(rng.randint(1, 2) for _ in range(enemies)))
    if perk(c, "tag_hunter") and system(c).get("sec", 1.0) < 0.5:
        add("reaver_tags", sum(rng.random() < 0.5 for _ in range(enemies)))
    if perk(c, "sleeper_salvage") and in_wormhole(c):
        add("sleeper_relics", sum(rng.random() < 0.25 for _ in range(enemies)))
    return out


def salvage_pp(c, loot: dict[str, int]) -> str:
    """Salvaging rank (practice, never PP) for the salvage in a haul."""
    value = sum(COMMODITIES[k]["price"] * n for k, n in loot.items() if COMMODITIES[k]["cat"] == "salvage")
    return practice(c, "salvaging", value / SALVAGE_PP_CR)


def take_loot(c, loot: dict[str, int]) -> str:
    """Puts loot in the hold (or sells it on the spot if you have no ship). Returns a short summary."""
    if not loot:
        return ""
    if not active_ship(c):
        credits = sum(int(COMMODITIES[i]["price"] * NO_SHIP_SALVAGE) * n for i, n in loot.items())
        c.gold += credits
        names = ", ".join(f"{n} {COMMODITIES[i]['name']}" for i, n in loot.items())
        return f"📦 Salvage ({names}) sold to the station for {credits} Cr."
    got, lost = [], []
    for i, n in loot.items():
        k = add_cargo(c, i, n)
        if k:
            got.append(f"{k} {COMMODITIES[i]['name']}")
        if k < n:
            lost.append(COMMODITIES[i]["name"])
    text = f"📦 Loot: {', '.join(got)}." if got else ""
    if lost:
        text += f" (No cargo room for {', '.join(lost)}.)"
    return text.strip()


# ---------------------------------------------------------------- wormholes (see game/jspace.py)
def probe_recovery(c) -> float:
    """Chance a scan gets its probe back (Wayfinder hull, Gravimetric Rig, Navigation perk)."""
    ship = active_ship(c)
    return min(0.75, perk(c, "wh_stability") + (ship_bonus(ship)["wh_time"] if ship else 0))


def scan_chance(c) -> float:
    """Chance per scan to resolve each hidden wormhole here."""
    return J.scan_odds(scan_strength(c))


def hidden_sigs(c, now: float) -> int:
    """Signatures here you haven't resolved: wormholes and ❔ unknown signatures."""
    from .unknown import unresolved
    return len([w for w in J.at(c.location, now) if w["id"] not in c.bookmarks]) + len(unresolved(c, now))


def scan(c, now: float, rng: random.Random) -> tuple[list[dict], str]:
    """Launch a probe. Each wormhole here you haven't found may resolve. Returns (found, message)."""
    if not active_ship(c):
        return [], "You need a ship with a probe launcher."
    if c.transit:
        return [], TRANSIT_MSG
    if c.docked:
        return [], "Undock to launch probes."
    if J.probes(c) < 1:
        return [], "You're out of **scanner probes**. Markets sell them (and an industry office can make them)."
    if rng.random() >= probe_recovery(c):
        take_cargo(c, J.PROBE, 1)
        kept = ""
    else:
        kept = " You recovered the probe."
    hidden = [w for w in J.at(c.location, now) if w["id"] not in c.bookmarks]
    from .relichunt import probe as relic_probe  # your relic hunts' signals firm up with each probe
    relic = "".join("\n" + x for x in relic_probe(c, rng))
    from .unknown import probe as unknown_probe  # ❔ unknown signatures firm up too
    relic += "".join("\n" + x for x in unknown_probe(c, now, rng))
    if not hidden:
        return [], (f"📡 No unknown wormhole signatures in this system.{kept} ({J.probes(c)} probes left)"
                    if not relic else f"📡 Probes out.{kept} ({J.probes(c)} probes left)") + relic
    odds = scan_chance(c)
    found = [w for w in hidden if rng.random() < odds]
    if not found and perk(c, "sig_sure"):  # Signature Analysis: a scan never comes back empty-handed
        found = [rng.choice(hidden)]
    c.bookmarks += [w["id"] for w in found]
    left = len(hidden) - len(found)
    rest = f" {left} signature{'s' if left != 1 else ''} still unresolved." if left else ""
    if not found:
        return [], f"📡 Probes picked up {len(hidden)} signature{'s' if len(hidden) > 1 else ''} but couldn't resolve " \
                   f"any.{kept} ({J.probes(c)} probes left)" + relic
    names = ", ".join(f"wormhole to {J.label(w['to'])}" for w in found)
    rank = practice(c, "exploration", 0.5 * len(found))  # Exploration rank (practice, never PP)
    from . import quests as Q
    Q.note(c, "scan")
    return found, (f"📡 **Resolved:** {names}.{rest}{kept} ({J.probes(c)} probes left)" + relic + rank)


def enter_wormhole(c, conn_id: str, now: float) -> tuple[bool, str]:
    """Jump through a wormhole you're sitting at. You arrive on top of the same wormhole on the far side."""
    if not active_ship(c):
        return False, "You need a ship."
    w = J.find(conn_id, now)
    if not w or c.location not in (w["a"], w["b"]):
        return False, "That wormhole has collapsed."
    if c.site != f"sig:{conn_id}":
        return False, "Warp to the wormhole first."
    size = HULLS[active_ship(c)["hull"]].get("size", 1)
    limit = w.get("max_size") or min(J.max_size(x) for x in (w["a"], w["b"])) + int(perk(c, "wh_mass"))
    if size > limit:
        return False, (f"Your {HULLS[active_ship(c)['hull']]['class']} is too massive for this wormhole "
                       f"(it takes up to {J.SIZE_NAMES[limit]}).")
    note = ""
    dest = w["b"] if w["a"] == c.location else w["a"]
    c.location, c.site, c.docked, c.game, c.wh = dest, f"sig:{conn_id}", None, None, None
    if conn_id not in c.bookmarks:
        c.bookmarks.append(conn_id)
    note = note + "\n" if note and not note.endswith("\n") else note
    back = f"The way back collapses <t:{int(w['end'])}:R>." + (" ⚠️ It's at end of life." if J.eol(w, now) else "")
    if J.is_j(dest):
        j = J.JSYS[dest]
        from . import quests as Q
        Q.note(c, "wormhole")
        return True, (f"{note}🌀 You jump through into **{j['name']}**, Class {j['cls']} wormhole space (Sleepers "
                      f"around level {j['level']}). {back} Bring probes: when it goes, you'll need another way out.")
    from . import quests as Q
    Q.note(c, "wormhole")
    return True, f"{note}🌀 You come out in **{SYSTEMS[dest]['name']}** ({sec_label(SYSTEMS[dest]['sec'])}). {back}"


def check_collapse(c, now: float, rng: random.Random | None = None) -> str | None:
    """Wormholes that collapsed drop off your bookmarks. You stay where you are. Returns a note, if any."""
    if c.location.startswith("wh-") and c.location not in J.JSYS:  # an old save inside a one-off wormhole
        home = (c.wh or {}).get("home", HOME)
        c.location, c.wh, c.site, c.docked, c.transit = home, None, None, None, None
        return f"🌀 Wormhole space has changed. You found your way back to **{SYSTEMS[home]['name']}**."
    if not c.bookmarks:
        return None
    J.prune(c, now)
    if (c.site or "").startswith("sig:") and c.site[4:] not in c.bookmarks:
        c.site = None
        where = system(c)["name"]
        stuck = " ⚠️ You have no known way out and no probes: you're **stranded**." if J.stranded(c, now) else ""
        return f"💥 The wormhole you were sitting on collapsed. You're still in **{where}**.{stuck}"
    return None


# ---------------------------------------------------------------- 📋 everything you own, wherever it is
def assets(c) -> list[dict]:
    """Every station where you keep something, nearest first: goods in the hangar, modules and gear in storage,
    and parked ships. Your active ship (and its hold) comes first, wherever it is."""
    from .data import ITEMS
    places: dict[str, dict] = {}

    def place(st):
        return places.setdefault(st, {"station": st, "goods": {}, "parts": {}, "gear": {}, "ships": []})
    for st, goods in c.stash.items():
        for k, n in goods.items():
            if n > 0 and k in COMMODITIES:
                place(st)["goods"][k] = n
    for st, box in c.store.items():
        for k, n in box.items():
            if n > 0:
                (place(st)["parts"] if k in PARTS else place(st)["gear"] if k in ITEMS else {})[k] = n
    for i, s in enumerate(c.ships):
        if i != c.active_ship and s.get("at"):
            place(s["at"])["ships"].append(s)
    rows = [p for p in places.values() if p["station"] in STATIONS]
    here = c.location

    def dist(p):
        try:
            return len(route(here, STATIONS[p["station"]]["system"]) or []) if here in SYSTEMS else 0
        except Exception:
            return 99
    rows.sort(key=lambda p: (p["station"] != c.docked, dist(p), STATIONS[p["station"]]["name"]))
    for p in rows:
        p["name"] = STATIONS[p["station"]]["name"]
        p["system"] = SYSTEMS[STATIONS[p["station"]]["system"]]["name"]
        p["jumps"] = dist(p)
        p["value"] = sum(round(COMMODITIES[k]["price"] * n) for k, n in p["goods"].items())
    return rows
