"""📖 Ship catalog: every hull in the game, grouped into lines you can grow along, with specs and how to get each one."""
import discord

from cogs.common import NavButton, NavSelect, action, class_color, embed_screen, nav_view, show
from game import universe as U
from game.data import BLUEPRINTS, FACTIONS, HULLS
from game.professions import SHIP_TREE, perk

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


def catalog_screen(c, note: str | None = None) -> dict:
    lines = ["Every ship in the game, in the lines you can grow along. Pick a line to compare its ships, then a ship "
             "for its full specs. 🔒 ships need their node on the 🚀 License board first.", ""]
    for key, (title, emoji, blurb, hulls) in LINES.items():
        chain = " → ".join(f"{'✅' if _license(c, x)[0] else '🔒'} {HULLS[x]['name']}" for x in hulls)
        lines.append(f"{emoji} **{title}**: {blurb}\n  {chain}")
    items = [NavSelect("ships_line", [discord.SelectOption(label=title, value=key, emoji=emoji,
                                                             description=blurb[:100])
                                      for key, (title, emoji, blurb, _) in LINES.items()],
                       placeholder="Pick a line…", row=0),
             NavButton("ship_board", label="License board", emoji="🚀", row=1),
             NavButton("hub", label="Back", emoji="⬅️", row=1)]
    return embed_screen("📖 Ship catalog", "\n".join(lines), nav_view(*items), note, class_color(c.class_info))


def _row(c, hull: str) -> str:
    h = HULLS[hull]
    owned = any(s["hull"] == hull for s in c.ships)
    cb = h["combat"]
    return (f"**{h['name']}** · {h['class']}{' · 🛸 you own one' if owned else ''}\n"
            f"  ⚔️ fight level {U.hull_level(hull)} · ❤️ {cb.get('hp', 0):,} HP · 📦 {h['cargo']:,} m³ · "
            f"⛏️ {h['mining']:g} · 📡 scan {h['scan']:g} · 🔧 {h['slots']['upgrade']}+{h['slots']['rig']} slots\n"
            f"  {_license(c, hull)[1]}")


def line_screen(c, key: str, note: str | None = None) -> dict:
    title, emoji, blurb, hulls = LINES.get(key, LINES["starter"])
    lines = [blurb, ""] + [_row(c, x) for x in hulls]
    items = [NavSelect("ship_info", [discord.SelectOption(label=HULLS[x]["name"], value=x, emoji="🔍",
                                                           description=HULLS[x]["class"][:100]) for x in hulls],
                       placeholder="Full specs for…", row=0),
             NavButton("ships", label="All lines", emoji="📖", row=1),
             NavButton("hub", label="Back", emoji="⬅️", row=1)]
    return embed_screen(f"{emoji} {title}", "\n".join(lines), nav_view(*items), note, class_color(c.class_info))


STAT_NAMES = {"hp": "HP", "str": "Strength", "mag": "Magic", "def": "Defense", "res": "Resistance", "acc": "Accuracy",
              "crit": "Crit", "spd": "Speed", "eva": "Evasion"}


def ship_screen(c, hull: str, note: str | None = None) -> dict:
    h = HULLS[hull]
    line = next((k for k, v in LINES.items() if hull in v[3]), "starter")
    cb = h["combat"]
    stats = " · ".join(f"{STAT_NAMES.get(k, k)} {v:,}" for k, v in cb.items())
    lines = [f"*{h['desc']}*", "",
             f"**Class:** {h['class']} ({SIZE.get(h.get('size', 1), 'frigate')})",
             f"**⚔️ Fight level:** {U.hull_level(hull)} (space fights are at least this tough)",
             f"**Combat:** {stats}",
             f"**📦 Cargo:** {h['cargo']:,} m³ · **⛏️ Mining:** {h['mining']:g} · **📡 Scan strength:** {h['scan']:g}",
             f"**🔧 Slots:** {h['slots']['upgrade']} upgrade, {h['slots']['rig']} rig",
             f"**🚀 License:** {_license(c, hull)[1]}",
             "", "**How to get one**", how_to_get(hull)]
    if any(s["hull"] == hull for s in c.ships):
        lines += ["", "🛸 You own one: see 🛸 **Hangar**."]
    items = [NavButton("ships_line", line, label=f"Back to {LINES[line][0]}", emoji=LINES[line][1]),
             NavButton("ships", label="All lines", emoji="📖"),
             NavButton("hub", label="Close", emoji="⬅️")]
    return embed_screen(f"🔍 {h['name']}", "\n".join(lines), nav_view(*items), note, class_color(c.class_info))


async def _with_char(interaction, build):
    from cogs.station import with_char  # imported here to avoid a circular import
    await with_char(interaction, build)


@action("ships")
async def _ships(interaction, arg):
    await _with_char(interaction, catalog_screen)


@action("ships_line")
async def _ships_line(interaction, arg):
    await _with_char(interaction, lambda c, n: line_screen(c, arg, n))


@action("ship_info")
async def _ship_info(interaction, arg):
    if arg not in HULLS:
        return await _with_char(interaction, catalog_screen)
    await _with_char(interaction, lambda c, n: ship_screen(c, arg, n))
