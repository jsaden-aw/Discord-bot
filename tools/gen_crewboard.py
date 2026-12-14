"""Writes data/crew_board.json: the 👥 Crew board. Every crew member has their own ranks on this one shared layout
(game/crew.py). Ten branches around the crew member: five for fighting on foot, five for ship posts. Each branch is
a skill (5 ranks), its advanced skill (5 ranks, dearer) and a capstone. The first skill of each branch keeps the id
the old crew training used, so trained crew keep their ranks. Re-run after editing BRANCHES."""
import json
import math
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "data" / "crew_board.json"
RANK_I = [100, 200, 300, 400, 500]
RANK_II = [300, 600, 900, 1200, 1500]
CAP_COST = 2500

# id: (name, emoji, colour, skill I (name, short, per rank, desc), skill II (...), capstone (name, short, passive, desc))
# On foot, share_* raise the crew member's share of your stats; the rest are flat points. A ship post's ranks are
# counted by game/crew.post_bonus (skill I and II ranks, capstone = 3 ranks), so post nodes carry no passive.
BRANCHES = {
    "vitality": ("Vitality", "❤️", (240, 110, 120),
                 ("Vitality", "HP", {"share_hp": 0.04}, "+4% of your HP per rank"),
                 ("Hardened Body", "HP+", {"share_hp": 0.02}, "+2% of your HP per rank"),
                 ("Iron Constitution", "IRON", {"share_hp": 0.05}, "+5% of your HP")),
    "drills": ("Weapon drills", "⚔️", (255, 150, 90),
               ("Weapon drills", "ATK", {"share_atk": 0.03}, "+3% of your ATK and TECH per rank"),
               ("Live-fire Drills", "ATK+", {"share_atk": 0.015}, "+1.5% of your ATK and TECH per rank"),
               ("Killer Instinct", "KILL", {"share_atk": 0.04, "crit": 4}, "+4% of your ATK and TECH, +4% CRIT")),
    "guard": ("Guard", "🛡️", (150, 170, 210),
              ("Guard training", "DEF", {"share_def": 0.04}, "+4% of your DEF per rank"),
              ("Shield Wall", "DEF+", {"share_def": 0.02}, "+2% of your DEF per rank"),
              ("Bulwark", "BULW", {"share_def": 0.05, "share_hp": 0.02}, "+5% of your DEF, +2% of your HP")),
    "reflexes": ("Reflexes", "💨", (120, 230, 200),
                 ("Reflexes", "EVA", {"spd": 1, "eva": 2}, "+1 SPD and +2% EVA per rank"),
                 ("Footwork", "EVA+", {"eva": 1}, "+1% EVA per rank"),
                 ("Ghost Step", "GHST", {"spd": 1, "eva": 6}, "+1 SPD, +6% EVA")),
    "precision": ("Precision", "🎯", (255, 210, 110),
                  ("Precision", "CRT", {"crit": 2, "acc": 2}, "+2% CRIT and ACC per rank"),
                  ("Marksmanship", "CRT+", {"crit": 1, "acc": 1}, "+1% CRIT and ACC per rank"),
                  ("Deadeye", "DEAD", {"crit": 5, "acc": 5}, "+5% CRIT and ACC")),
    "post_gunner": ("Gunner", "🔫", (255, 120, 80),
                    ("Gunner", "GUN", {}, "Gunner post: +2% weapon damage, +1% ACC per rank"),
                    ("Fire Control", "GUN+", {}, "Gunner post: another rank's worth per rank"),
                    ("Master Gunner", "MGUN", {}, "Gunner post: worth 3 more ranks")),
    "post_engineer": ("Engineer", "🔧", (110, 190, 255),
                      ("Engineer", "ENG", {}, "Engineer post: +2% armor and shields, +3 capacitor per rank"),
                      ("Damage Control", "ENG+", {}, "Engineer post: another rank's worth per rank"),
                      ("Chief Engineer", "CENG", {}, "Engineer post: worth 3 more ranks")),
    "post_pilot": ("Pilot", "🧭", (190, 140, 255),
                   ("Pilot", "PIL", {}, "Pilot post: +1% ship EVA, +2% to slip gate camps and warp speed per rank"),
                   ("Evasive Flying", "PIL+", {}, "Pilot post: another rank's worth per rank"),
                   ("Ace Pilot", "ACE", {}, "Pilot post: worth 3 more ranks")),
    "post_scanner": ("Scanner", "📡", (90, 220, 240),
                     ("Scanner", "SCN", {}, "Scanner post: +3% scan strength per rank"),
                     ("Deep Scanning", "SCN+", {}, "Scanner post: another rank's worth per rank"),
                     ("Signal Savant", "SAV", {}, "Scanner post: worth 3 more ranks")),
    "post_quartermaster": ("Quartermaster", "⛏️", (220, 200, 120),
                           ("Quartermaster", "QM", {}, "Quartermaster post: +3% mining yield and cargo per rank"),
                           ("Logistics", "QM+", {}, "Quartermaster post: another rank's worth per rank"),
                           ("Master of Stores", "MSTR", {}, "Quartermaster post: worth 3 more ranks")),
}
RADII = (15, 27, 39)


def build() -> dict:
    nodes = {"crew_root": {"kind": "keystone", "name": "Crew member", "short": "Crew", "region": "vitality",
                           "pos": [50, 50], "passive": {}, "cost": 0, "glyph": "C",
                           "desc": "Where every crew member starts. Train outward along any branch."}}
    links, regions = [], {}
    step = 360 / len(BRANCHES)
    for i, (bid, (name, emoji, color, one, two, cap)) in enumerate(BRANCHES.items()):
        a0, a1 = -90 + i * step - step / 2, -90 + i * step + step / 2
        mid = math.radians(i * step - 90)
        lx, ly = 50 + 46 * math.cos(mid), 50 + 46 * math.sin(mid)
        regions[bid] = {"name": name, "emoji": emoji, "color": list(color), "arc": [a0 + 90, a1 + 90],
                        "label_pos": [round(lx, 2), round(ly, 2)], "foot": not bid.startswith("post_")}
        prev = "crew_root"
        for (nid, (nname, short, passive, desc), kind, ranks, cost), r in zip(
                ((bid, one, "stat", 5, RANK_I), (f"{bid}_2", two, "stat", 5, RANK_II), (f"{bid}_cap", cap, "passive", 1, [CAP_COST])),
                RADII):
            nodes[nid] = {"name": nname, "kind": kind, "short": short, "region": bid, "parent": prev,
                          "passive": passive, "desc": desc + (f" ({ranks} ranks)" if ranks > 1 else ""),
                          "ranks": ranks, "rank_cost": cost, "cost": cost[0],
                          "pos": [round(50 + r * math.cos(mid), 2), round(50 + r * math.sin(mid), 2)]}
            links.append([prev, nid])
            prev = nid
    return {"name": "Crew Board", "emoji": "👥", "color": [140, 210, 255], "start": "crew_root", "free": ["crew_root"],
            "blurb": "Spend crew XP to train a crew member: fighting on foot (top right) and ship posts (bottom left).",
            "legend": {"stat": "Skill (5 ranks)", "passive": "Capstone", "keystone": "Start"},
            "regions": regions, "costs": {"stat": 100, "passive": CAP_COST, "ability": 0, "keystone": 0},
            "max_keystones": 1, "nodes": nodes, "links": links}


def main() -> None:
    board = build()
    OUT.write_text(json.dumps(board, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(board['nodes'])} nodes")


if __name__ == "__main__":
    main()
