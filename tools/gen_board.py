"""Builds data/skill_tree.json: the skill board.

Run from the project folder:  .venv\\Scripts\\python.exe tools\\gen_board.py

The board is a ring of 8 wedges, one per class. Each wedge has 7 rings of nodes (1, 2, 3, 4, 4, 5, 5 from
the centre out = 24 nodes). Every node links to the closest node on the rings inside and outside it, and
neighbours on a ring are linked, but only the inner rings (0-3) link across wedges. The class license
(keystone) sits on the outer edge in the middle of its wedge, so you start on the rim of your own wedge, and
reaching another class means working in toward the centre and back out through its wedge.
Past every license is a small wing (2 big stat nodes and a mastery passive) that only links through that
license: you can only reach it once you hold the class.
"""
import json
import math
import random
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
OUT = DATA / "skill_tree.json"
AB_NAMES = {k: v["name"] for k, v in json.loads((DATA / "abilities.json").read_text(encoding="utf-8")).items()
            if not k.startswith("_")}

RING_COUNTS = [1, 2, 3, 4, 4, 5, 5]
RING_RADIUS = [5 + i * 4.4 for i in range(len(RING_COUNTS))]  # in board units (the board is 0-100)
WING_RADIUS = (36.5, 42.5)  # the 2 wing stat nodes, then the mastery
LABEL_RADIUS = 47.5
CROSS_RINGS = 4  # rings 0-3 link across wedges; the outer rings don't
KEYSTONE_AT = (6, 2)
ABILITY_AT = [(1, 1), (2, 1), (3, 0), (4, 3)]
PASSIVE_AT = [(3, 3), (5, 1), (6, 4)]

# Ring order around the board, starting at the top and going clockwise.
REGIONS = {
    "vanguard": {"name": "Vanguard", "emoji": "🛡️", "color": [240, 140, 60]},
    "warden":   {"name": "Warden",   "emoji": "⚜️", "color": [255, 220, 120]},
    "medic":    {"name": "Medic",    "emoji": "💉", "color": [90, 220, 130]},
    "psion":    {"name": "Psion",    "emoji": "🔮", "color": [255, 110, 200]},
    "hacker":   {"name": "Hacker",   "emoji": "💻", "color": [180, 100, 240]},
    "shade":    {"name": "Shade",    "emoji": "🗡️", "color": [150, 150, 190]},
    "gunner":   {"name": "Gunner",   "emoji": "🎯", "color": [70, 200, 240]},
    "engineer": {"name": "Engineer", "emoji": "🔧", "color": [255, 170, 60]},
}

# Stat node sizes (outer rings give 1.5x).
STAT_STEP = {"hp": 100, "str": 10, "mag": 10, "def": 10, "spd": 1, "crit": 2, "critdmg": 10, "acc": 2, "eva": 2, "res": 3}
STAT_NAME = {"hp": "Vitality", "str": "Power", "mag": "Tech Core", "def": "Plating", "spd": "Reflexes",
             "crit": "Precision", "critdmg": "Lethality", "acc": "Targeting", "eva": "Evasion", "res": "Resolve"}
THEMES = {
    "vanguard": ["hp", "def", "str", "hp", "def", "critdmg", "res"],
    "warden":   ["def", "res", "hp", "mag", "res", "hp", "def"],
    "medic":    ["mag", "hp", "res", "spd", "mag", "def", "eva"],
    "psion":    ["mag", "res", "crit", "mag", "acc", "spd", "critdmg"],
    "hacker":   ["mag", "acc", "spd", "mag", "crit", "eva", "res"],
    "shade":    ["eva", "crit", "str", "spd", "critdmg", "eva", "acc"],
    "gunner":   ["str", "crit", "critdmg", "acc", "str", "spd", "crit"],
    "engineer": ["mag", "def", "acc", "hp", "mag", "res", "str"],
}

KEYSTONES = {
    "vanguard": {"name": "Bulwark", "abilities": ["provoke", "shield_bash"], "stats": {"hp": 200, "def": 10},
                 "passive": {"guard": 0.1, "counter": 0.25},
                 "desc": "Take 10% less damage · 25% chance to counter single-target attacks"},
    "warden":   {"name": "Aegis", "abilities": ["mirror_ward", "sanctuary"], "stats": {"def": 10, "res": 10},
                 "passive": {"aura_guard": 0.1, "thorns": 0.1},
                 "desc": "Your whole side takes 10% less damage · reflect 10% of damage you take"},
    "medic":    {"name": "Triage", "abilities": ["nano_patch", "combat_stims"], "stats": {"mag": 10, "hp": 100},
                 "passive": {"heal_power": 0.25, "cleanse_on_heal": 1},
                 "desc": "+25% healing · every heal also removes a debuff"},
    "psion":    {"name": "Resonance", "abilities": ["mind_spike", "psychic_rupture"], "stats": {"mag": 10, "res": 5},
                 "passive": {"stack_bonus": 0.5, "spell_power": 0.05},
                 "desc": "Debuffs you apply get +50% stacks · +5% ability power"},
    "hacker":   {"name": "Exploit", "abilities": ["corrode", "static_field"], "stats": {"mag": 10, "acc": 3},
                 "passive": {"exploit": 0.15, "debuff_extend": 1},
                 "desc": "+15% damage per different debuff on the target · your debuffs last 1 turn longer"},
    "shade":    {"name": "Shadowstep", "abilities": ["smoke_bomb", "eviscerate"], "stats": {"eva": 10, "crit": 5},
                 "passive": {"stealth_start": 1, "ambush": 0.3},
                 "desc": "Start every fight in Stealth · hits from Stealth deal +30% more"},
    "gunner":   {"name": "Deadeye", "abilities": ["precision_shot", "paint_target"], "stats": {"str": 10, "critdmg": 25},
                 "passive": {"focus_on_hit": 1},
                 "desc": "Every hit you land gives you a stack of Focus (+2% CRIT, +2% ACC each)"},
    "engineer": {"name": "Overclock", "abilities": ["sentry_turret", "sticky_charge"], "stats": {"mag": 10, "def": 10},
                 "passive": {"buff_extend": 1, "gadget_power": 0.3},
                 "desc": "Your buffs last 1 turn longer · turrets, bombs and shields are 30% stronger"},
}

ABILITIES = {  # 4 per region, inner to outer
    "vanguard": ["leg_sweep", "seismic_slam", "iron_will", "pile_driver"],
    "warden":   ["radiant_lance", "guardian_pulse", "bastion", "purge"],
    "medic":    ["toxin_dart", "barrier_field", "adrenal_surge", "nanite_swarm"],
    "psion":    ["cryokinesis", "dread", "mind_blast", "psionic_shatter"],
    "hacker":   ["virus", "emp", "system_lockout", "overload"],
    "shade":    ["garrote", "hemorrhage", "vanish", "flashbang"],
    "gunner":   ["cryo_round", "incendiary_round", "steady_aim", "railgun"],
    "engineer": ["fuel_spray", "shield_drone", "tesla_coil", "flamethrower"],
}
# bullet_storm and overclock_rig sit on the boundaries between wedges (see BOUNDARY below).

PASSIVES = {
    "vanguard": [("Thick Plating", {"guard": 0.05}, "Take 5% less damage"),
                 ("Riposte", {"counter": 0.15}, "15% chance to counter single-target attacks"),
                 ("Last Stand", {"last_stand": 0.3}, "+30% damage while below 30% HP")],
    "warden":   [("Spiked Ward", {"thorns": 0.1}, "Reflect 10% of damage you take"),
                 ("Shield Wall", {"aura_guard": 0.04}, "Your whole side takes 4% less damage"),
                 ("Steadfast", {"cc_resist": 0.25}, "25% chance to shrug off Stun, Silence and other crowd control")],
    "medic":    [("Field Surgeon", {"heal_power": 0.15}, "+15% healing"),
                 ("Nanite Blood", {"regen": 0.03}, "Regenerate 3% of max HP every turn"),
                 ("Antibodies", {"cc_resist": 0.15, "regen": 0.01}, "15% chance to shrug off crowd control · 1% regen")],
    "psion":    [("Lingering Thoughts", {"debuff_extend": 1}, "Your debuffs last 1 turn longer"),
                 ("Echo", {"stack_bonus": 0.25}, "Debuffs you apply get +25% stacks"),
                 ("Mind Over Matter", {"spell_power": 0.1}, "+10% ability power")],
    "hacker":   [("Backdoor", {"exploit": 0.03}, "+3% damage per different debuff on the target"),
                 ("Zero-Day", {"debuff_extend": 1}, "Your debuffs last 1 turn longer"),
                 ("Root Access", {"spell_power": 0.08}, "+8% ability power")],
    "shade":    [("Finisher", {"execute": 0.25}, "+25% damage to targets below 30% HP"),
                 ("Blood Siphon", {"lifesteal": 0.08}, "Heal for 8% of the damage you deal"),
                 ("Ambusher", {"ambush": 0.2}, "Hits from Stealth deal +20% more")],
    "gunner":   [("AP Rounds", {"pierce": 0.2}, "Ignore 20% of the target's DEF"),
                 ("Executioner", {"execute": 0.2}, "+20% damage to targets below 30% HP"),
                 ("Trigger Discipline", {"spell_power": 0.08}, "+8% ability power")],
    "engineer": [("Capacitors", {"gadget_power": 0.2}, "Turrets, bombs and shields are 20% stronger"),
                 ("Long-Life Cells", {"buff_extend": 1}, "Your buffs last 1 turn longer"),
                 ("Reinforced Frame", {"guard": 0.04, "cc_resist": 0.1}, "Take 4% less damage · 10% crowd control resist")],
}

# A few extra ability nodes on the edges between two wedges (node, ability).
BOUNDARY = {("gunner", 5, 4): "bullet_storm", ("engineer", 5, 0): "overclock_rig"}

# The wing past each class license: two big stat nodes, then the class mastery.
WINGS = {
    "vanguard": [("hp", 400), ("def", 30), ("Juggernaut", {"guard": 0.08, "last_stand": 0.2},
                                            "Take 8% less damage · +20% damage while below 30% HP")],
    "warden":   [("res", 10), ("def", 30), ("Living Fortress", {"aura_guard": 0.06, "thorns": 0.1},
                                             "Your whole side takes 6% less damage · reflect 10% of damage taken")],
    "medic":    [("mag", 30), ("hp", 300), ("Miracle Worker", {"heal_power": 0.25, "regen": 0.02},
                                             "+25% healing · regenerate 2% of max HP every turn")],
    "psion":    [("mag", 30), ("crit", 6), ("Overmind", {"spell_power": 0.12, "stack_bonus": 0.25},
                                            "+12% ability power · debuffs you apply get +25% stacks")],
    "hacker":   [("mag", 30), ("acc", 6), ("Rootkit", {"exploit": 0.05, "spell_power": 0.08},
                                           "+5% damage per different debuff on the target · +8% ability power")],
    "shade":    [("crit", 6), ("eva", 8), ("Death Mark", {"execute": 0.3, "lifesteal": 0.06},
                                           "+30% damage to targets below 30% HP · heal for 6% of damage dealt")],
    "gunner":   [("str", 30), ("critdmg", 30), ("Marksman", {"pierce": 0.2, "spell_power": 0.08},
                                                "Ignore 20% of the target's DEF · +8% ability power")],
    "engineer": [("mag", 30), ("def", 25), ("Master Artificer", {"gadget_power": 0.3, "buff_extend": 1},
                                               "Turrets, bombs and shields are 30% stronger · your buffs last 1 turn longer")],
}

COSTS = {"stat": 100, "ability": 250, "passive": 400, "keystone": 1000}  # SP (every SP spent also raises your level)


def angle(w: int, ring: int, j: int) -> float:
    n = RING_COUNTS[ring]
    return math.radians(-90 - 22.5 + w * 45 + (j + 0.5) * 45 / n)


def main():
    rng = random.Random(7)
    order = list(REGIONS)
    nodes: dict[str, dict] = {}
    grid: dict[tuple[int, int, int], str] = {}  # (wedge, ring, j) -> node id

    for w, rid in enumerate(order):
        theme = THEMES[rid]
        k = 0
        for ring, n in enumerate(RING_COUNTS):
            for j in range(n):
                a = angle(w, ring, j)
                r = RING_RADIUS[ring]
                pos = [round(50 + r * math.cos(a), 2), round(50 + r * math.sin(a), 2)]
                if (ring, j) == KEYSTONE_AT:
                    ks = KEYSTONES[rid]
                    nid = f"ks_{rid}"
                    node = {"kind": "keystone", "name": f"{REGIONS[rid]['name']} License: {ks['name']}",
                            "short": ks["name"], "cls": rid, "stats": ks["stats"], "passive": ks["passive"],
                            "abilities": ks["abilities"], "desc": ks["desc"]}
                elif (rid, ring, j) in BOUNDARY:
                    ab = BOUNDARY[(rid, ring, j)]
                    nid = f"{rid}_{ab}"
                    node = {"kind": "ability", "ability": ab, "name": AB_NAMES[ab]}
                elif (ring, j) in ABILITY_AT:
                    ab = ABILITIES[rid][ABILITY_AT.index((ring, j))]
                    nid = f"{rid}_{ab}"
                    node = {"kind": "ability", "ability": ab, "name": AB_NAMES[ab]}
                elif (ring, j) in PASSIVE_AT:
                    name, passive, desc = PASSIVES[rid][PASSIVE_AT.index((ring, j))]
                    nid = f"{rid}_p{PASSIVE_AT.index((ring, j)) + 1}"
                    node = {"kind": "passive", "name": name, "passive": passive, "desc": desc}
                else:
                    stat = theme[k % len(theme)]
                    if rng.random() < 0.25:  # some variety
                        stat = rng.choice(theme)
                    k += 1
                    amount = STAT_STEP[stat] * (1.5 if ring >= 5 else 1)
                    amount = int(amount) if amount == int(amount) else round(amount)
                    nid = f"{rid}_{ring}{j}"
                    node = {"kind": "stat", "name": STAT_NAME[stat] + (" II" if ring >= 5 else ""),
                            "stats": {stat: amount}}
                node["region"] = rid
                node["pos"] = pos
                nodes[nid] = node
                grid[(w, ring, j)] = nid

    links = set()

    def link(a, b):
        if a != b:
            links.add(tuple(sorted((a, b))))

    total = len(order)
    for ring, n in enumerate(RING_COUNTS):
        if ring < CROSS_RINGS:  # inner rings: all the way around the board
            seq = [grid[(w, ring, j)] for w in range(total) for j in range(n)]
            for i, nid in enumerate(seq):
                link(nid, seq[(i + 1) % len(seq)])
        else:  # outer rings: only within the wedge
            for w in range(total):
                for j in range(n - 1):
                    link(grid[(w, ring, j)], grid[(w, ring, j + 1)])

    # the wing past each license
    for w, rid in enumerate(order):
        centre = math.radians(-90 + w * 45)
        ks = f"ks_{rid}"
        (s1, v1), (s2, v2), (mname, mpass, mdesc) = WINGS[rid]
        wing = []
        for i, (stat, amount) in enumerate(((s1, v1), (s2, v2))):
            a = centre + math.radians(-7 if i == 0 else 7)
            nid = f"{rid}_w{i + 1}"
            nodes[nid] = {"kind": "stat", "name": STAT_NAME[stat] + " III", "stats": {stat: amount}, "region": rid,
                          "pos": [round(50 + WING_RADIUS[0] * math.cos(a), 2), round(50 + WING_RADIUS[0] * math.sin(a), 2)]}
            link(ks, nid)
            wing.append(nid)
        nid = f"{rid}_mastery"
        nodes[nid] = {"kind": "passive", "name": mname, "passive": mpass, "desc": mdesc, "region": rid,
                      "pos": [round(50 + WING_RADIUS[1] * math.cos(centre), 2),
                              round(50 + WING_RADIUS[1] * math.sin(centre), 2)]}
        for wid in wing:
            link(wid, nid)
    for ring in range(len(RING_COUNTS) - 1):
        inner = [(angle(w, ring, j), grid[(w, ring, j)]) for w in range(total) for j in range(RING_COUNTS[ring])]
        outer = [(angle(w, ring + 1, j), grid[(w, ring + 1, j)]) for w in range(total)
                 for j in range(RING_COUNTS[ring + 1])]

        def nearest(a, pool):
            return min(pool, key=lambda p: abs((p[0] - a + math.pi) % (2 * math.pi) - math.pi))[1]

        for a, nid in outer:
            link(nid, nearest(a, inner))
        for a, nid in inner:
            link(nid, nearest(a, outer))

    regions = {}
    for w, rid in enumerate(order):
        a = math.radians(-90 + w * 45 + 14)  # beside the wing, not on top of it
        x = min(max(50 + LABEL_RADIUS * math.cos(a), 9), 91)
        y = min(max(50 + LABEL_RADIUS * math.sin(a), 2.5), 97.5)
        regions[rid] = dict(REGIONS[rid], label_pos=[round(x, 2), round(y, 2)])
    out = {"regions": regions, "costs": COSTS, "max_keystones": 3, "nodes": nodes,
           "links": sorted(list(l) for l in links)}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    kinds = {}
    for n in nodes.values():
        kinds[n["kind"]] = kinds.get(n["kind"], 0) + 1
    print(f"{len(nodes)} nodes, {len(links)} links, {kinds}, full board costs {sum(COSTS[n['kind']] for n in nodes.values())} LP")


if __name__ == "__main__":
    main()
