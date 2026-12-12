"""🏴‍☠️ Piracy contacts: the screen for a hauler or mining crew you've warped to (rules in game/piracy.py)."""

from __future__ import annotations

import random
import time

import discord

from cogs.common import NavButton, action, embed_screen, nav_view, show
from game import piracy as PIR

COLOR = discord.Color.from_rgb(200, 140, 60)
STYLES = {"help": discord.ButtonStyle.success, "shake": discord.ButtonStyle.primary,
          "rob": discord.ButtonStyle.danger, "ignore": discord.ButtonStyle.secondary}


def _hub(bot, user, note):
    from cogs.menu import hub_screen  # imported here to avoid a circular import
    return hub_screen(bot, user, note)


def contact_screen(c, cid: str, note: str | None = None) -> dict | None:
    x = PIR.find_here(c, cid, time.time())
    if not x or c.site != f"pir:{cid}":
        return None
    title, scene = PIR.SCENES[x["kind"]]
    if x["band"] == "high":
        law = ("🚔 **High-sec:** shaking them down or robbing them is a crime here. You'll lose standing with "
               "whoever holds the system, and the police may come for you.")
    else:
        law = "🏴‍☠️ **No police out here.** Nobody will stop you, except maybe a friend of theirs."
    lines = [f"**{x['name']}**", f"*{scene}*", "", law, "",
             "-# You get one choice, then they're gone. Fights here are ship fights."]
    items = [NavButton("pir_do", f"{cid}.{key}", label=label, emoji=emoji, style=STYLES[key], row=0)
             for key, (label, emoji) in PIR.CHOICES.items()]
    items.append(NavButton("hub", label="Back off for now", emoji="⬅️", row=1))
    return embed_screen(title, "\n".join(lines), nav_view(*items), note, COLOR)


async def _load(interaction):
    from cogs.station import load  # imported here to avoid a circular import
    c, _ = load(interaction.client, interaction.user.id)
    return c


@action("pir")
async def _pir(interaction, arg):
    bot = interaction.client
    c = await _load(interaction)
    screen = contact_screen(c, arg) if c else None
    if not screen:
        return await show(interaction, lambda: _hub(bot, interaction.user, "❌ They've moved on."))
    await show(interaction, lambda: screen)


@action("pir_do")
async def _pir_do(interaction, arg):
    from cogs.minigames import resolve  # imported here to avoid a circular import
    bot = interaction.client
    c = await _load(interaction)
    if not c:
        return await show(interaction, lambda: _hub(bot, interaction.user, None))
    cid, _, choice = arg.rpartition(".")
    ok, lines = PIR.play(c, cid, choice, time.time(), random.Random())
    if not ok:
        screen = contact_screen(c, cid, "\n".join(lines))
        return await show(interaction, lambda: screen or _hub(bot, interaction.user, "\n".join(lines)))
    await resolve(interaction, c, "\n".join(x for x in lines if x))  # saves, and starts the fight if one is waiting
