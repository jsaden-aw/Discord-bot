"""🌍 Planetary colonies in Discord: claim a planet you're at, then run your colonies from anywhere."""
import time

import discord

from cogs.common import NavButton, NavSelect, action, class_color, embed_screen, nav_view, show
from cogs.station import act, join, load
from game import planets as PL
from game.data import COMMODITIES, STATIONS, SYSTEMS

GREEN = 0x4ADE80


def _left(until: float, now: float) -> str:
    s = max(0, int(until - now))
    d, h = divmod(s // 3600, 24)
    return f"{d}d {h}h" if d else f"{h}h {(s % 3600) // 60}m"


def claim_screen(c, note: str | None = None) -> dict:
    """At a planet: what it makes, what a colony here costs, and where it would deliver."""
    now = time.time()
    p = PL.at_planet(c, now)
    if not p:
        return embed_screen("🌍 Planet", "Warp to a planet first.", nav_view(NavButton("hub", label="Back", emoji="⬅️")), note)
    t = PL.TYPES[p["type"]]
    sys_id = c.location
    mine = PL.colonies(c)
    raw = " and ".join(f"**{COMMODITIES[r]['name']}**" for r in t["raw"])
    body = [f"{t['emoji']} **{p['name']}** · {t['name']} planet · {SYSTEMS[sys_id]['name']} ({PL.danger_label(sys_id)})",
            f"Raw materials: {raw}. A processing plant turns pairs of them into **{COMMODITIES[t['product']]['name']}**.",
            f"Each extractor makes **{PL.RATE * PL.danger(sys_id)}** an hour here. A colony starts with 2 (up to "
            f"{PL.MAX_EXTRACTORS}), runs {PL.PROGRAM_HOURS // 24} days at a time, and delivers to your hangar at a station "
            "in this system.",
            f"Your colonies: **{len(mine)}/{PL.max_colonies(c)}** (🏭 Industry ranks 3, 6 and 9 each allow one more).",
            "-# Colonies are yours alone: other pilots can settle the same planet without touching yours."]
    items: list[discord.ui.Item] = []
    if p["id"] in mine:
        body.append("\n🌍 **This is your colony.**")
        items.append(NavButton("col", p["id"], label="Manage it", emoji="🌍", style=discord.ButtonStyle.success, row=1))
    else:
        cost = PL.claim_cost(sys_id)
        body.append(f"\n💰 Claiming costs **{cost:,} Cr** (you have {c.gold:,}). Pick the station it delivers to:")
        opts = [discord.SelectOption(label=st["name"][:100], value=st["id"], emoji="🛰️",
                                     description=f"Deliveries go to your hangar here"[:100])
                for st in PL.stations_in(sys_id)][:25]
        items.append(NavSelect("pl_claim", opts, placeholder=f"Claim {p['name']} for {cost:,} Cr: deliver to…", row=0))
    items += [NavButton("colonies", label="My colonies", emoji="🌍", row=1),
              NavButton("hub", label="Back", emoji="⬅️", row=1)]
    return embed_screen("🌍 Planet", "\n".join(body), nav_view(*items), note, GREEN)


def colonies_screen(c, note: str | None = None) -> dict:
    now = time.time()
    mine = PL.colonies(c)
    lines = [f"Colonies: **{len(mine)}/{PL.max_colonies(c)}** (🏭 Industry ranks 3, 6 and 9 each allow one more)."]
    opts = []
    for pid in mine:
        s = PL.summary(c, pid, now)
        state = f"⏳ {_left(s['until'], now)} left" if s["running"] else "⏸️ **stopped: restart it**"
        lines.append(f"{s['emoji']} **{s['name']}** · {s['danger_label']} · {len(s['ext'])} extractors"
                     f"{' + plant' if s['plant'] else ''} · ~{s['value']:,} Cr/h · {state} → {s['station_name']}")
        opts.append(discord.SelectOption(label=s["name"][:100], value=pid, emoji=s["emoji"],
                                         description=(f"{'Running' if s['running'] else 'Stopped'} · ~{s['value']:,} Cr/h "
                                                      f"→ {s['station_name']}")[:100]))
    if not mine:
        lines.append("\nYou haven't settled a planet yet. Undock, warp to a 🌍 **planet** in any system and press "
                     "**Claim**. The more dangerous the system, the more it makes: low-sec ×2, null-sec ×3.")
    lines.append("\n-# Everything a colony makes goes straight to your hangar at the station you picked in its system. "
                 "Sell it on the market there or use it in industry.")
    items: list[discord.ui.Item] = []
    if opts:
        items.append(NavSelect("col", opts[:25], placeholder="Manage a colony…", row=0))
    stopped = [pid for pid in mine if not PL.summary(c, pid, now)["running"]]
    if stopped:
        items.append(NavButton("col_restart", "all", label=f"Restart all stopped ({len(stopped)})", emoji="🔄",
                               style=discord.ButtonStyle.success, row=1))
    items += [NavButton("web", "colonies", label="Colonies (browser)", emoji="🌐", row=1),
              NavButton("hub", label="Back", emoji="⬅️", row=1)]
    return embed_screen("🌍 My colonies", "\n".join(lines), nav_view(*items), note, GREEN)


def colony_screen(c, pid: str, note: str | None = None, confirm_drop: bool = False) -> dict:
    now = time.time()
    if pid not in PL.colonies(c):
        return colonies_screen(c, join(note, "❌ That isn't one of your colonies."))
    s = PL.summary(c, pid, now)
    state = (f"⏳ Running · {_left(s['until'], now)} left" if s["running"]
             else "⏸️ **Stopped.** Press Restart to get it going again.")
    ext = " · ".join(f"#{i + 1} {s['raw'][w]['name']}" for i, w in enumerate(s["ext"]))
    made = ", ".join(f"{n:,} {k}" for k, n in s["made"].items()) or "nothing yet"
    rates = ", ".join(f"{n:g} {k}" for k, n in s["rates"].items()) or "nothing (stopped)"
    body = [f"{s['emoji']} **{s['name']}** · {s['type_name']} · {s['system']} ({s['danger_label']})",
            state,
            f"📦 Delivers to: **{s['station_name']}**",
            f"⛏️ Extractors ({len(s['ext'])}/{s['max_ext']}): {ext}",
            f"🏭 Processing plant: " + (f"**yes**, pairs become {s['product']['name']}" if s["plant"]
                                         else f"no ({s['plant_cost']:,} Cr: pairs become {s['product']['name']})"),
            f"📈 Making per hour: {rates} (~**{s['value']:,} Cr**)",
            f"📊 Delivered so far: {made}",
            "-# Press an extractor to switch what it pulls. The plant needs both raws: keep them even."]
    if confirm_drop:
        body.append("\n⚠️ **Abandon this colony?** Its extractors and plant are lost (what it made stays in your hangar).")
    items: list[discord.ui.Item] = []
    for i, w in enumerate(s["ext"][:5]):
        other = s["raw"][1 - w]["name"]
        items.append(NavButton("col_ext", f"{pid}-{i}", label=f"#{i + 1} → {other}"[:80], emoji="⛏️", row=0))
    if len(s["ext"]) > 5:  # the sixth: on the next row
        i, w = 5, s["ext"][5]
        items.append(NavButton("col_ext", f"{pid}-{i}", label=f"#{i + 1} → {s['raw'][1 - w]['name']}"[:80], emoji="⛏️", row=1))
    items.append(NavButton("col_restart", pid, label="Restart" if not s["running"] else "Restart (reset timer)",
                           emoji="🔄", style=discord.ButtonStyle.success if not s["running"] else discord.ButtonStyle.secondary, row=1))
    items.append(NavButton("col_buyx", pid, label=f"Add extractor ({s['ext_cost']:,} Cr)", emoji="⛏️", row=1,
                           disabled=len(s["ext"]) >= s["max_ext"] or c.gold < s["ext_cost"]))
    if not s["plant"]:
        items.append(NavButton("col_plant", pid, label=f"Processing plant ({s['plant_cost']:,} Cr)", emoji="🏭", row=1,
                               disabled=c.gold < s["plant_cost"]))
    if len(s["stations"]) > 1:
        items.append(NavSelect("col_station", [discord.SelectOption(label=st["name"][:100], value=f"{pid}-{st['id']}",
                                                                    emoji="🛰️", default=st["id"] == s["station"])
                                               for st in s["stations"]][:25], placeholder="Deliver to…", row=2))
    if confirm_drop:
        items.append(NavButton("col_drop_yes", pid, label="Yes, abandon it", emoji="🏳️", style=discord.ButtonStyle.danger, row=3))
        items.append(NavButton("col", pid, label="Keep it", emoji="↩️", row=3))
    else:
        items.append(NavButton("col_drop", pid, label="Abandon", emoji="🏳️", style=discord.ButtonStyle.danger, row=3))
    items += [NavButton("colonies", label="My colonies", emoji="🌍", row=3), NavButton("hub", label="Back", emoji="⬅️", row=3)]
    return embed_screen("🌍 Colony", "\n".join(body), nav_view(*items), note, GREEN)


async def _with(interaction: discord.Interaction, build):
    bot = interaction.client
    c, note = load(bot, interaction.user.id)
    if not c:
        from cogs.menu import hub_screen  # imported here to avoid a circular import
        return await show(interaction, lambda: hub_screen(bot, interaction.user, note))
    await show(interaction, lambda: build(c, note))


@action("world")
async def _world(interaction: discord.Interaction, arg: str):
    await _with(interaction, lambda c, n: claim_screen(c, n))


@action("pl_claim")
async def _pl_claim(interaction: discord.Interaction, arg: str):
    await act(interaction, lambda c: PL.claim(c, arg), lambda c, n: claim_screen(c, n))


@action("colonies")
async def _colonies(interaction: discord.Interaction, arg: str):
    await _with(interaction, lambda c, n: colonies_screen(c, n))


@action("col")
async def _col(interaction: discord.Interaction, arg: str):
    await _with(interaction, lambda c, n: colony_screen(c, arg, n))


@action("col_ext")
async def _col_ext(interaction: discord.Interaction, arg: str):
    pid, _, i = arg.rpartition("-")

    def flip(c):
        col = PL.colonies(c).get(pid)
        if not col or not i.isdigit() or int(i) >= len(col["ext"]):
            return False, "No such extractor."
        return PL.set_extractor(c, pid, int(i), 1 - col["ext"][int(i)])
    await act(interaction, flip, lambda c, n: colony_screen(c, pid, n))


@action("col_restart")
async def _col_restart(interaction: discord.Interaction, arg: str):
    if arg == "all":
        def run(c):
            now = time.time()
            done = [PL.restart(c, pid, now)[1] for pid in list(PL.colonies(c)) if now >= PL.colonies(c)[pid]["until"]]
            return (True, "\n".join(done)) if done else (False, "Nothing is stopped.")
        return await act(interaction, run, lambda c, n: colonies_screen(c, n))
    await act(interaction, lambda c: PL.restart(c, arg), lambda c, n: colony_screen(c, arg, n))


@action("col_buyx")
async def _col_buyx(interaction: discord.Interaction, arg: str):
    await act(interaction, lambda c: PL.buy_extractor(c, arg), lambda c, n: colony_screen(c, arg, n))


@action("col_plant")
async def _col_plant(interaction: discord.Interaction, arg: str):
    await act(interaction, lambda c: PL.buy_plant(c, arg), lambda c, n: colony_screen(c, arg, n))


@action("col_station")
async def _col_station(interaction: discord.Interaction, arg: str):
    pid, _, st = arg.rpartition("-")
    await act(interaction, lambda c: PL.set_station(c, pid, st), lambda c, n: colony_screen(c, pid, n))


@action("col_drop")
async def _col_drop(interaction: discord.Interaction, arg: str):
    await _with(interaction, lambda c, n: colony_screen(c, arg, n, confirm_drop=True))


@action("col_drop_yes")
async def _col_drop_yes(interaction: discord.Interaction, arg: str):
    await act(interaction, lambda c: PL.abandon(c, arg), lambda c, n: colonies_screen(c, n))
