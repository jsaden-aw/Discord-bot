"""Builds data/ship_board.json: the 🚀 License board, paid in LP (from ship fights).

Run from the project folder:  .venv\\Scripts\\python.exe tools\\gen_shipboard.py

The board is a set of trees growing out of the centre, one wedge per region:
  Piloting     gunnery (damage, accuracy, crits), navigation (speed, evasion) and defence (HP, DEF, RES)
  Concord      their hulls, frigate to titan, plus drones and tanking (only in Concord hulls)
  Covenant     their hulls plus raw damage and crits (only in Covenant hulls)
  Compact      their hulls plus speed, evasion and remote repair for the squad (only in Compact hulls)
  Modules      a node for every upgrade module, T1 then T2, and an extra upgrade slot
  Rigs         a node for every rig, T1 then T2, the advanced rigs, and an extra rig slot
  Industry     mining barges and haulers, with yield and cargo skills
  Exploration  the Wayfinder, gas harvesters and scanning

Every hull and part names its node through its "license" field in data/ships.json ("hull_<id>", "part_<id>").
The T1 hulls (Lancer, Mule, Prospector, Wayfinder) are free: everyone owns those nodes from the start.
Perk keys are added up by game/professions.perk(); ship_* keys and drones / remote_repair / pierce are read by
game/universe.py (ship_combat, ship_passives). A "concord.ship_hp" style key only counts in that faction's hulls.
"""
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "ship_board.json"
SHIPS = json.loads((ROOT / "data" / "ships.json").read_text(encoding="utf-8"))
HULLS, PARTS = SHIPS["hulls"], SHIPS["parts"]
COSTS = {"stat": 150, "passive": 400, "ability": 800, "keystone": 0}  # defaults; most nodes set their own

# hull LP cost by license tier
HULL_COST = {"lancer": 0, "mule": 0, "prospector": 0, "wayfinder": 0,
             "siphon": 300, "bedrock": 600, "packhorse": 600, "mistcaller": 600,
             "maw": 1500, "atlas": 1500, "vortex": 1500}
FACTION_COST = {1: 300, 2: 600, 3: 1200, 4: 2000, 5: 3000}  # by hull size
PART_COST = {(1, "upgrade"): 100, (1, "rig"): 150, (2, "upgrade"): 400, (2, "rig"): 500, ("adv", "rig"): 700}
FACTION_NAME = {"concord": "Concord", "covenant": "Covenant", "compact": "Compact"}

REGIONS = {  # id: (name, emoji, colour), clockwise; each wedge's width follows how many branch ends it has
    "piloting": ("Piloting", "🎯", [255, 205, 110]),
    "concord": ("Concord", "🛡️", [120, 190, 255]),
    "covenant": ("Covenant", "🔥", [255, 140, 70]),
    "compact": ("Compact", "🪽", [230, 120, 200]),
    "modules": ("Modules", "🔧", [140, 230, 160]),
    "rigs": ("Rigs", "🔩", [190, 160, 255]),
    "industry": ("Industry", "⛏️", [240, 200, 90]),
    "explore": ("Exploration", "🛰️", [90, 220, 210]),
}
START_ANGLE = -70  # where Piloting begins (degrees clockwise from straight up)
PAD = {"industry": 1.5, "explore": 1.5, "modules": 1.0}  # extra wedge width (in branch ends) for crowded centres
INNER, OUTER = 11.0, 42.5  # radius of the first ring and of the deepest node in every region (board is 0-100)


def N(nid, name, kind, cost, passive, desc, *children, short=None, free=False):
    node = {"id": nid, "name": name, "kind": kind, "cost": cost, "passive": passive, "desc": desc,
            "children": list(children)}
    if short:
        node["short"] = short
    if free:
        node["free"] = True
    return node


def hull(hid, *children):
    h = HULLS[hid]
    cost = HULL_COST[hid] if hid in HULL_COST else FACTION_COST[h["size"]]
    if cost == 0:
        where = "Free: every pilot holds it."
    elif h.get("faction"):
        where = f"{FACTION_NAME[h['faction']]} shipyards sell it to friends (+2 standing)."
    else:
        where = ""
    return N(f"lic_{hid}", h["name"], "ability", cost, {h["license"]: 1},
             f"Fly the {h['name']} ({h['class']}). {where}".strip(), *children, free=cost == 0)


def part(pid, *children):
    p = PARTS[pid]
    return N(f"lic_{pid}", p["name"], "ability", PART_COST[(p["tier"], p["type"])], {p["license"]: 1},
             f"Fit the {p['name']}: {p['desc']}", *children)


def t1t2(pid):
    return part(pid, part(pid + "_t2"))


def fac(f, key, value):
    return {f"{f}.{key}": value}


TREES = {
    "piloting": [
        hull("lancer",
             N("sk_gunnery1", "Gunnery I", "stat", 150, {"ship_dmg": 10}, "+10 ATK and TECH in ship fights",
               N("sk_gunnery2", "Gunnery II", "stat", 250, {"ship_dmg": 20}, "+20 ATK and TECH in ship fights",
                 N("sk_gunnery3", "Gunnery III", "passive", 600, {"ship_dmg": 40}, "+40 ATK and TECH in ship fights",
                   N("sk_capital_gunnery", "Capital Gunnery", "passive", 1000, {"ship_combat": 0.08},
                     "+8% to all your ship's combat stats",
                     N("sk_fleet_command", "Fleet Command", "passive", 1500, {"ship_combat": 0.12},
                       "+12% to all your ship's combat stats"))),
                 N("sk_surgical", "Surgical Strike", "stat", 400, {"ship_crit": 3, "ship_critdmg": 10},
                   "+3% CRIT and +10% CRIT DMG in ship fights", short="CRT"),
                 short="GUN"),
               short="GUN"),
             N("sk_motion", "Motion Prediction", "stat", 150, {"ship_acc": 4}, "+4% ACC in ship fights",
               N("sk_sharpshooter", "Sharpshooter", "passive", 600, {"ship_acc": 6, "ship_crit": 2},
                 "+6% ACC and +2% CRIT in ship fights"), short="ACC"),
             N("sk_navigation", "Navigation", "stat", 150, {"ship_spd": 1}, "+1 SPD in ship fights (act sooner)",
               N("sk_evasive", "Evasive Maneuvering", "stat", 250, {"ship_eva": 3}, "+3% EVA in ship fights",
                 N("sk_evasive2", "Evasive Maneuvering II", "passive", 600, {"ship_eva": 5, "ship_spd": 1},
                   "+5% EVA and +1 SPD in ship fights"), short="EVA"),
               N("sk_warp", "Warp Drive Tuning", "stat", 150, {"fuel_eff": 0.06}, "-6% fuel per jump", short="FUEL"),
               short="SPD"),
             N("sk_shield1", "Shield Operation", "stat", 150, {"ship_hp": 100}, "+100 HP in ship fights",
               N("sk_shield2", "Shield Operation II", "stat", 250, {"ship_hp": 250}, "+250 HP in ship fights",
                 N("sk_hull_upgrades", "Hull Upgrades", "passive", 600, {"ship_hp": 500, "ship_def": 20},
                   "+500 HP and +20 DEF in ship fights"), short="HP"),
               N("sk_armor", "Armor Layering", "stat", 250, {"ship_def": 15}, "+15 DEF in ship fights",
                 N("sk_resist", "Resistance Phasing", "passive", 600, {"ship_res": 4},
                   "+4% RES in ship fights (shrugs off debuffs)"), short="DEF"),
               short="HP")),
    ],
    "concord": [
        hull("halberd",
             hull("rampart",
                  hull("sovereign",
                       hull("arbiter",
                            hull("aegis_throne"),
                            N("con_bastion", "Bastion Protocols", "passive", 1500,
                              {**fac("concord", "ship_res", 6), **fac("concord", "ship_hp", 800)},
                              "In Concord hulls: +800 HP and +6% RES")),
                       N("con_heavy_drones", "Heavy Drone Ops", "passive", 1000, fac("concord", "drones", 0.2),
                         "In Concord hulls: your drones hit harder (+20% of your attack stat)")),
                  N("con_shield", "Shield Doctrine", "passive", 600, fac("concord", "ship_hp", 400),
                    "In Concord hulls: +400 HP"),
                  N("con_armor", "Armor Hardening", "stat", 400, fac("concord", "ship_def", 30),
                    "In Concord hulls: +30 DEF", short="DEF")),
             N("con_drones", "Drone Interfacing", "passive", 500, fac("concord", "drones", 0.15),
               "In Concord hulls: launch combat drones. Each turn they hit a foe for 15% of your attack stat",
               N("con_drones2", "Drone Durability", "stat", 250, fac("concord", "drones", 0.05),
                 "In Concord hulls: drones +5% of your attack stat", short="DRN"))),
    ],
    "covenant": [
        hull("cinder",
             hull("penitent",
                  hull("reliquary",
                       hull("pyre_saint",
                            hull("last_rite"),
                            N("cov_martyr", "Martyr's Fury", "passive", 1500,
                              {**fac("covenant", "ship_dmg", 120), **fac("covenant", "ship_critdmg", 25)},
                              "In Covenant hulls: +120 ATK and TECH, +25% CRIT DMG")),
                       N("cov_burn", "Burn-Through", "passive", 1000, fac("covenant", "pierce", 0.15),
                         "In Covenant hulls: your hits ignore 15% of the target's DEF")),
                  N("cov_pyre", "Pyre Targeting", "passive", 600,
                    {**fac("covenant", "ship_crit", 5), **fac("covenant", "ship_acc", 4)},
                    "In Covenant hulls: +5% CRIT, +4% ACC"),
                  N("cov_zealot2", "Zealot Gunnery II", "stat", 400, fac("covenant", "ship_dmg", 30),
                    "In Covenant hulls: +30 ATK and TECH", short="ATK")),
             N("cov_zealot", "Zealot Gunnery", "passive", 500, fac("covenant", "ship_dmg", 40),
               "In Covenant hulls: +40 ATK and TECH",
               N("cov_heat", "Heat Sinks", "stat", 250, fac("covenant", "ship_crit", 2),
                 "In Covenant hulls: +2% CRIT", short="CRT"))),
    ],
    "compact": [
        hull("gadfly",
             hull("privateer",
                  hull("free_admiral",
                       hull("liberator",
                            hull("open_sky"),
                            N("cmp_logistics", "Logistics Wing", "passive", 1500,
                              {**fac("compact", "remote_repair", 0.04), **fac("compact", "aura_guard", 0.08)},
                              "In Compact hulls: repairs heal 4% more, and your squad takes 8% less damage")),
                       N("cmp_rr2", "Remote Repair II", "passive", 1000, fac("compact", "remote_repair", 0.04),
                         "In Compact hulls: remote repairs heal 4% more of max HP")),
                  N("cmp_evasive", "Evasive Doctrine", "passive", 600,
                    {**fac("compact", "ship_eva", 6), **fac("compact", "ship_spd", 1)},
                    "In Compact hulls: +6% EVA and +1 SPD"),
                  N("cmp_ab", "Afterburner Tuning", "stat", 400, fac("compact", "ship_spd", 1),
                    "In Compact hulls: +1 SPD", short="SPD")),
             N("cmp_rr1", "Remote Repair", "passive", 500, fac("compact", "remote_repair", 0.05),
               "In Compact hulls: each turn, repair the most damaged squadmate (or you) for 5% of their max HP",
               N("cmp_flight", "Flight Surgeon", "stat", 250, fac("compact", "ship_hp", 150),
                 "In Compact hulls: +150 HP", short="HP"))),
    ],
    "modules": [
        N("sk_combat_mods", "Combat Module Fitting", "stat", 100, {"ship_hp": 50},
          "+50 HP in ship fights. Opens the combat modules.",
          t1t2("pulse_laser"), t1t2("weapon_battery"), t1t2("targeting_uplink"), t1t2("shield_booster"), t1t2("armor_plates"),
          t1t2("afterburner"),
          N("sk_fitting_mastery", "Fitting Mastery", "ability", 2000, {"extra_upgrade": 1},
            "+1 upgrade slot on every ship"), short="MOD"),
        N("sk_ind_mods", "Industrial Module Fitting", "stat", 100, {"cargo_bonus": 0.02},
          "+2% cargo space. Opens the industrial modules.",
          t1t2("miner"), t1t2("mining_laser_ii"), t1t2("cargo_expander"), t1t2("survey_scanner"), t1t2("warp_accelerator"),
          short="MOD"),
    ],
    "rigs": [
        N("sk_rigging", "Rigging", "stat", 100, {"ship_def": 5}, "+5 DEF in ship fights. Opens the rigs.",
          t1t2("hull_reinforcer"), t1t2("mining_rig"), t1t2("cargo_rig"), t1t2("hyperspatial_rig"),
          N("sk_adv_rigging", "Advanced Rigging", "passive", 500, {"ship_combat": 0.03},
            "+3% to all your ship's combat stats. Opens the advanced rigs.",
            part("fire_control_rig"), part("gravimetric_rig"), part("sleeper_core_rig"),
            N("sk_rig_mastery", "Rigging Mastery", "ability", 2000, {"extra_rig": 1},
              "+1 rig slot on every ship")),
          short="RIG"),
    ],
    "industry": [
        hull("prospector",
             hull("bedrock", hull("maw")),
             N("sk_mining", "Mining Drone Ops", "stat", 150, {"mining_yield": 0.05}, "+5% mining yield",
               N("sk_mining2", "Mining Barge Ops", "passive", 600, {"mining_yield": 0.12}, "+12% mining yield"),
               short="MINE")),
        hull("mule",
             hull("packhorse", hull("atlas")),
             N("sk_cargo", "Cargo Optimization", "stat", 150, {"cargo_bonus": 0.05}, "+5% cargo space",
               N("sk_cargo2", "Expanded Holds", "passive", 600, {"cargo_bonus": 0.12}, "+12% cargo space"),
               short="CRGO")),
    ],
    "explore": [
        hull("wayfinder",
             hull("siphon", hull("mistcaller", hull("vortex")),
                  N("sk_gas", "Gas Cloud Skimming", "stat", 150, {"gas_yield": 0.06}, "+6% gas yield",
                    N("sk_gas2", "Gas Refining", "passive", 600, {"gas_yield": 0.15}, "+15% gas yield"),
                    short="GAS")),
             N("sk_scan", "Signal Processing", "stat", 150, {"scan_strength": 0.06}, "+6% scan strength",
               N("sk_scan2", "Astrometrics", "passive", 600, {"scan_strength": 0.15}, "+15% scan strength"),
               short="SCAN")),
    ],
}


def weight(node) -> float:
    return max(1.0, sum(weight(c) for c in node["children"]))


def depth(node) -> int:
    return 1 + max((depth(c) for c in node["children"]), default=0)


def place(node, region, parent, level, a0, a1, nodes, links, step, stagger=0.0):
    a = math.radians((a0 + a1) / 2 - 90)
    r = INNER + (level - 1) * step + stagger
    out = {k: v for k, v in node.items() if k not in ("id", "children", "free")}
    out.update(region=region, parent=parent, pos=[round(50 + r * math.cos(a), 2), round(50 + r * math.sin(a), 2)])
    nodes[node["id"]] = out
    links.append(tuple(sorted((node["id"], parent))))
    total = sum(weight(c) for c in node["children"])
    start = a0
    crowded = len(node["children"]) >= 3  # many siblings: every other one sits a little further out
    for i, child in enumerate(node["children"]):
        span = (a1 - a0) * weight(child) / total
        place(child, region, node["id"], level + 1, start, start + span, nodes, links, step,
              step * 0.4 if crowded and i % 2 else 0.0)
        start += span


def _free(roots):
    for n in roots:
        if n.get("free"):
            yield n["id"]
        yield from _free(n["children"])


def build() -> dict:
    nodes = {"ship_root": {"kind": "keystone", "name": "Capsuleer License", "short": "Ships", "region": "piloting",
                           "pos": [50, 50], "passive": {}, "cost": 0, "glyph": "LP",
                           "desc": "Every capsuleer starts here. The free T1 hulls (Lancer, Mule, Prospector, "
                                   "Wayfinder) branch off it."}}
    links: list = []
    regions = {}
    per_leaf = 360 / sum(sum(weight(n) for n in TREES[rid]) + PAD.get(rid, 0) for rid in REGIONS)
    a0 = START_ANGLE
    for rid, (name, emoji, color) in REGIONS.items():
        roots = TREES[rid]
        a1 = a0 + per_leaf * (sum(weight(n) for n in roots) + PAD.get(rid, 0))
        deepest = max(depth(n) for n in roots)
        step = (OUTER - INNER) / max(1, deepest - 1)
        total = sum(weight(n) for n in roots)
        start = a0 + per_leaf * PAD.get(rid, 0) / 2
        for i, n in enumerate(roots):
            span = (a1 - a0 - per_leaf * PAD.get(rid, 0)) * weight(n) / total
            place(n, rid, "ship_root", 1, start, start + span, nodes, links, step, step * 0.4 if i % 2 else 0.0)
            start += span
        a = math.radians((a0 + a1) / 2 - 90)
        edge = 47 / max(abs(math.cos(a)), abs(math.sin(a)))  # out to the edge of the square, past the nodes
        regions[rid] = {"name": name, "emoji": emoji, "color": color,
                        "label_pos": [round(min(86, max(14, 50 + edge * math.cos(a))), 2),
                                      round(min(95, max(5, 50 + edge * math.sin(a))), 2)]}
        a0 = a1
    free = ["ship_root"] + [nid for rid in TREES for nid in _free(TREES[rid])]
    return {"name": "License Board", "emoji": "🚀", "color": [120, 200, 255], "start": "ship_root", "free": free,
            "blurb": "Spend LP from ship fights on hulls, modules, rigs and piloting skills.",
            "legend": {"stat": "Skill", "ability": "License", "passive": "Big skill", "keystone": "Start"},
            "regions": regions, "costs": COSTS, "max_keystones": 1, "nodes": nodes,
            "links": sorted(list(l) for l in set(links))}


def check(board):
    keys = {k for n in board["nodes"].values() for k in n["passive"]}
    for hid, h in HULLS.items():
        assert not h.get("license") or h["license"] in keys, hid
    for pid, p in PARTS.items():
        assert not p.get("license") or p["license"] in keys, pid


def main():
    board = build()
    check(board)
    OUT.write_text(json.dumps(board, ensure_ascii=False, indent=1), encoding="utf-8")
    kinds = {}
    for n in board["nodes"].values():
        kinds[n["kind"]] = kinds.get(n["kind"], 0) + 1
    print(len(board["nodes"]), "nodes", kinds, sum(n["cost"] for n in board["nodes"].values()), "LP in all")


if __name__ == "__main__":
    main()
