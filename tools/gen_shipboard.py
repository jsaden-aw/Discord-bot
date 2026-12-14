"""Builds data/ship_board.json: the 🚀 License board, paid in LP (from ship fights).

Run from the project folder:  .venv\\Scripts\\python.exe tools\\gen_shipboard.py

The board is a set of trees growing out of the centre, one wedge per region:
  Piloting     gunnery (damage, accuracy, crits), navigation (speed, evasion) and defence (HP, DEF, RES)
  Concord      their hulls, frigate to titan: lasers, armor, remote repair (only in Concord hulls)
  Covenant     their hulls: autocannons, drones, raw damage and crits (only in Covenant hulls)
  Compact      their hulls: missiles, shields, speed and evasion (only in Compact hulls)
               Each faction hull has a ranked hull skill (hs_<faction>_<size>) that boosts that faction's
               specialities in its hulls of that size, like EVE's racial ship skills.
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

# hull LP cost by license tier: cheap to start, and only the big hulls get really pricey
HULL_COST = {"lancer": 0, "mule": 0, "prospector": 0, "wayfinder": 0,
             "siphon": 400, "bedrock": 500, "packhorse": 500, "ghostline": 900, "mistcaller": 900,
             "maw": 1500, "atlas": 1500, "bulwark_courier": 1900, "vortex": 2500,
             "mender": 1000, "whisper": 1000, "hollow_choir": 1000}
FACTION_COST = {1: 300, 2: 4000, 3: 8000, 4: 12000, 5: 16000}  # by hull size: frigate .. titan (warships are the long grind)
PART_COST = {(1, "upgrade"): 100, (1, "rig"): 150, (2, "upgrade"): 400, (2, "rig"): 500, (3, "upgrade"): 1200,
             ("adv", "rig"): 800}
RANK_COST = [100, 200, 300, 400, 500]  # a ranked license: buy it up to 5 times, each rank dearer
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
    if cost is None or isinstance(cost, list):  # a ranked license (a list: its own price per rank)
        costs = cost or RANK_COST
        node.update(cost=costs[0], ranks=len(costs), rank_cost=costs)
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


def _part(pid, *children):
    p = PARTS[pid]
    return N(f"lic_{pid}", p["name"], "ability", PART_COST[(p["tier"], p["type"])], {p["license"]: 1},
             f"Fit the {p['name']}: {p['desc']}", *children)


GROUPS = {  # licenses that cover a family of parts (each part's "license" names the group)
    "drones": ("Combat Drones", "Fit a Combat Drone Bay: drones hit every turn, no guns needed",
               "Combat Drones II", "Fit the Combat Drone Bay II"),
    "capwar": ("Capacitor Warfare", "Fit Energy Neutralizers, Nosferatus and Stasis Webifiers",
               "Capacitor Warfare II", "Fit the Tech II capacitor warfare modules and webs"),
    "ewar": ("Electronic Warfare", "Fit ECM Jammers, Target Painters and Tracking Disruptors",
             "Electronic Warfare II", "Fit the Tech II electronic warfare modules"),
    "logistics": ("Logistics", "Fit Remote Shield Boosters and Remote Armor Repairers",
                  "Logistics II", "Fit the Tech II remote repairers"),
}


def part(pid, *children):
    if pid in PARTS:
        return _part(pid, *children)
    base, t2 = pid.removesuffix("_t2"), pid.endswith("_t2")
    name, desc = GROUPS[base][2:] if t2 else GROUPS[base][:2]
    return N(f"lic_{pid}", name, "ability", PART_COST[(2 if t2 else 1, "upgrade")], {f"part_{pid}": 1}, desc,
             *children)


def tech3(pid, part_id):
    p = PARTS[part_id]
    return N(f"lic_{pid}_t3", p["name"], "ability", PART_COST[(3, "upgrade")], {p["license"]: 1},
             f"Fit the {p['name']}: {p['desc']}")


def t1t2(pid, rank=None, *extra):
    """T1 part -> (its ranked skill ->) T2 part (-> T3 part, if there is one) plus any extra children of the T2."""
    t3 = next((k for k, v in PARTS.items() if v.get("license") == f"part_{pid}_t3"), None)
    t2 = part(pid + "_t2", *([tech3(pid, t3)] if t3 else []), *extra)
    return part(pid, rank(t2) if rank else t2)


def R(nid, name, passive, desc, short):
    """A ranked license (5 ranks, 100-500 LP); call the result with the nodes that hang off it."""
    return lambda *children: N(nid, name, "stat", None, passive, f"{desc} per rank (5 ranks)", *children, short=short)


# Faction hull skills: one ranked skill per faction and hull size, behind that size's hull license. Each rank
# boosts that faction's specialities, but only in its hulls of that size (perk keys like "concord.s2.laser_dmg").
SIZE_NAME = {1: "Frigate", 2: "Cruiser", 3: "Battleship", 4: "Marauder", 5: "Titan"}
SIZE_WHAT = {1: "frigates", 2: "battlecruisers and cruisers", 3: "battleships", 4: "marauders", 5: "titans"}
SIZE_COST = {1: [100, 200, 300, 400, 500], 2: [200, 400, 600, 800, 1000], 3: [300, 600, 900, 1200, 1500],
             4: [500, 1000, 1500, 2000, 2500], 5: [800, 1600, 2400, 3200, 4000]}
SPECIALITY = {  # per rank, in that faction's hulls of that size
    "concord": ({"laser_dmg": 0.05, "armor_pct": 0.05}, "+5% laser damage and +5% armor HP"),
    "compact": ({"missile_dmg": 0.05, "shield_pct": 0.05}, "+5% missile damage and +5% shield HP"),
    "covenant": ({"gun_dmg": 0.05, "drone_dmg": 0.05}, "+5% autocannon damage and +5% drone damage"),
}


def hull_skill(f, size):
    perks, what = SPECIALITY[f]
    name = f"{FACTION_NAME[f]} {SIZE_NAME[size]}"
    return N(f"hs_{f}_{size}", name, "stat", SIZE_COST[size], {f"{f}.s{size}.{k}": v for k, v in perks.items()},
             f"{what} per rank, in {FACTION_NAME[f]} {SIZE_WHAT[size]} (5 ranks)", short=SIZE_NAME[size][:3].upper())


def fac(f, key, value):
    return {f"{f}.{key}": value}


TREES = {
    "piloting": [
        hull("lancer",
             N("sk_gunnery1", "Gunnery I", "stat", 150, {"ship_dmg": 10}, "+10 ATK and TECH in ship fights",
               N("sk_gunnery2", "Gunnery II", "stat", 300, {"ship_dmg": 20}, "+20 ATK and TECH in ship fights",
                 N("sk_gunnery3", "Gunnery III", "passive", 600, {"ship_dmg": 40}, "+40 ATK and TECH in ship fights",
                   N("sk_capital_gunnery", "Capital Gunnery", "passive", 1500, {"ship_combat": 0.08},
                     "+8% to all your ship's combat stats",
                     N("sk_fleet_command", "Fleet Command", "passive", 2500, {"ship_combat": 0.12},
                       "+12% to all your ship's combat stats"))),
                 N("sk_surgical", "Surgical Strike", "stat", 400, {"ship_crit": 3, "ship_critdmg": 10},
                   "+3% CRIT and +10% CRIT DMG in ship fights", short="CRT"),
                 short="GUN"),
               R("rk_gunnery_drills", "Gunnery Drills", {"ship_dmg": 8}, "+8 ATK and TECH in ship fights", "GUN+")(),
               short="GUN"),
             N("sk_motion", "Motion Prediction", "stat", 150, {"ship_acc": 4}, "+4% ACC in ship fights",
               N("sk_sharpshooter", "Sharpshooter", "passive", 500, {"ship_acc": 6, "ship_crit": 2},
                 "+6% ACC and +2% CRIT in ship fights"), short="ACC"),
             N("sk_navigation", "Navigation", "stat", 150, {"ship_spd": 1}, "+1 SPD in ship fights (act sooner)",
               N("sk_evasive", "Evasive Maneuvering", "stat", 300, {"ship_eva": 3}, "+3% EVA in ship fights",
                 N("sk_evasive2", "Evasive Maneuvering II", "passive", 600, {"ship_eva": 5, "ship_spd": 1},
                   "+5% EVA and +1 SPD in ship fights"), short="EVA"),
               N("sk_warp", "Warp Drive Tuning", "stat", 150, {"fuel_eff": 0.06}, "-6% fuel per jump", short="FUEL"),
               R("rk_capacitor", "Capacitor Management", {"ship_cap": 10, "ship_cap_regen": 1},
                 "+10 capacitor and +1 capacitor recharge in ship fights", "CAP")(),
               short="SPD"),
             N("sk_shield1", "Shield Operation", "stat", 150, {"ship_hp": 100}, "+100 HP in ship fights",
               N("sk_shield2", "Shield Operation II", "stat", 300, {"ship_hp": 250}, "+250 HP in ship fights",
                 N("sk_hull_upgrades", "Hull Upgrades", "passive", 600, {"ship_hp": 500, "ship_def": 20},
                   "+500 HP and +20 DEF in ship fights"), short="HP"),
               N("sk_armor", "Armor Layering", "stat", 300, {"ship_def": 15}, "+15 DEF in ship fights",
                 N("sk_resist", "Resistance Phasing", "passive", 600, {"ship_res": 4},
                   "+4% RES in ship fights (shrugs off debuffs)"), short="DEF"),
               R("rk_hull_training", "Hull Training", {"ship_hp": 80}, "+80 HP in ship fights", "HP+")(),
               short="HP")),
    ],
    "concord": [  # lasers, armor, remote repair
        hull("halberd", hull_skill("concord", 1),
             hull("rampart", hull_skill("concord", 2),
                  hull("sovereign", hull_skill("concord", 3),
                       hull("arbiter", hull_skill("concord", 4),
                            hull("aegis_throne", hull_skill("concord", 5)),
                            N("con_bastion", "Bastion Protocols", "passive", 1500,
                              {**fac("concord", "ship_res", 6), **fac("concord", "ship_hp", 800)},
                              "In Concord hulls: +800 HP and +6% RES")),
                       N("con_heavy_drones", "Laser Focusing", "passive", 1000, fac("concord", "laser_dmg", 0.15),
                         "In Concord hulls: +15% laser damage")),
                  N("con_shield", "Armor Doctrine", "passive", 600, fac("concord", "ship_hp", 400),
                    "In Concord hulls: +400 HP"),
                  N("con_armor", "Armor Hardening", "stat", 400, fac("concord", "ship_def", 30),
                    "In Concord hulls: +30 DEF", short="DEF"),
                  hull("mender")),
             N("con_drones", "Remote Armor Repair", "passive", 500, fac("concord", "remote_repair", 0.05),
               "In Concord hulls: each turn, repair the most damaged squadmate (or you) for 5% of their max HP",
               N("con_drones2", "Armor Honeycombing", "stat", 250, fac("concord", "armor_pct", 0.06),
                 "In Concord hulls: +6% armor HP", short="ARM"))),
    ],
    "covenant": [  # autocannons, drones, capacitor warfare, raw damage
        hull("cinder", hull_skill("covenant", 1),
             hull("penitent", hull_skill("covenant", 2),
                  hull("reliquary", hull_skill("covenant", 3),
                       hull("pyre_saint", hull_skill("covenant", 4),
                            hull("last_rite", hull_skill("covenant", 5)),
                            N("cov_martyr", "Martyr's Fury", "passive", 1500,
                              {**fac("covenant", "ship_dmg", 120), **fac("covenant", "ship_critdmg", 25)},
                              "In Covenant hulls: +120 ATK and TECH, +25% CRIT DMG")),
                       N("cov_burn", "Burn-Through", "passive", 1000, fac("covenant", "pierce", 0.15),
                         "In Covenant hulls: your hits ignore 15% of the target's DEF")),
                  N("cov_pyre", "Pyre Targeting", "passive", 600,
                    {**fac("covenant", "ship_crit", 5), **fac("covenant", "ship_acc", 4)},
                    "In Covenant hulls: +5% CRIT, +4% ACC"),
                  N("cov_zealot2", "Drone Swarm", "passive", 400, fac("covenant", "drones", 0.15),
                    "In Covenant hulls: launch combat drones. Each turn they hit a foe for 15% of your attack stat"),
                  hull("hollow_choir")),
             N("cov_zealot", "Zealot Gunnery", "passive", 500, fac("covenant", "ship_dmg", 40),
               "In Covenant hulls: +40 ATK and TECH",
               N("cov_heat", "Heat Sinks", "stat", 250, fac("covenant", "ship_crit", 2),
                 "In Covenant hulls: +2% CRIT", short="CRT"))),
    ],
    "compact": [  # missiles, shields, electronic warfare, speed
        hull("gadfly", hull_skill("compact", 1),
             hull("privateer", hull_skill("compact", 2),
                  hull("free_admiral", hull_skill("compact", 3),
                       hull("liberator", hull_skill("compact", 4),
                            hull("open_sky", hull_skill("compact", 5)),
                            N("cmp_logistics", "Fleet Shield Wing", "passive", 1500,
                              {**fac("compact", "shield_pct", 0.06), **fac("compact", "aura_guard", 0.08)},
                              "In Compact hulls: +6% shield HP, and your squad takes 8% less damage")),
                       N("cmp_rr2", "Guided Missile Precision", "passive", 1000, fac("compact", "missile_dmg", 0.15),
                         "In Compact hulls: +15% missile damage")),
                  N("cmp_evasive", "Evasive Doctrine", "passive", 600,
                    {**fac("compact", "ship_eva", 6), **fac("compact", "ship_spd", 1)},
                    "In Compact hulls: +6% EVA and +1 SPD"),
                  N("cmp_ab", "Afterburner Tuning", "stat", 400, fac("compact", "ship_spd", 1),
                    "In Compact hulls: +1 SPD", short="SPD"),
                  hull("whisper")),
             N("cmp_rr1", "Shield Harmonics", "passive", 500, fac("compact", "shield_pct", 0.06),
               "In Compact hulls: +6% shield HP",
               N("cmp_flight", "Flight Surgeon", "stat", 250, fac("compact", "ship_hp", 150),
                 "In Compact hulls: +150 HP", short="HP"))),
    ],
    "modules": [
        N("sk_combat_mods", "Combat Module Fitting", "stat", 100, {"ship_hp": 50},
          "+50 HP in ship fights. Opens the combat modules.",
          t1t2("pulse_laser", R("rk_laser_spec", "Laser Specialization", {"laser_dmg": 0.1},
                                "+10% damage from lasers", "LSR")),
          t1t2("autocannon", R("rk_gun_spec", "Autocannon Specialization", {"gun_dmg": 0.1},
                               "+10% damage from autocannons", "GUN")),
          t1t2("missile_launcher", R("rk_missile_spec", "Missile Specialization", {"missile_dmg": 0.1},
                                     "+10% damage from missiles", "MSL")),
          t1t2("weapon_battery", R("rk_weapon_upgrades", "Weapon Upgrades", {"weapon_dmg": 0.03},
                                   "+3% damage from every weapon", "WPN")),
          t1t2("drones", R("rk_drone_spec", "Drone Specialization", {"drone_dmg": 0.1},
                           "+10% drone damage", "DRN")),
          t1t2("capwar"), t1t2("ewar"),
          t1t2("targeting_uplink", R("rk_targeting", "Targeting Systems", {"ship_acc": 2, "ship_crit": 1},
                                     "+2% ACC and +1% CRIT in ship fights", "TGT")),
          t1t2("shield_booster", R("rk_shield_mgmt", "Shield Management", {"shield_pct": 0.05},
                                   "+5% shield HP", "SHD"), t1t2("logistics")),
          t1t2("armor_plates", R("rk_armor_comp", "Armor Compensation", {"armor_pct": 0.05},
                                 "+5% armor HP", "ARM")),
          t1t2("afterburner", R("rk_afterburner", "Afterburner Mastery", {"ship_eva": 2},
                                "+2% EVA in ship fights", "EVA")),
          N("sk_fitting_mastery", "Fitting Mastery", "ability", 2000, {"extra_upgrade": 1},
            "+1 upgrade slot on every ship"), short="MOD"),
        N("sk_ind_mods", "Industrial Module Fitting", "stat", 100, {"cargo_bonus": 0.02},
          "+2% cargo space. Opens the industrial modules.",
          t1t2("miner"),
          t1t2("mining_laser_ii", R("rk_mining_upgrades", "Mining Upgrades", {"mining_yield": 0.03},
                                    "+3% mining yield", "MINE")),
          t1t2("cargo_expander", R("rk_cargo_handling", "Cargo Handling", {"cargo_bonus": 0.03},
                                   "+3% cargo space", "CRGO")),
          t1t2("survey_scanner", R("rk_survey", "Survey Analysis", {"scan_strength": 0.04},
                                   "+4% scan strength", "SCAN")),
          part("warp_accelerator", part("warp_accelerator_t2"), t1t2("warp_stabilizer")),
          short="MOD"),
    ],
    "rigs": [
        N("sk_rigging", "Rigging", "stat", 100, {"ship_def": 5}, "+5 DEF in ship fights. Opens the rigs.",
          t1t2("hull_reinforcer", R("rk_hull_rigging", "Hull Rigging", {"hull_pct": 0.05}, "+5% hull HP", "HUL")),
          t1t2("shield_rig"), t1t2("armor_rig"), t1t2("cap_rig"), t1t2("targeting_rig"),
          t1t2("mining_rig"), t1t2("cargo_rig"), t1t2("hyperspatial_rig"),
          N("sk_adv_rigging", "Advanced Rigging", "passive", 600, {"ship_combat": 0.03},
            "+3% to all your ship's combat stats. Opens the advanced rigs.",
            part("fire_control_rig"), part("gravimetric_rig"), part("sleeper_core_rig"),
            N("sk_rig_mastery", "Rigging Mastery", "ability", 3000, {"extra_rig": 1},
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
             hull("packhorse", hull("atlas"), hull("ghostline", hull("bulwark_courier"))),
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


GAP = 5.2  # nodes closer than this (on the 0-100 board) get pushed apart
EDGE = 3.0  # how far a node keeps from its region's wedge borders, in board units


def spread(nodes, wedges, rounds=600):
    """Push crowded nodes apart. Each node stays inside its own region's wedge, further from the centre than its
    parent (so every branch runs outward) and on the board."""
    ids = [n for n in nodes if nodes[n].get("parent")]  # everything but the centre
    pos = {n: list(nodes[n]["pos"]) for n in nodes}
    for _ in range(rounds):
        moved = 0.0
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                dx, dy = pos[b][0] - pos[a][0], pos[b][1] - pos[a][1]
                d = math.hypot(dx, dy)
                if d >= GAP:
                    continue
                if d < 1e-6:
                    dx, dy, d = 0.01, 0.0, 0.01
                push = (GAP - d) / 2 * 0.5
                pos[a][0] -= dx / d * push
                pos[a][1] -= dy / d * push
                pos[b][0] += dx / d * push
                pos[b][1] += dy / d * push
                moved += push
        for n in ids:  # keep every node in its wedge, outside its parent, and on the board
            a0, a1 = wedges[nodes[n]["region"]]
            x, y = pos[n][0] - 50, pos[n][1] - 50
            r = math.hypot(x, y)
            ang = (math.degrees(math.atan2(y, x)) + 90 - a0) % 360 + a0
            pr = math.hypot(pos[nodes[n]["parent"]][0] - 50, pos[nodes[n]["parent"]][1] - 50)
            r = max(r, pr + 3.0, 8.0)
            pad = math.degrees(EDGE / max(r, 1))
            lo, hi = a0 + pad, a1 - pad
            if lo > hi:
                lo = hi = (a0 + a1) / 2
            ang = min(hi, max(lo, ang))
            t = math.radians(ang - 90)
            pos[n] = [50 + r * math.cos(t), 50 + r * math.sin(t)]
            pos[n][0] = min(97.0, max(3.0, pos[n][0]))
            pos[n][1] = min(97.0, max(3.0, pos[n][1]))
        if moved < 0.01:
            break
    for n in ids:
        nodes[n]["pos"] = [round(pos[n][0], 2), round(pos[n][1], 2)]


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
    regions, wedges = {}, {}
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
        wedges[rid] = (a0, a1)
        a = math.radians((a0 + a1) / 2 - 90)
        edge = 47 / max(abs(math.cos(a)), abs(math.sin(a)))  # out to the edge of the square, past the nodes
        regions[rid] = {"name": name, "emoji": emoji, "color": color, "arc": [round(a0, 2), round(a1, 2)],
                        "label_pos": [round(min(86, max(14, 50 + edge * math.cos(a))), 2),
                                      round(min(95, max(5, 50 + edge * math.sin(a))), 2)]}
        a0 = a1
    spread(nodes, wedges)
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
