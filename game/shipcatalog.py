"""The ship catalog's data: every hull grouped into lines you can grow along, license status and how to get each one.
Used by the 📖 Ship catalog screen in Discord and the browser page."""
from . import universe as U
from .data import BLUEPRINTS, FACTIONS, HULLS
from .professions import SHIP_TREE, perk

LINES = {  # key: (title, emoji, what the line is for, hulls from small to big)
    "starter": ("Starter ships", "🚀", "Free or cheap all-rounders to get you going.",
                ["skiff", "rustwing", "lancer", "wayfinder"]),
    "mining": ("Mining", "⛏️", "Bigger holds and stronger lasers for asteroid belts.", ["prospector", "bedrock", "maw"]),
    "haul": ("Hauling", "📦", "Move goods between stations: from a van to a freighter.", ["mule", "packhorse", "atlas"]),
    "gas": ("Gas harvesting", "☁️", "Skim gas clouds in wormhole space for fuel and structure parts.",
            ["siphon", "mistcaller", "vortex"]),
    "concord": ("Halcyon Concord warships", "🔷", "Concord combat line: frigate up to titan.", []),
    "compact": ("Vashti Free Compact warships", "🌹", "Compact combat line: frigate up to titan.", []),
    "covenant": ("Ashen Covenant warships", "🔥", "Covenant combat line: frigate up to titan.", []),
}
for _fac in ("concord", "compact", "covenant"):
    LINES[_fac][3].extend(sorted((k for k, h in HULLS.items() if h.get("faction") == _fac), key=lambda k: HULLS[k]["size"]))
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
        bits.append("🏪 or buy one from another pilot on the Exchange")
    if h.get("size", 1) >= 5:
        bits.append("🏰 titans are only built at a Citadel or Fortress with a Manufacturing Array")
    return "\n".join(bits) or "Not sold anywhere."


STAT_NAMES = {"hp": "HP", "str": "Strength", "mag": "Magic", "def": "Defense", "res": "Resistance", "acc": "Accuracy",
              "crit": "Crit", "spd": "Speed", "eva": "Evasion"}


def line_of(hull: str) -> str:
    return next((k for k, v in LINES.items() if hull in v[3]), "starter")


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
            "ships": ships, "lp": c.ap}
