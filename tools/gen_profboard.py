"""Builds data/prof_board.json: the 🛠️ Profession board, one board with a slice per profession, paid in PP.

Run from the project folder:  .venv\\Scripts\\python.exe tools\\gen_profboard.py

Like the 🚀 License board: every node is placed here (never by hand), each profession keeps to its own slice and
every branch runs outward. One pool of PP buys nodes anywhere; PP comes only from work somebody hires you for
(guild jobs, relic hunts, distress calls). Doing the work itself (mining, building, trading...) raises that
profession's RANK instead, and the deeper nodes need a rank: you can't buy the best mining nodes without mining.

Each slice: a free certification, three ranked skills (5 ranks at 100-500 PP), big skills and unlocks that need
a profession rank (the node's "rank"). Perk keys are the ones game/universe.py and friends already read.
"""
import json
import math
from pathlib import Path

from gen_shipboard import EDGE, GAP, depth, place, spread, weight  # noqa: F401 - the same layout as the License board

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "prof_board.json"
RANK_COST = [100, 200, 300, 400, 500]
BY_RANK = {2: 400, 3: 600, 4: 800, 5: 1000, 6: 1200, 7: 1500, 8: 2000}  # big skills and unlocks, by rank needed
START_ANGLE = -20
INNER, OUTER = 11.0, 44.0


def R(nid, name, key, per, desc, short, *children):
    """A ranked skill: 5 ranks, each +per to one perk."""
    return {"id": nid, "name": name, "kind": "stat", "cost": RANK_COST[0], "ranks": 5, "rank_cost": RANK_COST,
            "passive": {key: per}, "desc": f"{desc} per rank (5 ranks)", "short": short, "children": list(children)}


def B(nid, name, perks, desc, rank, *children):
    """A big skill: needs this profession's rank."""
    return {"id": nid, "name": name, "kind": "passive", "cost": BY_RANK[rank], "rank": rank, "passive": perks,
            "desc": f"{desc} (needs rank {rank})", "children": list(children)}


def U(nid, name, key, desc, rank, *children, value=1):
    """An unlock: something new you can do. Needs this profession's rank."""
    return {"id": nid, "name": name, "kind": "ability", "cost": BY_RANK[rank], "rank": rank, "passive": {key: value},
            "desc": f"{desc} (needs rank {rank})", "children": list(children)}


PROFESSIONS = {  # id: (name, emoji, colour, certification, its perk key, [branches])
    "mining": ("Mining", "⛏️", [240, 190, 90], "Mining Certification", "mining_yield", [
        R("mn_yield", "Laser Calibration", "mining_yield", 0.05, "+5% mining yield", "YLD",
          B("mn_deep", "Deep Core Mining", {"mining_yield": 0.15}, "+15% mining yield", 3,
            B("mn_hard", "Hardened Lasers", {"mining_yield": 0.2}, "+20% mining yield", 6))),
        R("mn_refine", "Ore Sorting", "refine_yield", 0.03, "+3% refining yield", "REF",
          B("mn_reproc", "Reprocessing Expert", {"refine_yield": 0.1}, "+10% refining yield", 4)),
        R("mn_cycles", "Extended Shifts", "mining_minutes", 10, "+1 laser cycle on every mining run", "CYC"),
        U("mn_korvium", "Korvium Processing", "ore_korvium", "Mine Korvium (low-security belts)", 2,
          U("mn_aetherite", "Aetherite Processing", "ore_aetherite", "Mine Aetherite (the most dangerous belts)", 7)),
        U("mn_gas", "Gas Harvesting", "gas_harvest", "Harvest gas clouds in wormhole space", 4),
    ]),
    "industry": ("Industry", "🏭", [150, 200, 255], "Industrial License", "job_slots", [
        R("in_mat", "Material Efficiency", "material_eff", 0.02, "Jobs use 2% fewer materials", "MAT",
          B("in_lean", "Lean Manufacturing", {"material_eff": 0.06}, "Jobs use 6% fewer materials", 3)),
        R("in_time", "Production Efficiency", "time_eff", 0.05, "Jobs finish 5% faster", "TIME",
          B("in_lines", "Assembly Lines", {"time_eff": 0.15}, "Jobs finish 15% faster", 5)),
        R("in_scrap", "Scrap Recovery", "refine_yield", 0.02, "+2% refining yield", "REF"),
        U("in_slots", "Mass Production", "job_slots", "+1 manufacturing job at a time", 2,
          U("in_floor", "Factory Floor", "job_slots", "+1 more manufacturing job at a time", 5)),
        U("in_adv", "Advanced Industry", "bp_tier2", "Run advanced blueprints (heavy gear, rigs, Sleeper tech)", 3,
          U("in_ships", "Ship Construction", "bp_ships", "Run ship hull blueprints", 6)),
    ]),
    "trade": ("Trade", "📈", [120, 230, 150], "Broker License", "sales_tax", [
        R("tr_tax", "Accounting", "sales_tax", 0.005, "-0.5% sales tax", "TAX",
          B("tr_shelter", "Tax Shelter", {"sales_tax": 0.015}, "-1.5% sales tax", 3)),
        R("tr_haggle", "Haggling", "broker", 0.01, "Buy 1% cheaper", "BUY",
          B("tr_margin", "Margin Trading", {"broker": 0.03}, "Buy 3% cheaper", 3)),
        R("tr_sell", "Salesmanship", "sell_bonus", 0.01, "Sell for 1% more", "SELL",
          B("tr_bulk", "Bulk Contracts", {"sell_bonus": 0.04}, "Sell for 4% more", 5),
          B("tr_fence", "Fence Network", {"salvage_bonus": 0.2}, "Salvage and loot sell for 20% more", 4)),
        U("tr_scan", "Regional Market Scanner", "market_scan", "See prices in every system from any station", 2,
          U("tr_day", "Daytrader", "trade_day", "See where each price is heading over the next 6 hours", 6)),
    ]),
    "navigation": ("Navigation", "🧭", [120, 190, 255], "Pilot's License", "fuel_eff", [
        R("nv_fuel", "Fuel Conservation", "fuel_eff", 0.08, "-8% jump fuel cost", "FUEL",
          U("nv_scoops", "Fuel Scoops", "fuel_eff", "Gate jumps cost 25% less fuel", 2,
            U("nv_deep", "Deep Space Logistics", "fuel_eff", "Gate jumps cost another 20% less fuel", 5, value=0.2),
            value=0.25)),
        R("nv_warp", "Warp Drive Tuning", "warp_speed", 0.03, "Gate jumps and warps take 3% less time", "WARP",
          B("nv_hyper", "Hyperspace Routing", {"warp_speed": 0.08}, "Gate jumps and warps take 8% less time", 3,
            B("nv_inter", "Interceptor Lines", {"warp_speed": 0.1}, "Gate jumps and warps take 10% less time", 6))),
        R("nv_route", "Route Awareness", "camp_dodge", 0.04, "4% less chance to run into a gate camp", "CAMP",
          B("nv_gate", "Gate Discipline", {"camp_dodge": 0.15}, "15% less chance to run into a gate camp", 3,
            B("nv_ghost", "Ghost Running", {"camp_dodge": 0.2}, "20% less chance to run into a gate camp", 6))),
    ]),
    "hacking": ("Hacking", "🔐", [190, 140, 255], "Data Analyzer Certification", "hack_hp", [
        R("hk_hp", "Virus Hardening", "hack_hp", 8, "+8 virus coherence", "HP",
          B("hk_over", "Overclocked Virus", {"hack_hp": 30}, "+30 virus coherence", 5)),
        R("hk_fw", "Firewall Analysis", "firewall_resist", 0.05, "Firewalls burn 5% less coherence", "FW",
          B("hk_fwm", "Firewall Mastery", {"firewall_resist": 0.2}, "Firewalls burn 20% less coherence", 6),
          U("hk_bypass", "Firewall Bypass", "hack_shield", "The first firewall in every hack does no damage", 4)),
        R("hk_loot", "Data Mining", "hack_loot", 0.05, "+5% loot from hacking", "LOOT",
          B("hk_deep", "Deep Extraction", {"hack_loot": 0.15}, "+15% loot from hacking", 3,
            U("hk_core", "Core Exploit", "hack_core", "Cracked cores spill one extra haul", 7))),
        B("hk_quiet", "Quiet Intrusion", {"hack_quiet": 0.25}, "Pirates notice your hacking 25% slower", 3),
    ]),
    "exploration": ("Exploration", "🛰️", [90, 220, 210], "Astrometrics Certification", "scan_strength", [
        R("ex_scan", "Astrometrics", "scan_strength", 0.08, "+8% scan strength", "SCAN",
          B("ex_deep", "Deep Space Probing", {"scan_strength": 0.25}, "+25% scan strength", 3,
            B("ex_pin", "Pinpoint Scanning", {"scan_strength": 0.3}, "+30% scan strength", 6)),
          U("ex_sig", "Signature Analysis", "sig_sure", "A scan always resolves at least one signature if any "
            "are there", 3)),
        R("ex_probe", "Probe Handling", "wh_stability", 0.04, "4% chance to recover each scanner probe", "PRB",
          B("ex_whtheory", "Wormhole Theory", {"wh_stability": 0.2}, "20% chance to recover each scanner probe", 4,
            U("ex_whnav", "Wormhole Navigation", "wh_mass", "Fly ships one size class bigger through any "
              "wormhole", 7))),
        R("ex_sleeper", "Sleeper Studies", "sleeper_loot", 0.05, "+5% loot from fights in wormhole space", "SLP",
          B("ex_arch", "Sleeper Archaeology", {"sleeper_loot": 0.2}, "+20% loot from fights in wormhole space", 5)),
    ]),
    "salvaging": ("Salvaging", "🔧", [200, 170, 130], "Salvage Operator's Permit", "salvage_yield", [
        R("sv_tackle", "Salvage Tackle", "salvage_yield", 0.05, "+5% salvage from ship fights", "SALV",
          B("sv_strip", "Wreck Stripping", {"salvage_yield": 0.15}, "+15% salvage from ship fights", 3,
            B("sv_master", "Master Salvager", {"salvage_yield": 0.25}, "+25% salvage from ship fights", 6))),
        R("sv_sort", "Field Sorting", "salvage_yield", 0.03, "+3% salvage from ship fights", "SORT",
          U("sv_drones", "Salvage Drones", "salvage_drones", "Every ship fight you win yields 1-2 Salvaged Parts "
            "per enemy", 2,
            U("sv_tags", "Tag Hunter", "tag_hunter", "Ship fights in low/null-sec: each enemy may drop a Reaver "
              "Tag", 5,
              U("sv_sleeper", "Sleeper Salvage", "sleeper_salvage", "Ship fights in wormhole space: each Sleeper "
                "may leave a relic", 7)))),
        R("sv_pods", "Cargo Pod Bracing", "wreck_keep", 0.04, "More of your cargo survives in your wreck (+4%)",
          "POD",
          B("sv_hpods", "Hardened Cargo Pods", {"wreck_keep": 0.15}, "More of your cargo survives in your wreck "
            "(+15%)", 4)),
    ]),
    "research": ("Research", "🔬", [170, 150, 255], "Laboratory Access", "research_speed", [
        R("rs_speed", "Lab Routine", "research_speed", 0.05, "Research finishes 5% faster", "SPD",
          B("rs_trials", "Accelerated Trials", {"research_speed": 0.15}, "Research finishes 15% faster", 3)),
        R("rs_cost", "Grant Writing", "research_cost", 0.04, "Research costs 4% less (credits and Data Cores)", "COST",
          B("rs_sponsor", "Corporate Sponsors", {"research_cost": 0.15}, "Research costs 15% less", 4)),
        R("rs_disc", "Lab Discipline", "research_speed", 0.03, "Research finishes 3% faster", "DISC",
          U("rs_me", "Precision Research", "research_me", "Every research level saves 1% more materials", 4,
            value=0.01),
          U("rs_cap", "Advanced Research", "research_cap", "Research blueprints up to 5 more levels", 5, value=5)),
        U("rs_lab2", "Second Laboratory", "research_slots", "+1 research project at a time", 2,
          U("rs_lab3", "Third Laboratory", "research_slots", "+1 more research project at a time", 6)),
    ]),
    "diplomacy": ("Diplomacy", "🤝", [255, 170, 190], "Diplomatic Credentials", "standing_gain", [
        R("dp_court", "Courtesy", "standing_gain", 0.04, "+4% standing gained from faction jobs", "STD",
          B("dp_silver", "Silver Tongue", {"standing_gain": 0.15}, "+15% standing gained from faction jobs", 3,
            B("dp_guest", "Honoured Guest", {"standing_gain": 0.2}, "+20% standing gained from faction jobs", 6))),
        R("dp_disc", "Discretion", "war_tact", 0.05, "Lose 5% less standing with the faction you work against", "TACT",
          B("dp_back", "Back Channels", {"war_tact": 0.25}, "Lose 25% less standing with the faction you work "
            "against", 5)),
        R("dp_fav", "Favoured Customer", "faction_discount", 0.005, "+0.5% discount at stations of factions that "
          "like you", "DSC",
          B("dp_deleg", "Trade Delegation", {"faction_discount": 0.03}, "+3% discount at stations of factions "
            "that like you", 4)),
        U("dp_envoy", "Envoy", "influence_mult", "Your guild jobs shift 50% more influence in a system", 3,
          U("dp_amb", "Ambassador", "standing_req", "Faction perks and faction hulls need 1 less standing", 7),
          value=0.5),
    ]),
}


def build() -> dict:
    nodes = {"prof_root": {"kind": "keystone", "name": "Freelancer", "short": "Work", "region": "mining",
                           "pos": [50, 50], "passive": {}, "cost": 0, "glyph": "PP",
                           "desc": "Every capsuleer starts here, certified in all nine professions."}}
    links, regions, wedges = [], {}, {}
    trees = {}
    for pid, (name, emoji, color, cert, key, branches) in PROFESSIONS.items():
        trees[pid] = {"id": f"{pid}_root", "name": cert, "kind": "passive", "cost": 0, "passive": {key: 0},
                      "desc": f"Licensed to work as a {name.lower()} professional. Everyone holds this.",
                      "children": branches}
    per = 360 / sum(weight(t) for t in trees.values())
    a0 = START_ANGLE
    for pid, (name, emoji, color, *_rest) in PROFESSIONS.items():
        t = trees[pid]
        a1 = a0 + per * weight(t)
        step = (OUTER - INNER) / max(1, depth(t) - 1)
        place(t, pid, "prof_root", 1, a0, a1, nodes, links, step)
        wedges[pid] = (a0, a1)
        a = math.radians((a0 + a1) / 2 - 90)
        edge = 47 / max(abs(math.cos(a)), abs(math.sin(a)))
        regions[pid] = {"name": name, "emoji": emoji, "color": color, "arc": [round(a0, 2), round(a1, 2)],
                        "label_pos": [round(min(86, max(14, 50 + edge * math.cos(a))), 2),
                                      round(min(95, max(5, 50 + edge * math.sin(a))), 2)]}
        a0 = a1
    spread(nodes, wedges)
    free = ["prof_root"] + [f"{pid}_root" for pid in PROFESSIONS]
    return {"name": "Profession Board", "emoji": "🛠️", "color": [150, 220, 160], "start": "prof_root", "free": free,
            "blurb": "Spend PP from guild jobs on any profession. Doing the work raises your rank in it, and the "
                     "deeper nodes need a rank.",
            "legend": {"stat": "Ranked skill", "ability": "Unlock", "passive": "Big skill", "keystone": "Start"},
            "regions": regions, "costs": {"stat": 100, "passive": 600, "ability": 600, "keystone": 0},
            "max_keystones": 1, "nodes": nodes, "links": sorted(list(l) for l in set(links))}


def main():
    board = build()
    OUT.write_text(json.dumps(board, ensure_ascii=False, indent=1), encoding="utf-8")
    full = sum(sum(n.get("rank_cost", [n["cost"]])) for n in board["nodes"].values())
    print(len(board["nodes"]), "nodes,", full, "PP for everything")


if __name__ == "__main__":
    main()
