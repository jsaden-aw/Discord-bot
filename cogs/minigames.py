"""The hacking and mining mini-game screens: a 4×5 grid of buttons, redrawn on every press.

Also home to the shared "something happened out in space" helpers: what's in the system right now
(signatures and wrecks) and what to do when pirates jump you.
"""
import random
import time

import discord

from cogs.common import NavButton, action, embed_screen, nav_view, show
from game import minigames as G
from game import universe as U
from game.data import COMMODITIES

TEAL = discord.Color.from_rgb(90, 220, 210)
GOLD = discord.Color.from_rgb(255, 200, 110)


def extras(bot, c, now: float | None = None) -> dict:
    """The shared things in your system that U.sites needs: control towers and wrecks."""
    now = now or time.time()
    return {"towers": bot.db.towers(c.location) if U.in_wormhole(c) else [],
            "wrecks": bot.db.wrecks(c.location, now)}


def _hub(bot, user, note):
    from cogs.menu import hub_screen  # imported here to avoid a circular import
    return hub_screen(bot, user, note)


async def resolve(interaction: discord.Interaction, c, note: str | None, screen=None):
    """Save c, start the fight if pirates jumped them (c.ambush), then show screen (default: the hub)."""
    bot = interaction.client
    ambush, c.ambush = c.ambush, None
    bot.db.save(c)
    if ambush:
        note = "\n".join(n for n in (note, await bot.get_cog("BattleCog").ambush(interaction, ambush)) if n)
        screen = None
    await show(interaction, screen or (lambda: _hub(bot, interaction.user, note)))


def _bar(value: float, top: float, width: int = 12) -> str:
    full = max(0, min(width, round(width * value / top))) if top else 0
    return "█" * full + "░" * (width - full)


def game_screen(bot, c, note: str | None = None) -> dict:
    g = c.game
    if not g:
        return _hub(bot, None, note)
    items = []
    if g["type"] == "hack":
        reach = G.hack_clickable(g)
        core = g["cells"].index("core")
        for i in range(G.CELLS):
            row = i // G.COLS
            kind = g["cells"][i]
            if i in g["open"]:
                look = {"start": ("🟢", None, discord.ButtonStyle.secondary),
                        "firewall": ("🧱", None, discord.ButtonStyle.danger),
                        "cache": ("💾", None, discord.ButtonStyle.success),
                        "restore": ("➕", None, discord.ButtonStyle.success),
                        "core": ("💠", None, discord.ButtonStyle.success)}.get(
                    kind, (None, str(G.dist(i, core)), discord.ButtonStyle.secondary))
                emoji, label, style = look
                items.append(NavButton("hk", str(i), emoji=emoji, label=label, style=style, row=row, disabled=True))
            elif i in reach:
                items.append(NavButton("hk", str(i), label="?", style=discord.ButtonStyle.primary, row=row))
            else:
                items.append(NavButton("hk", str(i), label="·", row=row, disabled=True))
        loot = ", ".join(f"{n} {COMMODITIES[k]['name']}" for k, n in g["loot"].items()) or "nothing yet"
        body = [f"🦠 **Coherence** `{_bar(g['hp'], g['max'])}` {max(0, g['hp'])}/{g['max']}",
                f"📡 {U.threat_label(g['threat'])}", f"💾 Recovered: {loot}", "", f"> {g['log']}", "",
                "-# Probe the **?** nodes next to what you've opened. Numbers say how many steps away the core is. "
                "🔥 Firewalls burn coherence, ➕ restores it, 💾 caches pay out, 💠 the core pays big and ends the hack. "
                "In low security, every probe makes pirates likelier: warp off any time to keep your loot."]
        title, color = f"🔐 Hacking · {g['name']}", TEAL
    else:
        for i in range(G.CELLS):
            row = i // G.COLS
            if i in g["mined"]:
                emoji = "💥" if i in g["volatile"] else ["⬛", "🟫", "🟧", "💎"][g["rich"][i]]
                items.append(NavButton("mn", str(i), emoji=emoji, row=row, disabled=True))
            else:
                items.append(NavButton("mn", str(i), emoji="🪨", row=row))
        ore = COMMODITIES[g["ore"]]["name"]
        body = [f"🔋 **Laser cycles left:** {max(0, g['cycles'])} · ⛏️ **{g['got']:,} {ore}** mined · "
                f"{g['unit']} per seam grade",
                f"📦 Hold: {U.cargo_volume(c):,.0f}/{U.cargo_capacity(c):,} m³ · 📡 {U.threat_label(g['threat'])}",
                "", f"> {g['log']}", "",
                "-# Each 🪨 you hit costs a cycle: ⬛ barren, 🟫 thin, 🟧 good, 💎 rich. Ore runs in veins, so dig "
                "around the good rocks. 💥 Gas pockets burn 2 extra cycles; a rock that hisses has one next to it. "
                "In low security, pirates get likelier the longer you stay."]
        title, color = f"⛏️ Mining · {g['name']}", GOLD
    items.append(NavButton("game_end", label="Warp off and keep the haul", emoji="🌌",
                           style=discord.ButtonStyle.success, row=4))
    return embed_screen(title, "\n".join(body), nav_view(*items), note, color)


def _load(bot, uid):
    from cogs.station import load  # imported here to avoid a circular import
    return load(bot, uid)[0]


async def _start(interaction: discord.Interaction, starter):
    bot = interaction.client
    c = _load(bot, interaction.user.id)
    if not c:
        return await show(interaction, lambda: _hub(bot, interaction.user, None))
    now = time.time()
    site = U.here(c, now, **extras(bot, c, now))
    if not site:
        return await show(interaction, lambda: _hub(bot, interaction.user, "❌ Warp to a site first."))
    if c.game and c.game["site"] == c.site:
        return await show(interaction, lambda: game_screen(bot, c))
    from cogs.menu import SQUAD_HOLD, in_squad  # imported here to avoid a circular import
    if in_squad(bot, interaction.user.id):
        return await show(interaction, lambda: _hub(bot, interaction.user, "❌ " + SQUAD_HOLD))
    ok, msg = starter(c, site, now)
    if not ok:
        return await show(interaction, lambda: _hub(bot, interaction.user, "❌ " + msg))
    bot.db.save(c)
    await show(interaction, lambda: game_screen(bot, c))


@action("hack_go")
async def _hack_go(interaction, arg):
    await _start(interaction, lambda c, site, now: G.start_hack(c, site, now, random.Random()))


@action("mine_go")
async def _mine_go(interaction, arg):
    await _start(interaction, lambda c, site, now: G.start_mine(c, site, random.Random()))


@action("afk_go")
async def _afk_go(interaction, arg):
    """Leave the lasers running on their own (slow), then go back to the space screen."""
    bot = interaction.client
    c = _load(bot, interaction.user.id)
    if not c:
        return await show(interaction, lambda: _hub(bot, interaction.user, None))
    now = time.time()
    site = U.here(c, now, **extras(bot, c, now))
    from cogs.menu import SQUAD_HOLD, in_squad  # imported here to avoid a circular import
    if in_squad(bot, interaction.user.id):
        return await show(interaction, lambda: _hub(bot, interaction.user, "❌ " + SQUAD_HOLD))
    ok, msg = G.start_afk(c, site, now, random.Random()) if site else (False, "Warp to an asteroid belt first.")
    if ok:
        bot.db.save(c)
    await show(interaction, lambda: _hub(bot, interaction.user, msg if ok else "❌ " + msg))


@action("afk_stop")
async def _afk_stop(interaction, arg):
    bot = interaction.client
    c = _load(bot, interaction.user.id)
    if not c:
        return await show(interaction, lambda: _hub(bot, interaction.user, None))
    await resolve(interaction, c, U.stop_afk(c, time.time(), random.Random()) or "Your lasers weren't running.")


async def _play(interaction: discord.Interaction, arg: str, kind: str, fn):
    bot = interaction.client
    c = _load(bot, interaction.user.id)
    if not c:
        return await show(interaction, lambda: _hub(bot, interaction.user, None))
    if not c.game or c.game["type"] != kind:
        return await show(interaction, lambda: _hub(bot, interaction.user, "That game is over."))
    over, msg = fn(c, int(arg) if arg.isdigit() else -1, random.Random())
    if over:
        return await resolve(interaction, c, msg)
    bot.db.save(c)
    await show(interaction, lambda: game_screen(bot, c))


@action("hk")
async def _hk(interaction, arg):
    await _play(interaction, arg, "hack", G.hack)


@action("mn")
async def _mn(interaction, arg):
    await _play(interaction, arg, "mine", G.mine)


@action("game")
async def _game(interaction, arg):
    bot = interaction.client
    c = _load(bot, interaction.user.id)
    if not c or not c.game:
        return await show(interaction, lambda: _hub(bot, interaction.user, None))
    await show(interaction, lambda: game_screen(bot, c))


@action("game_end")
async def _game_end(interaction, arg):
    bot = interaction.client
    c = _load(bot, interaction.user.id)
    if not c:
        return await show(interaction, lambda: _hub(bot, interaction.user, None))
    note = G.finish(c).strip() or None
    await resolve(interaction, c, note)


@action("loot")
async def _loot(interaction, arg):
    bot = interaction.client
    c = _load(bot, interaction.user.id)
    if not c:
        return await show(interaction, lambda: _hub(bot, interaction.user, None))
    site = U.here(c, time.time(), **extras(bot, c))
    if not site or site["kind"] != "wreck":
        return await show(interaction, lambda: _hub(bot, interaction.user, "❌ The wreck is gone."))
    ok, msg, left = U.loot_wreck(c, site["wreck"])
    if ok:
        bot.db.set_wreck_items(site["wreck"]["id"], left)
        if not left:
            c.site = None  # nothing left to sit next to
    await resolve(interaction, c, ("" if ok else "❌ ") + msg)
