"""🤖 The AFK screen in Discord: the daily check-in, ship sorties, and selling goods stored at other stations."""
import time

import discord

from cogs.common import NavButton, NavSelect, action, embed_screen, nav_view
from cogs.station import act, with_char
from game import daily as D
from game import sorties as SO
from game import universe as U
from game.data import COMMODITIES, STATIONS

COLOR = 0x7DD3FC


def has_news(c, now: float) -> bool:
    """Something to collect: the daily bonus, finished industry jobs, or a sortie that's back."""
    return (not D.claimed_today(c, now) or any(j["done_at"] <= now for j in c.jobs)
            or bool(SO.current(c) and SO.ready(c, now)))


def auto_screen(c, note: str | None = None, kind: str | None = None) -> dict:
    now = time.time()
    items: list[discord.ui.Item] = []
    body = ["Everything here runs while you're away. Doing it yourself (fighting, mining, scanning, flying goods to "
            "market) pays more; this is the easy way.", ""]
    # 🗓️ daily
    if D.claimed_today(c, now):
        body.append(f"🗓️ **Daily:** claimed (🔥 {D.streak(c, now)}-day streak). Next after 00:00 UTC.")
    else:
        cr, sp = D.bonus(c, now)
        body.append(f"🗓️ **Daily:** **{cr:,} Cr** and **{sp:,} SP** waiting (streak day {D.streak(c, now)}).")
    jobs = sum(1 for j in c.jobs if j["done_at"] <= now)
    if jobs:
        body.append(f"🏭 **{jobs}** industry job{'s' if jobs != 1 else ''} finished.")
    items.append(NavButton("daily", label="Collect everything", emoji="🗓️", row=0,
                           style=discord.ButtonStyle.success if has_news(c, now) else discord.ButtonStyle.secondary))
    # 🤖 sorties
    body.append("")
    s = SO.current(c)
    if s:
        body.append(f"🤖 **Sortie:** {SO.status(c, now)}")
        if SO.ready(c, now):
            items.append(NavButton("sortie_get", label="Collect sortie", emoji="🤖", row=0,
                                   style=discord.ButtonStyle.success, disabled=c.docked != s["station"]))
        else:
            items.append(NavButton("sortie_recall", label="Recall early", emoji="📡", row=0))
            body.append("-# Recalling pays the whole hours it has finished.")
    elif not c.docked or not U.active_ship(c):
        body.append("🤖 **Sorties:** dock with a ship to send it out on its own (patrol, mining, salvage, survey or hauling freight).")
    else:
        body.append(f"🤖 **Send your {U.active_ship(c)['name']} out** (you stay docked here until it's back):")
        body += [SO.describe(c, k) for k in SO.KINDS]
        opts = [discord.SelectOption(label=f"{SO.KINDS[k]['name']}: {SO.KINDS[k]['what']}"[:100], value=k,
                                     emoji=SO.KINDS[k]["emoji"], default=k == kind) for k in SO.KINDS]
        items.append(NavSelect("sortie_pick", opts, placeholder="Pick a sortie…", row=1))
        if kind:
            for h in SO.HOURS:
                items.append(NavButton("sortie_go", f"{kind}-{h}", label=f"{h} hour{'s' if h > 1 else ''}",
                                       emoji=SO.KINDS[kind]["emoji"], row=2, style=discord.ButtonStyle.primary))
    # 📡 remote selling
    far = U.remote_goods(c)
    if far:
        body += ["", f"📡 **Sell goods stored elsewhere** without flying there ({U.REMOTE_FEE:.0%} remote broker fee):"]
        items.append(NavSelect("rsell", [discord.SelectOption(
            label=f"Sell all: {COMMODITIES[i]['name']}"[:100], value=f"{st}.{i}", emoji="📦",
            description=f"{n:,} at {STATIONS[st]['name']}"[:100]) for st, i, n in sorted(far, key=lambda x: -x[2])][:25],
            placeholder="Sell goods stored at another station…", row=3))
    items.append(NavButton("hub", label="Back", emoji="⬅️", row=4))
    return embed_screen("🤖 AFK & daily", "\n".join(body)[:4000], nav_view(*items), note, COLOR)


@action("auto")
async def _auto(interaction, arg):
    await with_char(interaction, lambda c, n: auto_screen(c, n))


@action("daily")
async def _daily(interaction, arg):
    await act(interaction, lambda c: D.checkin(c, time.time()), lambda c, n: auto_screen(c, n))


@action("sortie_pick")
async def _sortie_pick(interaction, arg):
    await with_char(interaction, lambda c, n: auto_screen(c, n, arg if arg in SO.KINDS else None))


@action("sortie_go")
async def _sortie_go(interaction, arg):
    kind, _, h = arg.partition("-")
    await act(interaction, lambda c: SO.send(c, kind, int(h) if h.isdigit() else 0, time.time()),
              lambda c, n: auto_screen(c, n))


@action("sortie_get")
async def _sortie_get(interaction, arg):
    await act(interaction, lambda c: SO.collect(c, time.time()), lambda c, n: auto_screen(c, n))


@action("sortie_recall")
async def _sortie_recall(interaction, arg):
    await act(interaction, lambda c: SO.collect(c, time.time(), recall=True), lambda c, n: auto_screen(c, n))


@action("rsell")
async def _rsell(interaction, arg):
    st, _, item = arg.partition(".")
    bot = interaction.client
    await act(interaction, lambda c: U.sell_remote(c, st, item, 10 ** 9, time.time(), bot.db.book),
              lambda c, n: auto_screen(c, n))
