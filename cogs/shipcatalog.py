"""📖 Ship catalog: every hull in the game, grouped into lines you can grow along, with specs and how to get each one."""
import discord

from cogs.common import NavButton, NavSelect, action, class_color, embed_screen, nav_view, show
from game import universe as U
from game.data import HULLS
from game.shipcatalog import LINES, SIZE, STAT_NAMES, _license, how_to_get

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
             NavButton("web", "ships", label="Open in browser", emoji="🌐", style=discord.ButtonStyle.primary, row=1),
             NavButton("ship_board", label="License board", emoji="🚀", row=1),
             NavButton("hub", label="Back", emoji="⬅️", row=1)]
    return embed_screen("📖 Ship catalog", "\n".join(lines), nav_view(*items), note, class_color(c.class_info))


def _row(c, hull: str) -> str:
    h = HULLS[hull]
    owned = any(s["hull"] == hull for s in c.ships)
    cb = h["combat"]
    return (f"**{h['name']}** · {h['class']}{' · 🛸 you own one' if owned else ''}\n"
            f"  ⚔️ fight level {U.hull_level(hull)} · ❤️ {cb.get('hp', 0):,} HP · 📦 {h['cargo']:,} m³ · "
            f"⛏️ {h['mining']:g} · 📡 scan {h['scan']:g} · 🔧 {h['slots']['high']}/{h['slots']['mid']}/{h['slots']['low']}+{h['slots']['rig']} slots\n"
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
             f"**🔧 Slots:** 🔴 {h['slots']['high']} high · 🔵 {h['slots']['mid']} mid · 🟠 {h['slots']['low']} low · "
             f"🔧 {h['slots']['rig']} rig",
             *([f"**🏳️ Hull bonuses:** {U.FACTION_SHIP_BONUS[h['faction']]['text']}"]
               if h.get("faction") in U.FACTION_SHIP_BONUS else []),
             *([f"**🎖️ Role bonus:** {h['role_text']}"] if h.get("role_text") else []),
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
