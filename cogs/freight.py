"""🚚 The Freight board in Discord: take hauling contracts, fly them over, get paid when you dock."""
import time

import discord

from cogs.common import NavButton, NavSelect, action, embed_screen, nav_view
from cogs.station import act, with_char
from game import freight as F
from game import universe as U
from game.data import STATIONS

COLOR = 0x93C5FD


def freight_screen(c, note: str | None = None) -> dict:
    now = time.time()
    mine = F.active(c)
    lines = ["Haul sealed containers to another station and get paid when you dock there. Nothing to buy: you put up "
             "collateral (refunded on delivery) and beat the deadline. Bigger loads pay more per trip; routes through "
             "low-sec pay ×2, null-sec ×3, but lose the ship and the freight (and collateral) go with it.", ""]
    items: list[discord.ui.Item] = []
    if mine:
        lines.append(f"**Your contracts ({len(mine)}/{F.MAX_ACTIVE})**")
        lines += [f"{F.line(j)} · due <t:{int(j['expires'])}:R>" for j in mine]
        items.append(NavSelect("freight_fly", [discord.SelectOption(
            label=f"Fly to {STATIONS[j['to']]['name']}"[:100], value=f"st:{j['to']}", emoji="🚀",
            description=f"{j['vol']:,} m³ · pays {j['pay']:,} Cr on arrival"[:100])
            for j in mine if j["to"] != c.docked][:25] or [discord.SelectOption(label="You're there", value="none")],
            placeholder="🚀 Autopilot to a delivery…", row=0))
        items.append(NavSelect("freight_drop", [discord.SelectOption(
            label=f"Drop: {j['name']} to {STATIONS[j['to']]['name']}"[:100], value=j["id"], emoji="✖️",
            description=f"You lose the {j['collateral']:,} Cr collateral"[:100]) for j in mine][:25],
            placeholder="Give up a contract…", row=2))
        lines.append("")
    if not c.docked:
        lines.append("Dock at a station with a market to see its Freight board.")
    else:
        board = [j for j in F.offers(c.docked, now) if not F.taken(c, j["id"])]
        nxt = (F.board_slot(now) + 1) * F.BOARD_HOURS * 3600
        lines.append(f"**Freight board at {STATIONS[c.docked]['name']}** (new contracts <t:{int(nxt)}:R>)")
        if not board:
            lines.append("Nothing left on the board here.")
        lines += [F.line(j, c) for j in board]
        if board and len(mine) < F.MAX_ACTIVE:
            items.append(NavSelect("freight_take", [discord.SelectOption(
                label=f"{j['name']}: {j['vol']:,} m³ to {STATIONS[j['to']]['name']}"[:100], value=j["id"], emoji=j["emoji"],
                description=f"Pays {j['pay']:,} Cr · {j['jumps']} jumps · collateral {j['collateral']:,}"[:100])
                for j in board][:25], placeholder="Take a contract…", row=1))
        lines.append(f"\n-# Your hold: {int(U.cargo_free(c)):,} m³ free.")
    items.append(NavButton("hub", label="Back", emoji="⬅️", row=3))
    return embed_screen("🚚 Freight", "\n".join(lines)[:4000], nav_view(*items), note, COLOR)


@action("freight")
async def _freight(interaction, arg):
    await with_char(interaction, freight_screen)


@action("freight_take")
async def _take(interaction, arg):
    await act(interaction, lambda c: F.accept(c, arg, time.time()), freight_screen)


@action("freight_drop")
async def _drop(interaction, arg):
    await act(interaction, lambda c: F.abandon(c, arg), freight_screen)
