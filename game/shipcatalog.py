"""The ship catalog's data: every hull grouped into lines you can grow along, license status and how to get each one.
Used by the 📖 Ship catalog screen in Discord and the browser page."""
from . import universe as U
from .data import BLUEPRINTS, FACTIONS, HULLS, PARTS, STATIONS
from .professions import SHIP_TREE, perk

LINES = {  # key: (title, emoji, what the line is for, hulls from small to big)
    "starter": ("Starter ships", "🚀", "Free or cheap all-rounders to get you going.",
                ["skiff", "rustwing", "lancer", "wayfinder"]),
    "mining": ("Mining", "⛏️", "Bigger holds and stronger lasers for asteroid belts.", ["prospector", "bedrock", "maw"]),
    "haul": ("Hauling", "📦", "Move goods between stations: from a van to a freighter.", ["mule", "packhorse", "atlas"]),
    "runner": ("Blockade runners", "🕶️", "Haul through low and null-sec: dodge gate camps, shrug off scramblers.",
               ["ghostline", "bulwark_courier"]),
    "gas": ("Gas harvesting", "☁️", "Skim gas clouds in wormhole space for fuel and structure parts.",
            ["siphon", "mistcaller", "vortex"]),
    "concord": ("Halcyon Concord warships", "🔷", "Concord combat line: frigate up to titan.", []),
    "compact": ("Vashti Free Compact warships", "🌹", "Compact combat line: frigate up to titan.", []),
    "covenant": ("Ashen Covenant warships", "🔥", "Covenant combat line: frigate up to titan.", []),
    "story": ("Story ships", "📖", "Unique ships, one for finishing each story arc: better than their base hull, no "
              "license needed, and for sale at shipyards once you've earned one.", []),
}
for _fac in ("concord", "compact", "covenant"):
    LINES[_fac][3].extend(sorted((k for k, h in HULLS.items() if h.get("faction") == _fac and not h.get("quest")),
                                 key=lambda k: HULLS[k]["size"]))
LINES["story"][3].extend(sorted((k for k, h in HULLS.items() if h.get("quest")), key=lambda k: HULLS[k]["price"]))
SIZE = {1: "frigate", 2: "cruiser-size", 3: "battleship-size", 4: "capital", 5: "supercapital"}


def _license(c, hull: str) -> tuple[bool, str]:
    """(you hold it, its License board node and cost)"""
    h = HULLS[hull]
    if not h.get("license"):
        return True, "no license needed"
    node = next((k for k, n in SHIP_TREE.nodes.items() if n.get("passive", {}).get(h["license"])), None)
    have = bool(perk(c, h["license"]))
    cost = SHIP_TREE.cost(node) if node else 0
    return have, ("✅ licensed" if have else f"🔒 License board: **{SHIP_TREE.nodes[node]['name']}** ({cost:,} LP)"
                  if node else "🔒 license")


def _blueprint(hull: str) -> dict | None:
    return next((dict(b, id=k) for k, b in BLUEPRINTS.items() if isinstance(b, dict)
                 and b.get("makes", [None, None])[:2] == ["hull", hull]), None)


def how_to_get(hull: str) -> str:
    h = HULLS[hull]
    bits = []
    if h.get("quest"):
        from .quests import where_to_start
        return (f"📖 finish the story arc **{h['quest_name']}** to get one free. "
                f"{where_to_start(h['quest'])} to start it.\n"
                f"🛒 after that, **{h['price']:,} Cr** at "
                + (f"{FACTIONS[h['faction']]['name']} shipyards" if h.get("faction") else "any shipyard")
                + " if you lose it")
    if h.get("shipyard") and not h.get("crafted") and h.get("price") is not None:
        if h.get("faction"):
            f = FACTIONS[h["faction"]]
            bits.append(f"🛒 **{h['price']:,} Cr** at {f['name']} shipyards (friends only: +{U.GOOD_STANDING} standing)")
        else:
            bits.append(f"🛒 **{h['price']:,} Cr** at any shipyard")
    elif hull == "skiff":
        bits.append("🧬 free: the clone vats issue one when you have no ship")
    elif hull == "rustwing":
        bits.append("🚀 from Juno's story (finish **Juno's Last Run**)")
    bp = _blueprint(hull)
    if bp:
        where = "at an industry office" + (f" ({FACTIONS[h['faction']]['name']} friends only)" if h.get("faction") else "")
        bits.append(f"🏭 build it: blueprint **{bp['price']:,} Cr** {where}, or found in fights and hacking sites")
    if h.get("crafted"):
        from .exchange import build_cost, value
        bits.append(f"🏪 or buy one from another pilot on the Exchange: materials and fee come to about "
                    f"**{round(build_cost('hull', hull), -3):,.0f} Cr**, and one is worth about **{round(value('ship', hull), -3):,.0f} Cr**")
    if h.get("size", 1) >= 5:
        bits.append("🏰 titans are only built at a Citadel or Fortress with a Manufacturing Array")
    return "\n".join(bits) or "Not sold anywhere."


STAT_NAMES = {"hp": "HP", "str": "Strength", "mag": "Magic", "def": "Defense", "res": "Resistance", "acc": "Accuracy",
              "crit": "Crit", "spd": "Speed", "eva": "Evasion"}


def line_of(hull: str) -> str:
    return next((k for k, v in LINES.items() if hull in v[3]), "starter")


PART_GROUPS = {"high": "🔴 High slot", "mid": "🔵 Mid slot", "low": "🟠 Low slot", "rig": "🔩 Rig", "charge": "💠 Charge"}
PART_TIER = {0: "Civilian", 1: "Tech I", 2: "Tech II", 3: "Tech III", "adv": "Advanced"}


def _part_license(c, pid: str) -> tuple[bool, str]:
    p = PARTS[pid]
    if not p.get("license"):
        return True, "no license needed"
    node = next((k for k, n in SHIP_TREE.nodes.items() if n.get("passive", {}).get(p["license"])), None)
    have = bool(perk(c, p["license"]))
    if have:
        return True, "✅ licensed"
    return False, (f"🔒 License board: {SHIP_TREE.nodes[node]['name']} ({SHIP_TREE.cost(node):,} LP)" if node else "🔒 license")


def _part_blueprint(pid: str) -> dict | None:
    return next((dict(b, id=k) for k, b in BLUEPRINTS.items() if isinstance(b, dict)
                 and b.get("makes", [None, None])[:2] == ["part", pid]), None)


def part_catalog(c) -> list[dict]:
    """Every ship module, rig and charge: what it does, its slot and tier, whether you can fit it and how to get it."""
    shops = sorted(st["name"] for st in STATIONS.values()
                   if {"shipyard", "outfit"} & set(st.get("services", [])))
    out = []
    for pid, p in PARTS.items():
        have, lic = _part_license(c, pid)
        slot = U.part_slot(pid)
        get = []
        if p.get("price") and not p.get("crafted"):
            get.append(f"🛒 {p['price']:,} Cr at any module shop ({len(shops)} stations: {', '.join(shops)})")
        bp = _part_blueprint(pid)
        if bp:
            how = ("invent it from the Tech I blueprint (🧪 Industry)" if bp.get("invented_from")
                   else f"blueprint {bp['price']:,} Cr at an industry office, or found in fights")
            get.append(f"🏭 build it: {how}")
        if p.get("crafted") or not p.get("price"):
            get.append("🏪 or buy one from another pilot on the Exchange")
        out.append({"id": pid, "name": p["name"], "slot": slot, "group": PART_GROUPS.get(slot, slot),
                    "tier": PART_TIER.get(p.get("tier"), str(p.get("tier", ""))), "desc": p.get("desc", ""),
                    "price": p["price"] if p.get("price") and not p.get("crafted") else None,
                    "licensed": have, "license": lic, "get": get or ["Not sold anywhere."]})
    order = list(PART_GROUPS)
    tiers = ["Civilian", "Tech I", "Tech II", "Advanced", "Tech III"]
    out.sort(key=lambda m: (order.index(m["slot"]) if m["slot"] in order else 9,
                            tiers.index(m["tier"]) if m["tier"] in tiers else 9, m["name"]))
    return out


def catalog(c) -> dict:
    """Everything the browser page shows, for this pilot."""
    ships = {}
    for hull, h in HULLS.items():
        have, lic = _license(c, hull)
        sp = U.hull_specs(hull)
        ships[hull] = {"id": hull, "name": h["name"], "class": h["class"], "desc": h.get("desc", ""),
                       "size": h.get("size", 1), "size_name": SIZE.get(h.get("size", 1), "frigate"),
                       "shape": h.get("shape", "frigate"), "color": h.get("color", [180, 180, 200]),
                       "faction": h.get("faction"), "level": U.hull_level(hull),
                       "bonus": U.FACTION_SHIP_BONUS.get(h.get("faction"), {}).get("text", "")
                       + (f" · Role: {h['role_text']}" if h.get("role_text") else ""),
                       "combat": {"Shields": sp["shield"], "Armor": sp["armor"], "Hull": sp["hull"],
                                  "Attack": sp["atk"], "Defense": sp["def"]},
                       "hp": sp["hp"], "power": sp["atk"],
                       "def": sp["def"], "cargo": h["cargo"], "mining": h["mining"],
                       "scan": h["scan"], "slots": h["slots"], "licensed": have, "license": lic.replace("**", ""),
                       "owned": sum(1 for s in c.ships if s["hull"] == hull),
                       "get": how_to_get(hull).replace("**", "").split("\n"), "line": line_of(hull)}
    return {"lines": [{"id": k, "title": v[0], "emoji": v[1], "blurb": v[2], "ships": v[3]} for k, v in LINES.items()],
            "ships": ships, "lp": c.ap, "modules": part_catalog(c)}
