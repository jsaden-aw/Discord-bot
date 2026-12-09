"""Builds data/professions.json: one small license board per profession.

Run from the project folder:  .venv\\Scripts\\python.exe tools\\gen_professions.py

Each board has a centre node you own from the start, then rings of 6, 9 and 9 nodes. Node kinds:
stat (1 PP, a small perk), passive (2 PP, a bigger perk) and ability (3 PP, an "unlock": a new ore, blueprint tier,
fitting slot...). Perk keys are read by game/universe.py.
"""
import json
import math
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "data" / "professions.json"
RINGS = [6, 9, 9]
RADIUS = [17, 31, 45]
COSTS = {"stat": 1, "passive": 2, "ability": 3, "keystone": 0}


def perk(name, perks, desc, short):
    return {"kind": "stat", "name": name, "passive": perks, "desc": desc, "short": short}


def big(name, perks, desc):
    return {"kind": "passive", "name": name, "passive": perks, "desc": desc}


def unlock(name, key, desc, value=1):
    return {"kind": "ability", "name": name, "passive": {key: value}, "desc": desc}


PROFESSIONS = {
    "mining": {
        "name": "Mining", "emoji": "⛏️", "color": [240, 190, 90],
        "blurb": "Strip ore out of asteroid belts and harvest gas. Earn PP for the value of the ore you mine.",
        "root": big("Mining Certification", {"mining_yield": 0.0}, "Licensed to run mining lasers in Reach space"),
        "small": [perk("Laser Calibration", {"mining_yield": 0.05}, "+5% mining yield", "YLD"),
                  perk("Ore Sorting", {"refine_yield": 0.03}, "+3% refining yield", "REF"),
                  perk("Extended Shifts", {"mining_minutes": 10}, "Mining runs can last 10 minutes longer", "MIN")],
        "ring2": [big("Deep Core Mining", {"mining_yield": 0.15}, "+15% mining yield"),
                  big("Reprocessing Expert", {"refine_yield": 0.1}, "+10% refining yield"),
                  unlock("Korvium Processing", "ore_korvium", "Lets you mine Korvium (low-security belts)")],
        "ring3": [big("Hardened Lasers", {"mining_yield": 0.2}, "+20% mining yield"),
                  unlock("Aetherite Processing", "ore_aetherite", "Lets you mine Aetherite (the most dangerous belts)"),
                  unlock("Gas Harvesting", "gas_harvest", "Lets you harvest gas clouds in wormhole space")],
    },
    "industry": {
        "name": "Industry", "emoji": "🏭", "color": [150, 200, 255],
        "blurb": "Run blueprints in station factories. Earn PP for every job you finish (longer jobs pay more).",
        "root": big("Industrial License", {"job_slots": 0}, "Licensed to run manufacturing jobs (1 job at a time)"),
        "small": [perk("Material Efficiency", {"material_eff": 0.02}, "Jobs use 2% fewer materials", "MAT"),
                  perk("Production Efficiency", {"time_eff": 0.05}, "Jobs finish 5% faster", "TIME"),
                  perk("Scrap Recovery", {"refine_yield": 0.02}, "+2% refining yield", "REF")],
        "ring2": [big("Mass Production", {"job_slots": 1}, "+1 manufacturing job at a time"),
                  big("Lean Manufacturing", {"material_eff": 0.06}, "Jobs use 6% fewer materials"),
                  unlock("Advanced Industry", "bp_tier2", "Run advanced blueprints (heavy gear, rigs, Sleeper tech)")],
        "ring3": [big("Factory Floor", {"job_slots": 1}, "+1 manufacturing job at a time"),
                  big("Assembly Lines", {"time_eff": 0.15}, "Jobs finish 15% faster"),
                  unlock("Ship Construction", "bp_ships", "Run ship hull blueprints")],
    },
    "trade": {
        "name": "Trade", "emoji": "📈", "color": [120, 230, 150],
        "blurb": "Buy low, haul, sell high. Earn PP for the value of everything you sell.",
        "root": big("Broker License", {"sales_tax": 0.0}, "Licensed to trade on station markets (4% sales tax)"),
        "small": [perk("Accounting", {"sales_tax": 0.005}, "-0.5% sales tax", "TAX"),
                  perk("Haggling", {"broker": 0.01}, "Buy 1% cheaper", "BUY"),
                  perk("Salesmanship", {"sell_bonus": 0.01}, "Sell for 1% more", "SELL")],
        "ring2": [big("Margin Trading", {"broker": 0.03}, "Buy 3% cheaper"),
                  big("Tax Shelter", {"sales_tax": 0.015}, "-1.5% sales tax"),
                  unlock("Regional Market Scanner", "market_scan", "See prices in every system from any station")],
        "ring3": [big("Bulk Contracts", {"sell_bonus": 0.04}, "Sell for 4% more"),
                  big("Fence Network", {"salvage_bonus": 0.2}, "Salvage and loot sell for 20% more"),
                  unlock("Daytrader", "trade_day", "See where each price is heading over the next 6 hours")],
    },
    "navigation": {
        "name": "Navigation", "emoji": "🧭", "color": [140, 160, 255],
        "blurb": "Get where you're going: faster jumps, less fuel, fewer gate camps. Earn PP for every gate you jump. "
                 "(Ship fitting and combat live on the 🚀 License board.)",
        "root": big("Pilot's License", {"fuel_eff": 0.0}, "Licensed to fly ships through Reach gates"),
        "small": [perk("Fuel Conservation", {"fuel_eff": 0.08}, "-8% jump fuel cost", "FUEL"),
                  perk("Warp Drive Tuning", {"warp_speed": 0.03}, "Gate jumps and warps take 3% less time", "WARP"),
                  perk("Route Awareness", {"camp_dodge": 0.04}, "4% less chance to run into a gate camp", "CAMP")],
        "ring2": [big("Hyperspace Routing", {"warp_speed": 0.08}, "Gate jumps and warps take 8% less time"),
                  big("Gate Discipline", {"camp_dodge": 0.15}, "15% less chance to run into a gate camp"),
                  unlock("Fuel Scoops", "fuel_eff", "Gate jumps cost 25% less fuel", 0.25)],
        "ring3": [big("Interceptor Lines", {"warp_speed": 0.1}, "Gate jumps and warps take 10% less time"),
                  big("Ghost Running", {"camp_dodge": 0.2}, "20% less chance to run into a gate camp"),
                  unlock("Deep Space Logistics", "fuel_eff", "Gate jumps cost another 20% less fuel", 0.2)],
    },
    "hacking": {
        "name": "Hacking", "emoji": "🔐", "color": [120, 230, 220],
        "blurb": "Crack relic and data sites with your analyzer. Earn PP for every core you crack and the loot you pull.",
        "root": big("Data Analyzer Certification", {"hack_hp": 0}, "Licensed to run data analyzers on relic sites"),
        "small": [perk("Virus Hardening", {"hack_hp": 8}, "+8 virus coherence", "COH"),
                  perk("Firewall Analysis", {"firewall_resist": 0.05}, "Firewalls burn 5% less coherence", "FW"),
                  perk("Data Mining", {"hack_loot": 0.05}, "+5% loot from hacking", "LOOT")],
        "ring2": [big("Quiet Intrusion", {"hack_quiet": 0.25}, "Pirates notice your hacking 25% slower"),
                  big("Deep Extraction", {"hack_loot": 0.15}, "+15% loot from hacking"),
                  unlock("Firewall Bypass", "hack_shield", "The first firewall in every hack does no damage")],
        "ring3": [big("Overclocked Virus", {"hack_hp": 30}, "+30 virus coherence"),
                  big("Firewall Mastery", {"firewall_resist": 0.2}, "Firewalls burn 20% less coherence"),
                  unlock("Core Exploit", "hack_core", "Cracked cores spill one extra haul")],
    },
    "exploration": {
        "name": "Exploration", "emoji": "📡", "color": [200, 150, 255],
        "blurb": "Scan down wormholes and work wormhole space. Earn PP for every signature you resolve and wormhole "
                 "you jump.",
        "root": big("Astrometrics Certification", {"scan_strength": 0.0}, "Licensed to launch scanner probes"),
        "small": [perk("Astrometrics", {"scan_strength": 0.08}, "+8% scan strength", "SCAN"),
                  perk("Probe Handling", {"wh_stability": 0.04}, "4% chance to recover each scanner probe", "PRB"),
                  perk("Sleeper Studies", {"sleeper_loot": 0.05}, "+5% loot from fights in wormhole space", "LOOT")],
        "ring2": [big("Deep Space Probing", {"scan_strength": 0.25}, "+25% scan strength"),
                  big("Wormhole Theory", {"wh_stability": 0.2}, "20% chance to recover each scanner probe"),
                  unlock("Signature Analysis", "sig_sure", "A scan always resolves at least one signature if any are there")],
        "ring3": [big("Sleeper Archaeology", {"sleeper_loot": 0.2}, "+20% loot from fights in wormhole space"),
                  big("Pinpoint Scanning", {"scan_strength": 0.3}, "+30% scan strength"),
                  unlock("Wormhole Navigation", "wh_mass", "Fly ships one size class bigger through any wormhole")],
    },
    "salvaging": {
        "name": "Salvaging", "emoji": "🧲", "color": [200, 170, 120],
        "blurb": "Strip what's left after a ship fight. Earn PP for the salvage you recover from fights and wrecks.",
        "root": big("Salvage Operator's Permit", {"salvage_yield": 0.0}, "Licensed to strip wrecks for parts"),
        "small": [perk("Salvage Tackle", {"salvage_yield": 0.05}, "+5% salvage from ship fights", "SALV"),
                  perk("Cargo Pod Bracing", {"wreck_keep": 0.04}, "More of your cargo survives in your wreck (+4%)", "POD"),
                  perk("Field Sorting", {"salvage_yield": 0.03}, "+3% salvage from ship fights", "SORT")],
        "ring2": [big("Wreck Stripping", {"salvage_yield": 0.15}, "+15% salvage from ship fights"),
                  big("Hardened Cargo Pods", {"wreck_keep": 0.15}, "More of your cargo survives in your wreck (+15%)"),
                  unlock("Salvage Drones", "salvage_drones", "Every ship fight you win yields 1-2 Salvaged Parts per enemy")],
        "ring3": [big("Master Salvager", {"salvage_yield": 0.25}, "+25% salvage from ship fights"),
                  unlock("Tag Hunter", "tag_hunter", "Ship fights in low/null-sec: each enemy may drop a Reaver Tag"),
                  unlock("Sleeper Salvage", "sleeper_salvage", "Ship fights in wormhole space: each Sleeper may leave a relic")],
    },
    "research": {
        "name": "Research", "emoji": "🔬", "color": [170, 220, 255],
        "blurb": "Research your blueprints at an industry office so they build cheaper and faster. Earn PP for every "
                 "level you finish.",
        "root": big("Laboratory Access", {"research_speed": 0.0}, "Licensed to research blueprints (1 project at a time)"),
        "small": [perk("Lab Routine", {"research_speed": 0.05}, "Research finishes 5% faster", "TIME"),
                  perk("Grant Writing", {"research_cost": 0.04}, "Research costs 4% less (credits and Data Cores)", "COST"),
                  perk("Lab Discipline", {"research_speed": 0.03}, "Research finishes 3% faster", "LAB")],
        "ring2": [big("Accelerated Trials", {"research_speed": 0.15}, "Research finishes 15% faster"),
                  big("Corporate Sponsors", {"research_cost": 0.15}, "Research costs 15% less"),
                  unlock("Second Laboratory", "research_slots", "+1 research project at a time")],
        "ring3": [unlock("Precision Research", "research_me", "Every research level saves 1% more materials", 0.01),
                  unlock("Advanced Research", "research_cap", "Research blueprints up to 5 more levels", 5),
                  unlock("Third Laboratory", "research_slots", "+1 research project at a time")],
    },
    "diplomacy": {
        "name": "Diplomacy", "emoji": "🤝", "color": [255, 200, 150],
        "blurb": "Work the factions: more standing, fewer enemies, better prices, more sway. Earn PP for standing you gain.",
        "root": big("Diplomatic Credentials", {"standing_gain": 0.0}, "Licensed to speak for yourself in faction space"),
        "small": [perk("Courtesy", {"standing_gain": 0.04}, "+4% standing gained from faction jobs", "GAIN"),
                  perk("Discretion", {"war_tact": 0.05}, "Lose 5% less standing with the faction you work against", "TACT"),
                  perk("Favoured Customer", {"faction_discount": 0.005}, "+0.5% discount at stations of factions that like you", "DISC")],
        "ring2": [big("Silver Tongue", {"standing_gain": 0.15}, "+15% standing gained from faction jobs"),
                  big("Trade Delegation", {"faction_discount": 0.03}, "+3% discount at stations of factions that like you"),
                  unlock("Envoy", "influence_mult", "Your guild jobs shift 50% more influence in a system", 0.5)],
        "ring3": [big("Back Channels", {"war_tact": 0.25}, "Lose 25% less standing with the faction you work against"),
                  big("Honoured Guest", {"standing_gain": 0.2}, "+20% standing gained from faction jobs"),
                  unlock("Ambassador", "standing_req", "Faction perks and faction hulls need 1 less standing", 1)],
    },
}


def build(pid: str, p: dict) -> dict:
    nodes = {}
    root = dict(p["root"], kind="keystone", short=p["name"], region=pid, pos=[50, 50])
    nodes[f"{pid}_root"] = root
    grid = []
    k = 0
    for ring, n in enumerate(RINGS):
        specials = {0: [], 1: p["ring2"], 2: p["ring3"]}[ring]
        # spread the specials around the ring
        spots = {round(i * n / max(1, len(specials))) + ring: s for i, s in enumerate(specials)}
        row = []
        for j in range(n):
            a = math.radians(-90 + (j + 0.5 * (ring % 2)) * 360 / n)
            pos = [round(50 + RADIUS[ring] * math.cos(a), 2), round(50 + RADIUS[ring] * math.sin(a), 2)]
            node = spots.get(j % n) if ring else None
            if node is None:
                node = p["small"][k % len(p["small"])]
                k += 1
            nid = f"{pid}_{ring}{j}"
            nodes[nid] = dict(node, region=pid, pos=pos)
            row.append((a, nid))
        grid.append(row)
    links = set()
    for row in grid:
        for i, (_, nid) in enumerate(row):
            links.add(tuple(sorted((nid, row[(i + 1) % len(row)][1]))))
    for _, nid in grid[0]:
        links.add(tuple(sorted((nid, f"{pid}_root"))))
    for inner, outer in zip(grid, grid[1:]):
        def nearest(a, pool):
            return min(pool, key=lambda p: abs((p[0] - a + math.pi) % (2 * math.pi) - math.pi))[1]
        for a, nid in outer:
            links.add(tuple(sorted((nid, nearest(a, inner)))))
        for a, nid in inner:
            links.add(tuple(sorted((nid, nearest(a, outer)))))
    region = {pid: {"name": p["name"], "emoji": p["emoji"], "color": p["color"], "label_pos": [12, 3]}}
    return {"name": p["name"], "emoji": p["emoji"], "color": p["color"], "blurb": p["blurb"], "start": f"{pid}_root",
            "regions": region, "costs": COSTS, "max_keystones": 1, "nodes": nodes,
            "links": sorted(list(l) for l in links)}


def main():
    out = {pid: build(pid, p) for pid, p in PROFESSIONS.items()}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for pid, b in out.items():
        print(pid, len(b["nodes"]), "nodes", sum(COSTS[n["kind"]] for n in b["nodes"].values()), "PP")


if __name__ == "__main__":
    main()
