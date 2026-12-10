"""❔ Unknown signatures: the screen for one event and its choices (rules in game/unknown.py)."""

from __future__ import annotations

import random
import time

import discord

from cogs.common import NavButton, action, embed_screen, nav_view, show
from game import unknown as UK

COLOR = discord.Color.from_rgb(150, 120, 230)


def _hub(bot, user, note):
    from cogs.menu import hub_screen  # imported here to avoid a circular import
    return hub_screen(bot, user, note)


def event_screen(c, sig_id: str, note: str | None = None) -> dict | None:
    s = UK.find_here(c, sig_id, time.time())
    if not s or c.site != f"unk:{sig_id}":
        return None
    title, tier, _, scene, choices = UK.EVENTS[s["event"]]
    band = {"high": "high-sec", "low": "low-sec", "null": "null-sec", "wh": "wormhole space"}[s["band"]]
    lines = [f"*{scene}*", "",
             f"-# A {UK.TIERS[tier]['label']} signature in {band}. You get one choice, and the signature is gone "
             f"after it. Fights here are ship fights; hazards can hurt your hull but never destroy it. Choices marked "
             f"with a profession get better as you rank it up."]
    items = [NavButton("unk_do", f"{sig_id}.{key}", label=label, emoji=emoji,
                       style=discord.ButtonStyle.primary if i == 0 else discord.ButtonStyle.secondary, row=0)
             for i, (key, label, emoji) in enumerate(choices)]
    items.append(NavButton("hub", label="Back off for now", emoji="⬅️", row=1))
    return embed_screen(title, "\n".join(lines), nav_view(*items), note, COLOR)


async def _load(interaction):
    from cogs.station import load  # imported here to avoid a circular import
    c, _ = load(interaction.client, interaction.user.id)
    return c


@action("unk")
async def _unk(interaction, arg):
    bot = interaction.client
    c = await _load(interaction)
    screen = event_screen(c, arg) if c else None
    if not screen:
        return await show(interaction, lambda: _hub(bot, interaction.user, "❌ That signature has faded."))
    await show(interaction, lambda: screen)


@action("unk_do")
async def _unk_do(interaction, arg):
    from cogs.minigames import resolve  # imported here to avoid a circular import
    bot = interaction.client
    c = await _load(interaction)
    if not c:
        return await show(interaction, lambda: _hub(bot, interaction.user, None))
    sig_id, _, choice = arg.rpartition(".")
    ok, lines = UK.play(c, sig_id, choice, time.time(), random.Random())
    if not ok:
        screen = event_screen(c, sig_id, "\n".join(lines))
        return await show(interaction, lambda: screen or _hub(bot, interaction.user, "\n".join(lines)))
    await resolve(interaction, c, "\n".join(lines))  # saves, and starts the fight if one is waiting
