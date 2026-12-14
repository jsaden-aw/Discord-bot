"""Loads the game content (classes, abilities, enemies, boards, items, contracts, universe, ships...) from data/*.json."""
import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def _load(name: str):
    with open(DATA_DIR / name, encoding="utf-8") as f:
        return json.load(f)


def _strip(d: dict) -> dict:
    return {k: v for k, v in d.items() if not k.startswith("_")}  # "_doc" keys are notes, not content


CLASSES: dict = _strip(_load("classes.json"))
STARTER_CLASSES: dict = {k: v for k, v in CLASSES.items() if v.get("starter")}
ABILITIES: dict = _strip(_load("abilities.json"))
STATUSES: dict = _strip(_load("statuses.json"))
ENEMIES: list = _load("enemies.json")
SKILL_TREE_RAW: dict = _load("skill_tree.json")
LEGACY_TREE: dict = _load("legacy_skill_tree.json")  # the old 37-node grid, to refund AP spent on it
ITEMS: dict = _load("items.json")
CONTRACTS: dict = _strip(_load("contracts.json"))
_UNIVERSE = _load("universe.json")
SYSTEMS: dict = _strip(_UNIVERSE)  # star systems you can fly between
WORMHOLE: dict = _UNIVERSE["_wormhole"]  # template for wormhole space
STATIONS: dict = {st["id"]: dict(st, system=sid) for sid, sysinfo in SYSTEMS.items() for st in sysinfo["stations"]}
FACTIONS: dict = _strip(_load("factions.json"))
CLASS_COMBOS: dict = _strip(_load("class_combos.json"))  # "a+b(+c)" -> title for holding those licenses
COMMODITIES: dict = _strip(_load("commodities.json"))  # ores, minerals, trade goods, salvage (ship cargo)
_SHIPS = _load("ships.json")
HULLS: dict = _SHIPS["hulls"]
PARTS: dict = _SHIPS["parts"]  # ship modules (high, mid and low slots), rigs and charges


# 📖 Story arcs end with a unique ship built on a standard hull ("q_<arc>"): a faction flagship, a relic ship (alien
# arcs and WREN) or a profession ship (see below). Finishing the arc gives you one and unlocks it at shipyards (that
# sell its base hull), so you can buy it again if it's lost.
# It skips its base hull's License board node if that costs QUEST_FREE_LICENSE LP or less (game/universe.py).
QUEST_HULL_BOOST = 1.1  # its cargo
QUEST_HULL_PRICE = 1.5  # × its base hull's price
# ⭐ Faction flagships: the faction arcs' ships, built to the same rules for every faction. They start a step above a
# battlecruiser, grow with your hull skills in that faction up to a marauder's level (universe.flagship_level), have
# one more rig slot, and carry a signature ability and passive no other ship has. The passives are tuned so each
# flagship wins about a third more fights than its base battlecruiser (tools: a sim of the same fit in each).
FLAGSHIPS = {
    "concord": {"ability": "fl_concord", "passive": {"remote_repair": 0.02},
                "text": "⭐ **Final Invoice** (every 4 turns): a laser sweep across every enemy that leaves them "
                        "Corroded (-12% DEF). **Audit Drones:** repairs the most damaged squadmate (or you) for 2% each turn."},
    "covenant": {"ability": "fl_covenant", "passive": {"drones": 0.35},
                 "text": "⭐ **Purging Fire** (every 4 turns): an autocannon barrage across every enemy that sets "
                         "them Burning. **Censer Drones:** a drone flight that hits a foe for 35% of your attack "
                         "each turn."},
    "compact": {"ability": "fl_compact", "passive": {"aura_guard": 0.13},
                "text": "⭐ **Thornstorm** (every 4 turns): a missile storm across every enemy that leaves them "
                        "Webbed (-30% SPD, -15 EVA). **Lantern Screen:** your whole squad takes 13% less damage."},
}


FACTION_SHORT = {"concord": "Concord", "covenant": "Covenant", "compact": "Compact"}

# 🛸 Relic ships: the alien arcs' ships (and WREN's), built to the flagship rules: a signature ability and passive, one
# more rig slot, and a fight level that grows with your hull skills. They grow with your BEST faction's hull skills,
# so any pilot can raise one. The alien three start where a flagship does and reach a marauder's level; WREN's
# frigate starts above a faction frigate and grows past a flagship's starting level. Tuned like the flagships: about a
# third more wins than the plain hull they're built on.
GROW_FLAGSHIP = (13, 21)
GROW_WREN = (10, 16)
RELICS = {
    "xeno": {"ability": "rl_xeno", "passive": {"lifesteal": 0.22}, "class": "Xeno Relic Ship", "grow": GROW_FLAGSHIP,
             "text": "⭐ **Brood Spit** (every 4 turns): acid across every enemy that Poisons them (3 stacks). "
                     "**Living Carapace:** heals you for 22% of the damage you deal."},
    "sleepers": {"ability": "rl_sleepers", "passive": {"regen": 0.018}, "class": "Sleeper Relic Ship", "grow": GROW_FLAGSHIP,
                 "text": "⭐ **Null Lattice** (every 4 turns): a lattice of light across every enemy that Jams them "
                         "(-25% ATK and TECH). **Glass Mending:** your hull knits itself back, about 2% each turn."},
    "spores": {"ability": "rl_spores", "passive": {"thorns": 0.32}, "class": "Spore Relic Ship", "grow": GROW_FLAGSHIP,
               "text": "⭐ **Spore Bloom** (every 4 turns): a spore cloud across every enemy that Blinds them (-15% hit "
                       "chance). **Choir Thorns:** anything that hits you takes 32% of it back."},
    "wren": {"ability": "rl_wren", "passive": {"drones": 0.3}, "class": "Legacy Frigate", "grow": GROW_WREN,
             "text": "⭐ **Ghost Protocol** (every 4 turns): WREN paints every enemy with your old target data, "
                     "Exposing them (+12% damage taken). **Juno's Wingmen:** a drone flight that hits a foe for 30% of "
                     "your attack each turn."},
}


# 🛠️ Profession ships: each profession arc's ship carries gear for that profession. While it's your active ship, each
# bonus below is multiplied by your rank in that profession (1-10), so the ship keeps getting better as you do the
# work: at rank 10 it's worth about one fully trained Profession board skill.
PROF_SHIPS = {
    "prof_mining": {"prof": "mining", "perks": {"mining_yield": 0.02, "refine_yield": 0.01},
                    "text": "⛏️ **Prospector's Rig:** +2% mining yield and +1% refining yield per Mining rank."},
    "prof_industry": {"prof": "industry", "perks": {"time_eff": 0.015, "material_eff": 0.005},
                      "text": "🏭 **Shop Floor:** jobs you start while it's active run 1.5% faster and use 0.5% less "
                              "material per Industry rank."},
    "prof_trade": {"prof": "trade", "perks": {"sell_bonus": 0.004, "sales_tax": 0.001},
                   "text": "📈 **Ledger Office:** +0.4% on what you sell and -0.1% sales tax per Trade rank."},
    "prof_salvaging": {"prof": "salvaging", "perks": {"salvage_yield": 0.025},
                       "text": "🔧 **Breaker Arms:** +2.5% salvage per Salvaging rank."},
    "prof_exploration": {"prof": "exploration", "perks": {"scan_strength": 0.03},
                         "text": "🛰️ **Deep Array:** +0.03 scan strength per Exploration rank."},
    "prof_hacking": {"prof": "hacking", "perks": {"hack_hp": 3, "hack_loot": 0.015},
                     "text": "🔐 **Ghost Codec:** +3 virus strength and +1.5% loot per Hacking rank."},
    "prof_navigation": {"prof": "navigation", "perks": {"camp_dodge": 0.015, "warp_speed": 0.01},
                        "text": "🧭 **Lantern Charts:** +1.5% to slip past gate camps and +1% warp speed per "
                                "Navigation rank."},
    "prof_research": {"prof": "research", "perks": {"research_speed": 0.02},
                      "text": "🔬 **Field Lab:** research jobs you start while it's active run 2% faster per "
                              "Research rank."},
    "prof_diplomacy": {"prof": "diplomacy", "perks": {"standing_gain": 0.02},
                       "text": "🤝 **Envoy's Pennant:** +2% standing gained per Diplomacy rank."},
}


def _quest_hulls() -> None:
    import copy
    for path in sorted((DATA_DIR / "quests").glob("*.json")):
        arc = json.loads(path.read_text(encoding="utf-8"))
        r = arc.get("reward", {})
        base = HULLS.get(r.get("ship"))
        if not base:
            continue
        h = copy.deepcopy(base)
        h.update(name=r.get("ship_name") or base["name"], base=r["ship"], quest=arc["id"], quest_name=arc["name"],
                 price=int(round(base.get("price", 20000) * QUEST_HULL_PRICE, -2)), shipyard=True,
                 cargo=round(base.get("cargo", 0) * QUEST_HULL_BOOST))
        h.pop("crafted", None)
        rigs = dict(base.get("slots", {}), rig=base.get("slots", {}).get("rig", 0) + 1)
        fl = FLAGSHIPS.get(base.get("faction")) if arc.get("group") == "faction" else None
        rl = RELICS.get(arc["id"])
        pr = PROF_SHIPS.get(arc["id"])
        if fl:  # ⭐ a faction flagship
            h.update(flagship=True, grow=GROW_FLAGSHIP, grow_from=base["faction"], signature=fl["ability"],
                     signature_passive=dict(fl["passive"]), signature_text=fl["text"], slots=rigs,
                     **{"class": f"{FACTION_SHORT.get(base['faction'], '')} Flagship".strip()},
                     desc=f"Unique: the flagship from {arc['name']}. Starts a step above a battlecruiser and grows "
                          f"with every rank of your {FACTION_SHORT.get(base['faction'], '')} hull skills (any size), up "
                          f"to a marauder's level. One more rig slot than a {base['name']}, and a signature ability "
                          f"and passive no other ship has.")
        elif rl:  # 🛸 a relic ship
            h.update(flagship=True, grow=rl["grow"], grow_from=None, signature=rl["ability"],
                     signature_passive=dict(rl["passive"]), signature_text=rl["text"], slots=rigs,
                     **{"class": rl["class"]},
                     desc=f"Unique: earned in {arc['name']}. Built on a {base['name']}, it grows with every rank of "
                          f"your best faction's hull skills (any size), from fight level {rl['grow'][0]} up to "
                          f"{rl['grow'][1]}. One more rig slot, and a signature ability and passive no other ship has.")
        elif pr:  # 🛠️ a profession ship
            h.update(prof=pr["prof"], prof_perks=dict(pr["perks"]), signature_text=pr["text"],
                     desc=f"Unique: earned in {arc['name']}. A {base['name']} with 10% more cargo and gear that gets "
                          f"better as your {pr['prof'].title()} rank rises (while it's your active ship). "
                          f"{base.get('desc', '')}".strip())
        HULLS[f"q_{arc['id']}"] = h


_quest_hulls()

# Ship fights: each ship has shields, then armor, then hull. Each weapon family hits each layer this hard.
WEAPON_VS = {"laser": {"s": 1.3, "a": 0.8, "h": 1.0},     # lasers burn shields, glance off armor
             "gun": {"s": 0.8, "a": 1.3, "h": 1.0},       # guns punch armor, splash off shields
             "missile": {"s": 0.9, "a": 0.9, "h": 1.05}}  # missiles: even and a bit lighter, but can't be dodged
BLUEPRINTS: dict = _strip(_load("blueprints.json"))
_WARDROBE = _load("wardrobe.json")  # 👕 clothing for foot fights (tools/gen_wardrobe.py): merged into the game's lists
ITEMS.update(_WARDROBE["items"])
BLUEPRINTS.update(_WARDROBE["blueprints"])
PROFESSIONS_RAW: dict = _load("professions.json")  # the v1 boards (one per profession): blurbs, and moving old saves
PROF_BOARD_RAW: dict = _load("prof_board.json")  # the 🛠️ Profession board, made by tools/gen_profboard.py
SHIP_BOARD_RAW: dict = _load("ship_board.json")  # made by tools/gen_shipboard.py
LICENSE_PRICES_V3: dict = _load("license_prices_v3.json")  # License board prices before the v4 revamp (refunds)
SHIP_BOARD_V1: dict = _load("ship_board_v1.json")  # the first ship board, kept to move old saves across
SLOTS = ("weapon", "armor", "head", "hands", "feet")  # gear you wear (head, hands, feet: the 👕 wardrobe)
CLOTHING = ("head", "hands", "feet")
SHOP_TABS = ("weapon", "armor", "clothing", "supply")  # supply = consumables, used between contract stages


# ---------------------------------------------------------------- crafted goods: build costs and shop prices
# Player-made goods have to be worth making and worth buying from other players (🏪 Exchange), so shops never
# undercut a crafter: a shop charges at least SHOP_OVER_VALUE × the value of a crafted one, which is CRAFT_VALUE ×
# what it costs to build (materials at their base price plus the job fee). Goods made from advanced blueprints
# (Advanced Industry) aren't sold in shops at all: they're "crafted" only, bought from players or built yourself.
# Prices are adjusted here when the game loads; "base_price" keeps the old one (selling gear back uses it).
CRAFT_VALUE = 1.4
SHOP_OVER_VALUE = 1.5
_PRODUCTS = {"item": ITEMS, "part": PARTS, "hull": HULLS}


# ---- invention: a Tech I copy + Data Cores -> (maybe) a Tech II copy with a few runs. Tech II blueprints have
# "invented_from": the Tech I blueprint. You can't buy them (they also drop, rarely, as copies).
INVENT_CORES = 3
INVENT_BASE = 0.45  # chance of success, +INVENT_PER_LEVEL per research level of the Tech I copy
INVENT_PER_LEVEL = 0.02
INVENT_FEE = 0.05  # of the Tech II blueprint's price
INVENT_RUNS = {"upgrade": 2, "rig": 1, "charge": 2}  # runs on an invented copy, by what it makes (anything else: 1)


def invent_runs(bp_id: str) -> int:
    kind, pid, _ = BLUEPRINTS[bp_id]["makes"]
    return INVENT_RUNS.get(PARTS[pid]["type"], 1) if kind == "part" else 1


def invent_overhead(bp_id: str) -> float:
    """What invention adds to each Tech II unit, on average (failed tries included)."""
    bp = BLUEPRINTS[bp_id]
    cost = INVENT_CORES * COMMODITIES["data_cores"]["price"] + bp["price"] * INVENT_FEE
    return cost / (INVENT_BASE * invent_runs(bp_id) * bp["makes"][2])


def build_cost(kind: str, pid: str) -> float | None:
    """Cheapest cost to build one, from any blueprint that makes it (invention included). None if nothing does."""
    costs = [(sum(COMMODITIES[m]["price"] * q for m, q in bp["mats"].items()) + bp["fee"]) / bp["makes"][2]
             + (invent_overhead(b) if bp.get("invented_from") else 0)
             for b, bp in BLUEPRINTS.items() if bp["makes"][0] == kind and bp["makes"][1] == pid]
    return min(costs) if costs else None


def _nice(x: float) -> int:
    step = 5 if x < 100 else 10 if x < 1000 else 50 if x < 10_000 else 500
    return int(-(-x // step) * step)


def _price_crafted_goods() -> None:
    for bp in BLUEPRINTS.values():
        kind, pid, _ = bp["makes"]
        table = _PRODUCTS.get(kind)
        if table is None or pid not in table:
            continue
        p = table[pid]
        p.setdefault("base_price", p.get("price"))
        if bp.get("needs") == "bp_tier2" and kind in ("item", "part") and not p.get("shop"):
            p["crafted"] = True  # "shop": true keeps a part on sale even though its blueprint needs Tech II know-how
        if p.get("price") is not None:
            p["price"] = max(p["price"], _nice(build_cost(kind, pid) * CRAFT_VALUE * SHOP_OVER_VALUE))


_price_crafted_goods()
