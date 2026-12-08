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


def unlock(name, key, desc):
    return {"kind": "ability", "name": name, "passive": {key: 1}, "desc": desc}


PROFESSIONS = {
    "mining": {
        "name": "Mining", "emoji": "⛏️", "color": [240, 190, 90],
        "blurb": "Strip ore out of asteroid belts. Gain XP for every unit you bring back.",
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
        "blurb": "Run blueprints in station factories. Gain XP for every job you finish.",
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
        "blurb": "Buy low, haul, sell high. Gain XP for the value of everything you sell.",
        "root": big("Broker License", {"sales_tax": 0.0}, "Licensed to trade on station markets (5% sales tax)"),
        "small": [perk("Accounting", {"sales_tax": 0.005}, "-0.5% sales tax", "TAX"),
                  perk("Haggling", {"broker": 0.01}, "Buy 1% cheaper", "BUY"),
                  perk("Salesmanship", {"sell_bonus": 0.01}, "Sell for 1% more", "SELL")],
        "ring2": [big("Margin Trading", {"broker": 0.03}, "Buy 3% cheaper"),
                  big("Tax Shelter", {"sales_tax": 0.015}, "-1.5% sales tax"),
                  unlock("Regional Market Scanner", "market_scan", "See prices in every system from any station")],
        "ring3": [big("Bulk Contracts", {"sell_bonus": 0.04}, "Sell for 4% more"),
                  big("Fence Network", {"salvage_bonus": 0.2}, "Salvage and loot sell for 20% more"),
                  unlock("Daytrader", "trade_day", "See tomorrow's price trend arrows on the market")],
    },
    "navigation": {
        "name": "Navigation", "emoji": "🧭", "color": [140, 160, 255],
        "blurb": "Fly further, scan deeper, fight better from the bridge. Gain XP for jumps and scans.",
        "root": big("Pilot's License", {"fuel_eff": 0.0}, "Licensed to fly ships through Reach gates"),
        "small": [perk("Fuel Conservation", {"fuel_eff": 0.1}, "-10% jump fuel cost", "FUEL"),
                  perk("Astrometrics", {"scan_strength": 0.1}, "+10% scan strength", "SCAN"),
                  perk("Fire Support Drills", {"ship_combat": 0.05}, "+5% to your ship's combat bonuses", "FIRE")],
        "ring2": [big("Wormhole Theory", {"wh_stability": 0.25}, "25% chance to recover each scanner probe"),
                  big("Gunnery Officer", {"ship_combat": 0.15}, "+15% to your ship's combat bonuses"),
                  unlock("Advanced Fitting", "extra_upgrade", "+1 upgrade slot on every ship")],
        "ring3": [big("Deep Space Probing", {"scan_strength": 0.3}, "+30% scan strength"),
                  big("Combat Helm", {"ship_combat": 0.2}, "+20% to your ship's combat bonuses"),
                  unlock("Rigging", "extra_rig", "+1 rig slot on every ship")],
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
