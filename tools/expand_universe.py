"""One-off: grows data/universe.json from 8 systems to 22.

Each faction gets a high-sec home cluster (Concord 5 in the west, Compact 4 in the north-east, Covenant 4 in the
south-east). The clusters never touch: between each pair is a low-sec border (two systems), and in the middle a
null-sec core (three systems) that every border also opens onto.

    Concord hi  --  brightwater 0.4 -- hollow_spire 0.2   --  Compact hi
    Compact hi  --  vashti_reach 0.3 -- redline 0.2        --  Covenant hi
    Covenant hi --  morrows_rest 0.3 -- saltmarch 0.4      --  Concord hi
    hollow_spire, redline, saltmarch  --  null core: grave_drift, dead_meridian, obsidian_gulf

The existing 8 systems keep their ids, stations and sites (contracts and corps point at them); their position,
security and gates change. Run once from the project folder:  .venv\\Scripts\\python.exe tools\\expand_universe.py
"""
import json
from pathlib import Path

PATH = Path(__file__).resolve().parent.parent / "data" / "universe.json"

CON = {"concord": 80, "compact": 10, "covenant": 10}
CMP = {"concord": 10, "compact": 80, "covenant": 10}
COV = {"concord": 10, "compact": 10, "covenant": 80}
HI_ENEMIES = ["scrap_drone", "void_mite", "space_pirate", "xeno_stalker", "rogue_ai", "acid_crawler"]
LOW_ENEMIES = ["space_pirate", "war_mech", "void_wraith", "crimson_reaver", "drone_swarm"]
NULL_ENEMIES = ["void_wraith", "crimson_reaver", "hive_warden", "sentinel_drone", "null_specter"]


def st(sid, name, owner, *services):
    return {"id": sid, "name": name, "owner": owner, "services": list(services)}


def site(sid, name, enemies, level, pay):
    return {"id": sid, "name": name, "enemies": enemies, "level": level, "pay": pay}


NEW = {
    # ---------------------------------------------------------------- Concord high-sec (west)
    "halcyon": dict(
        name="Halcyon Prime", sec=1.0, color=[150, 205, 255],
        blurb="The Concord's capital: white towers, polite customs drones and the biggest shipyard in the Reach. "
              "Nothing happens here that the Concord didn't schedule.",
        belts=["veldite"], enemies=HI_ENEMIES[:4], exports=["data_cores", "medical_supplies"],
        imports=["spirits", "pyroxite"], wormholes=0.0, anomalies=0, influence={"concord": 95, "compact": 3, "covenant": 2},
        stations=[st("halcyon_bastion", "Halcyon Bastion", "concord", "merc", "guild", "clone", "outfit", "market",
                     "shipyard", "industry"),
                  st("halcyon_academy", "Concord Flight Academy", "concord", "guild", "market", "clone")],
        sites=[]),
    "verity": dict(
        name="Verity", sec=0.8, color=[170, 220, 240],
        blurb="An archive world. The Concord keeps every record it has ever made here, and the miners who feed its "
              "refineries keep their heads down.",
        belts=["veldite", "scordane"], enemies=HI_ENEMIES, exports=["refined_isogen", "veldite"],
        imports=["consumer_goods", "reactor_coolant"], wormholes=0.05, anomalies=1, influence=dict(CON),
        stations=[st("verity_archive", "Verity Archive", "concord", "guild", "clone", "market", "refinery"),
                  st("verity_dig", "Deepcut Dig Site", None, "merc", "market", "refinery")],
        sites=[site("verity_scavs", "Archive Scavengers", ["space_pirate", "rogue_ai"], 8, 1.2)]),
    # ---------------------------------------------------------------- Compact high-sec (north-east)
    "vashti_prime": dict(
        name="Vashti Prime", sec=1.0, color=[240, 150, 210],
        blurb="The Free Compact's heart: a free port where every flag is welcome and every price is a starting "
              "offer. Its yards build the fastest hulls in the Reach.",
        belts=["scordane"], enemies=HI_ENEMIES[:4], exports=["spirits", "consumer_goods"],
        imports=["data_cores", "tritan"], wormholes=0.0, anomalies=0, influence={"concord": 2, "compact": 95, "covenant": 3},
        stations=[st("vashti_exchange", "Vashti Free Exchange", "compact", "merc", "guild", "clone", "outfit",
                     "market", "shipyard", "industry"),
                  st("rose_court", "The Rose Court", "compact", "guild", "market")],
        sites=[]),
    "rosemark": dict(
        name="Rosemark", sec=0.8, color=[230, 170, 200],
        blurb="Garden habitats and smugglers' warehouses, in roughly equal measure. The Compact calls it a "
              "trade hub; the Concord calls it evidence.",
        belts=["veldite", "scordane"], enemies=HI_ENEMIES, exports=["consumer_goods", "salvaged_parts"],
        imports=["medical_supplies", "refined_isogen"], wormholes=0.05, anomalies=1, influence=dict(CMP),
        stations=[st("rosemark_gardens", "Rosemark Gardens", "compact", "merc", "guild", "clone", "market"),
                  st("rosemark_docks", "Free Docks", None, "market", "refinery")],
        sites=[site("rosemark_raiders", "Raider Ambush Point", ["space_pirate", "xeno_stalker"], 8, 1.2)]),
    "freeholm": dict(
        name="Freeholm", sec=0.7, color=[210, 160, 230],
        blurb="Homestead moons settled by people who wanted nobody's rules. They got the Compact's instead, "
              "which are mostly about tariffs.",
        belts=["scordane", "pyroxite"], enemies=HI_ENEMIES, exports=["pyroxite", "spirits"],
        imports=["reactor_coolant", "data_cores"], wormholes=0.1, anomalies=1, influence=dict(CMP),
        stations=[st("freeholm_hall", "Freeholm Hall", "compact", "merc", "guild", "clone", "outfit", "market",
                     "refinery")],
        sites=[site("freeholm_drones", "Feral Mining Drones", ["scrap_drone", "rogue_ai", "drone_swarm"], 10, 1.25)]),
    "lantern": dict(
        name="Lantern", sec=0.6, color=[255, 200, 140],
        blurb="A beacon station on the Compact's edge, where freight convoys gather before running the border.",
        belts=["veldite", "pyroxite"], enemies=HI_ENEMIES[2:] + ["war_mech"], exports=["reactor_coolant", "tritan"],
        imports=["consumer_goods", "spirits"], wormholes=0.1, anomalies=1, influence={"concord": 15, "compact": 70, "covenant": 15},
        stations=[st("lantern_beacon", "Lantern Beacon", "compact", "merc", "clone", "market", "industry"),
                  st("convoy_yard", "Convoy Yard", None, "guild", "market")],
        sites=[site("lantern_wreckers", "Convoy Wreckers", ["space_pirate", "war_mech"], 11, 1.3)]),
    # ---------------------------------------------------------------- Covenant high-sec (south-east)
    "ashfall": dict(
        name="Ashfall", sec=0.9, color=[255, 140, 90],
        blurb="The Ashen Covenant's sanctum, a world burned black long ago and kept that way on purpose. "
              "Pilgrims come to see the fire; pilots come for the warships.",
        belts=["scordane", "pyroxite"], enemies=HI_ENEMIES[:4], exports=["medical_supplies", "tritan"],
        imports=["data_cores", "consumer_goods"], wormholes=0.0, anomalies=0, influence={"concord": 2, "compact": 3, "covenant": 95},
        stations=[st("ashfall_sanctum", "Ashfall Sanctum", "covenant", "merc", "guild", "outfit", "market",
                     "shipyard", "industry"),
                  st("ash_hospice", "Pilgrims' Hospice", None, "clone", "market")],
        sites=[]),
    "vigil": dict(
        name="Vigil", sec=0.8, color=[255, 170, 120],
        blurb="Watchtower stations line the Covenant's western approach, every one of them pointed at Concord space.",
        belts=["veldite", "scordane"], enemies=HI_ENEMIES, exports=["spirits", "refined_isogen"],
        imports=["reactor_coolant", "salvaged_parts"], wormholes=0.05, anomalies=1, influence=dict(COV),
        stations=[st("vigil_tower", "Vigil Watchtower", "covenant", "merc", "guild", "market"),
                  st("vigil_refuge", "Ember Refuge", None, "clone", "market", "refinery")],
        sites=[site("vigil_heretics", "Heretic Camp", ["space_pirate", "acid_crawler"], 9, 1.2)]),
    "cinderhold": dict(
        name="Cinderhold", sec=0.7, color=[240, 130, 80],
        blurb="Foundry moons that turn ore into Covenant armour plate around the clock. The sky never gets dark.",
        belts=["scordane", "pyroxite", "veldite"], enemies=HI_ENEMIES, exports=["tritan", "refined_isogen"],
        imports=["veldite", "medical_supplies"], wormholes=0.1, anomalies=1, influence=dict(COV),
        stations=[st("cinder_foundry", "Cinder Foundry", "covenant", "guild", "market", "refinery", "industry"),
                  st("cinder_camp", "Slag Camp", None, "merc", "clone", "market")],
        sites=[site("cinder_mechs", "Runaway Foundry Mechs", ["war_mech", "rogue_ai"], 11, 1.3)]),
    # ---------------------------------------------------------------- low-sec borders
    "brightwater": dict(
        name="Brightwater", sec=0.4, color=[140, 220, 230],
        blurb="An ice field on the Concord-Compact border. Both sides patrol it; neither side protects you.",
        belts=["pyroxite", "korvium"], enemies=LOW_ENEMIES, exports=["korvium", "salvaged_parts"],
        imports=["medical_supplies", "spirits"], wormholes=0.25, anomalies=2, influence={"concord": 45, "compact": 45, "covenant": 10},
        stations=[st("brightwater_post", "Brightwater Post", None, "merc", "guild", "clone", "market", "refinery")],
        sites=[site("brightwater_camp", "Border Gate Camp", ["space_pirate", "crimson_reaver"], 13, 1.4)]),
    "redline": dict(
        name="Redline", sec=0.2, color=[255, 110, 110],
        blurb="The front line of the Compact-Covenant war. The wrecks are fresh, the salvage is good and the "
              "life expectancy is not.",
        belts=["korvium", "pyroxite"], enemies=LOW_ENEMIES + ["hive_warden"], exports=["salvaged_parts", "reaver_tags"],
        imports=["medical_supplies", "reactor_coolant"], wormholes=0.35, anomalies=2,
        influence={"concord": 10, "compact": 45, "covenant": 45},
        stations=[st("redline_outpost", "Redline Outpost", None, "merc", "guild", "clone", "market")],
        sites=[site("redline_front", "Abandoned Front Line", ["war_mech", "crimson_reaver", "drone_swarm"], 15, 1.5)]),
    "saltmarch": dict(
        name="Saltmarch", sec=0.4, color=[220, 210, 170],
        blurb="Salt-crusted moons between Concord and Covenant space. The truce here holds only because nobody "
              "can afford to break it.",
        belts=["pyroxite", "korvium"], enemies=LOW_ENEMIES, exports=["pyroxite", "spirits"],
        imports=["data_cores", "consumer_goods"], wormholes=0.25, anomalies=2, influence={"concord": 45, "compact": 10, "covenant": 45},
        stations=[st("saltmarch_truce", "Truce Station", None, "merc", "guild", "clone", "market", "refinery")],
        sites=[site("saltmarch_reavers", "Reaver Hideout", ["crimson_reaver", "space_pirate"], 13, 1.4)]),
    # ---------------------------------------------------------------- null-sec core
    "dead_meridian": dict(
        name="Dead Meridian", sec=0.0, color=[170, 120, 220],
        blurb="A dead star nobody claims for long. Its belts are rich, its signatures are many, and its "
              "graveyard of ships keeps growing.",
        belts=["korvium", "aetherite"], enemies=NULL_ENEMIES, exports=["aetherite", "salvaged_parts"],
        imports=["medical_supplies", "reactor_coolant", "consumer_goods"], wormholes=0.55, anomalies=3,
        influence={"concord": 34, "compact": 33, "covenant": 33},
        stations=[st("meridian_hulk", "The Meridian Hulk", None, "merc", "clone", "market", "refinery")],
        sites=[site("meridian_graveyard", "Ship Graveyard", ["void_wraith", "sentinel_drone"], 17, 1.6)]),
    "obsidian_gulf": dict(
        name="Obsidian Gulf", sec=0.0, color=[130, 100, 200],
        blurb="Black glass asteroids and no law at all. Sleeper drones drift in from somewhere nobody has found.",
        belts=["aetherite", "korvium"], enemies=NULL_ENEMIES, exports=["aetherite", "data_cores"],
        imports=["spirits", "medical_supplies"], wormholes=0.6, anomalies=3, influence={"concord": 30, "compact": 35, "covenant": 35},
        stations=[st("obsidian_den", "Glass Den", None, "merc", "guild", "market")],
        sites=[site("obsidian_sleepers", "Sleeper Drift", ["sentinel_drone", "null_specter"], 19, 1.8)]),
}

LAYOUT = {  # id: (pos, sec, gates); existing ids keep their stations and sites
    "halcyon": ([8, 38], 1.0, ["aurel", "teshra", "verity"]),
    "aurel": ([24, 24], 1.0, ["halcyon", "teshra", "kessra", "brightwater"]),
    "teshra": ([20, 52], 0.9, ["halcyon", "aurel", "kessra", "verity"]),
    "verity": ([8, 70], 0.8, ["halcyon", "teshra", "kessra"]),
    "kessra": ([28, 72], 0.7, ["teshra", "aurel", "verity", "saltmarch"]),
    "brightwater": ([38, 12], 0.4, ["aurel", "hollow_spire"]),
    "hollow_spire": ([54, 12], 0.2, ["brightwater", "rosemark", "grave_drift"]),
    "rosemark": ([70, 8], 0.8, ["hollow_spire", "vashti_prime", "lantern"]),
    "vashti_prime": ([88, 10], 1.0, ["rosemark", "lantern", "freeholm"]),
    "lantern": ([72, 26], 0.6, ["rosemark", "vashti_prime", "freeholm"]),
    "freeholm": ([90, 30], 0.7, ["vashti_prime", "lantern", "vashti_reach"]),
    "vashti_reach": ([92, 50], 0.3, ["freeholm", "redline"]),
    "redline": ([78, 56], 0.2, ["vashti_reach", "cinderhold", "obsidian_gulf"]),
    "cinderhold": ([90, 72], 0.7, ["redline", "pyre", "ashfall"]),
    "pyre": ([72, 74], 0.6, ["cinderhold", "ashfall", "vigil"]),
    "ashfall": ([86, 90], 0.9, ["cinderhold", "pyre", "vigil"]),
    "vigil": ([64, 90], 0.8, ["pyre", "ashfall", "morrows_rest"]),
    "morrows_rest": ([48, 88], 0.3, ["vigil", "saltmarch"]),
    "saltmarch": ([40, 66], 0.4, ["kessra", "morrows_rest", "dead_meridian"]),
    "dead_meridian": ([46, 44], 0.0, ["saltmarch", "grave_drift", "obsidian_gulf"]),
    "grave_drift": ([60, 32], 0.0, ["hollow_spire", "dead_meridian", "obsidian_gulf"]),
    "obsidian_gulf": ([62, 52], 0.0, ["redline", "dead_meridian", "grave_drift"]),
}
INFLUENCE = {  # existing systems: who holds them now that the map has moved
    "pyre": {"concord": 5, "compact": 10, "covenant": 85},
    "morrows_rest": {"concord": 40, "compact": 15, "covenant": 45},
    "vashti_reach": {"concord": 5, "compact": 75, "covenant": 20},
    "kessra": {"concord": 75, "compact": 5, "covenant": 20},
    "hollow_spire": {"concord": 35, "compact": 50, "covenant": 15},
    "grave_drift": {"concord": 33, "compact": 34, "covenant": 33},
}


def main():
    data = json.loads(PATH.read_text(encoding="utf-8"))
    order = ["_doc"] + list(LAYOUT) + [k for k in data if k.startswith("_") and k != "_doc"]
    for sid, body in NEW.items():
        if sid not in data:
            data[sid] = body
    for sid, (pos, sec, gates) in LAYOUT.items():
        s = data[sid]
        s["pos"], s["sec"], s["gates"] = pos, sec, gates
        if sid in INFLUENCE:
            s["influence"] = INFLUENCE[sid]
    for sid, (_, _, gates) in LAYOUT.items():  # gates must go both ways
        for g in gates:
            assert sid in LAYOUT[g][2], f"{sid} -> {g} has no way back"
    out = {k: data[k] for k in order if k in data}
    PATH.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    hi = {f: [k for k, s in out.items() if not k.startswith("_") and s["sec"] >= 0.5 and
              max(s["influence"], key=s["influence"].get) == f] for f in ("concord", "compact", "covenant")}
    print(len(LAYOUT), "systems;", {f: len(v) for f, v in hi.items()}, "high-sec each")


if __name__ == "__main__":
    main()
