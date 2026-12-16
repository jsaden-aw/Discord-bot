"""Expedition screens: exploring derelicts and abandoned stations on foot, and answering planetary distress calls.
The rules are in game/expeditions.py."""
import random
import time

import discord

from cogs.common import NavButton, NavSelect, action, embed_screen, nav_view, show
from game import expeditions as X
from game import universe as U
from game.data import COMMODITIES, ITEMS

RUST = discord.Color.from_rgb(210, 140, 80)
GREEN = discord.Color.from_rgb(120, 210, 140)


def _hub(bot, user, note):
    from cogs.menu import hub_screen  # imported here to avoid a circular import
    return hub_screen(bot, user, note)


def _bar(v: float, top: float, width: int = 14) -> str:
    n = 0 if top <= 0 else max(0, min(width, round(width * v / top)))
    return "█" * n + "░" * (width - n)


def exp_screen(c, note: str | None = None) -> dict:
    e = X.run(c)
    planet = e["kind"] == "planet"
    where = ("Stage" if planet else "Section") + f" {min(e['room'] + 1, e['rooms'])}/{e['rooms']}"
    lines = [f"**{e['name']}** · {where} · enemies around level {X._level(c, e)}",
             f"❤️ `{_bar(e['hp'], e['max'])}` **{e['hp']:,}/{e['max']:,} HP**",
             f"🎒 Carrying **{e['cr']:,} Cr**" + "".join(
                 f", {n} {COMMODITIES[k]['name']}" for k, n in e["haul"].items() if k in COMMODITIES)
             + "".join(f", 🧪 {n} {ITEMS[k[4:]]['name']}" for k, n in e["haul"].items() if k.startswith("sup:"))]
    if e["rescued"]:
        lines.append("🤝 With you: " + ", ".join(e["rescued"]))
    if planet and e.get("saved"):
        lines.append(f"🚑 Civilians saved: {e['saved']} group{'s' if e['saved'] != 1 else ''}")
    if e["log"]:
        lines += ["", *e["log"]]
    items: list[discord.ui.Item] = []
    if e.get("survivor"):  # first, even in the last room
        lines += ["", f"🧍 **{e['survivor'].capitalize()}**: help them out (they may reward you when you escape, or just "
                      "thank you), rob them, or leave them."]
        items += [NavButton("exp_surv", "help", label="Help them", emoji="🤝", style=discord.ButtonStyle.success, row=0),
                  NavButton("exp_surv", "rob", label="Rob them", emoji="🔫", style=discord.ButtonStyle.danger, row=0),
                  NavButton("exp_surv", "leave", label="Leave them", emoji="🚶", row=0),
                  NavButton("exp_leave", label="Get out now", emoji="🚪", row=1)]
    elif e.get("over") == "cleared":
        lines += ["", "🏁 **" + ("The settlement is safe." if planet else "You've been through it all.")
                  + "** Head out to collect."]
        items.append(NavButton("exp_leave", label="Head out" if not planet else "Collect your pay", emoji="🚪",
                               style=discord.ButtonStyle.success, row=0))
    else:
        lines += ["", "**" + ("How do you take this stage?" if planet else "Which way?") + "**"]
        for i, d in enumerate(e["doors"]):
            lines.append(f"{d['label']}: {d['hint']}")
            items.append(NavButton("exp_go", str(i), label=d["label"][:80], emoji="🚪" if not planet else None,
                                   style=discord.ButtonStyle.primary, row=0))
        heals = [(k, n) for k, n in c.supplies.items() if ITEMS.get(k, {}).get("use", {}).get("heal_pct")]
        if heals and e["hp"] < e["max"]:
            items.append(NavSelect("exp_heal", [discord.SelectOption(
                label=f"{ITEMS[k]['name']} ({n})", value=k, emoji="🧪",
                description=ITEMS[k].get("effect_text", "")[:100]) for k, n in heals][:25],
                placeholder="Use a supply…", row=1))
        items.append(NavButton("exp_leave", label="Leave with what you have" if not planet else "Fly away (no pay)",
                               emoji="🚪", row=2))
    lines.append("\n-# Your HP carries over. If you go down you wake in your clone, and lose what you're carrying "
                 "(your ship is flown back to your clone). Leave any time to keep what you have.")
    title = ("🪐 " if planet else "🔦 ") + e["name"]
    return embed_screen(title[:256], "\n".join(lines)[:4000], nav_view(*items), note, GREEN if planet else RUST)


def _load(bot, uid):
    from cogs.station import load  # imported here to avoid a circular import
    return load(bot, uid)[0]


async def _after(interaction, c, ok: bool, msg: str):
    """Save, and handle death inside."""
    bot = interaction.client
    e = X.run(c)
    if e and e.get("over") == "dead":
        now = time.time()
        rng = random.Random()
        X.died(c)
        lost, wreck = U.die(c, now, rng, pos=bot.db.clone_tower(c, now), on_foot=True)
        if wreck:
            bot.db.add_wreck(wreck)
        bot.db.save(c)
        note = msg + "\n💀 **You fell inside.** Everything you were carrying is gone.\n" + U.death_note(c, lost)
        return await show(interaction, lambda: _hub(bot, interaction.user, note))
    bot.db.save(c)
    if e:
        return await show(interaction, lambda: exp_screen(c, None if ok else "❌ " + msg))
    await show(interaction, lambda: _hub(bot, interaction.user, msg if ok else "❌ " + msg))


@action("exp")
async def _exp(interaction, arg):
    bot = interaction.client
    c = _load(bot, interaction.user.id)
    if not c:
        return await show(interaction, lambda: _hub(bot, interaction.user, None))
    if not X.run(c):
        from cogs.minigames import extras
        now = time.time()
        site = U.here(c, now, **extras(bot, c, now))
        if not site or site["kind"] not in ("derelict", "planet"):
            return await show(interaction, lambda: _hub(bot, interaction.user, "❌ Warp to a derelict or a planet first."))
        ok, msg = X.start(c, site, now)
        if not ok:
            return await show(interaction, lambda: _hub(bot, interaction.user, "❌ " + msg))
        bot.db.save(c)
    await show(interaction, lambda: exp_screen(c))


@action("exp_go")
async def _exp_go(interaction, arg):
    c = _load(interaction.client, interaction.user.id)
    if not c or not X.run(c):
        return await show(interaction, lambda: _hub(interaction.client, interaction.user, None))
    ok, msg = X.choose(c, int(arg) if arg.isdigit() else -1)
    await _after(interaction, c, ok, msg)


@action("exp_surv")
async def _exp_surv(interaction, arg):
    c = _load(interaction.client, interaction.user.id)
    if not c or not X.run(c):
        return await show(interaction, lambda: _hub(interaction.client, interaction.user, None))
    ok, msg = X.survivor(c, arg)
    await _after(interaction, c, ok, msg)


@action("exp_heal")
async def _exp_heal(interaction, arg):
    c = _load(interaction.client, interaction.user.id)
    if not c or not X.run(c):
        return await show(interaction, lambda: _hub(interaction.client, interaction.user, None))
    ok, msg = X.use_supply(c, arg)
    if ok:
        X.run(c)["log"] = [msg]
    await _after(interaction, c, ok, msg)


@action("exp_leave")
async def _exp_leave(interaction, arg):
    c = _load(interaction.client, interaction.user.id)
    if not c or not X.run(c):
        return await show(interaction, lambda: _hub(interaction.client, interaction.user, None))
    ok, msg = X.leave(c)
    await _after(interaction, c, ok, msg)


# ================================================================ relic hunts (exploration contracts)
from game import relichunt as RH  # noqa: E402
from game.data import STATIONS, SYSTEMS  # noqa: E402

TEAL = discord.Color.from_rgb(90, 190, 200)
DIG_TEXT = {"calm": "🟢 calm", "tremor": "🟡 a tremor building", "quake": "🔴 a quake coming"}


def relic_board_screen(c, note: str | None = None) -> dict:
    now = time.time()
    gone = RH.expire(c, now)
    lines = ["Collectors pay explorers to recover relics. Take a hunt, fly to its system and launch 📡 probes until "
             "the signal is pinned down: only you can see it, so nobody follows you there. Then dig it out carefully "
             "and bring it back here.", f"-# Your scan strength: **{U.scan_strength(c):.2f}** (scanning ships, "
             "survey scanners and the Exploration board raise it).", ""]
    board = []
    if c.docked:
        board = [h for h in RH.offers(c.docked, now) if h["id"] not in c.flags.get("relics_done", [])]
        for h in board:
            t = RH.TIERS[h["tier"]]
            path = U.route(STATIONS[c.docked]["system"], h["system"])
            lines.append(f"🧭 **{h['relic'].capitalize()}** for {h['who']} · {t['name']} signal"
                         + (f" (scan strength {t['min_scan']:.1f}+)" if t["min_scan"] else "")
                         + f" · in **{SYSTEMS[h['system']]['name']}** ({len(path or [])} jumps) · 💰 {h['pay']:,} Cr")
        if not board:
            lines.append(f"Nothing left on this board. New hunts every {RH.BOARD_HOURS} hours.")
    mine = RH.active(c)
    lines += ["", f"**Your hunts** ({len(mine)}/{RH.MAX_ACTIVE})"]
    lines += ["• " + RH.describe(h) for h in mine] or ["None yet."]
    items: list[discord.ui.Item] = []
    if board:
        items.append(NavSelect("relic_take", [discord.SelectOption(
            label=f"{h['relic'].capitalize()} · {SYSTEMS[h['system']]['name']}"[:100], value=h["id"], emoji="🧭",
            description=f"{RH.TIERS[h['tier']]['name']} signal · {h['pay']:,} Cr"[:100]) for h in board][:25],
            placeholder="Take a hunt…", row=0))
    if mine:
        items.append(NavSelect("relic_drop", [discord.SelectOption(
            label=f"Drop: {h['relic']}"[:100], value=h["id"], emoji="🗑️") for h in mine][:25],
            placeholder="Drop a hunt…", row=1))
    lines += ["", f"🏺 **Relic Marks: {RH.marks(c)}** (every relic you deliver pays marks too: "
                  f"{RH.MARKS[1]} / {RH.MARKS[2]} / {RH.MARKS[3]} by signal). Trade {RH.MARK_PRICE} at the "
                  "Collector's Exchange for a Tech II blueprint copy."]
    items.append(NavButton("relic_shop", label="Collector's Exchange", emoji="🏺", row=2))
    items.append(NavButton("mlog", label="Mission log", emoji="📜", row=2))
    items.append(NavButton("hub", label="Back", emoji="⬅️", row=2))
    return embed_screen("🧭 Relic hunts", "\n".join(lines), nav_view(*items), "\n".join(filter(None, [note, *gone])) or None,
                        TEAL)


def dig_screen(c, hunt_id: str, note: str | None = None) -> dict:
    d = RH.find(c, hunt_id)["dig"]
    h = RH.find(c, hunt_id)
    lines = [f"🏺 **{h['relic'].capitalize()}** for {h['who']}",
             f"⛏️ Uncovered `{_bar(d['progress'], d['target'], d['target'])}` {d['progress']}/{d['target']}",
             f"🧱 Chamber integrity `{_bar(max(0, d['integrity']), 100)}` **{max(0, d['integrity'])}**",
             f"📈 Seismic reading for the next turn: **{DIG_TEXT[d['reading']]}** (readings aren't always right)"]
    if d.get("log"):
        lines += ["", *d["log"]]
    lines += ["", "🖌️ **Brush**: +1, barely touches the chamber · ⛏️ **Chisel**: +2, rough (double damage in a quake) · "
                  "🪵 **Brace**: shore up the chamber and soften the next tremor.",
              "-# No one can hurt you here, but if the chamber's integrity hits 0 the relic is crushed. You can step "
              "away and come back while the hunt lasts."]
    items = [NavButton("rdig_go", f"{hunt_id}.brush", label="Brush", emoji="🖌️", style=discord.ButtonStyle.primary),
             NavButton("rdig_go", f"{hunt_id}.chisel", label="Chisel", emoji="⛏️", style=discord.ButtonStyle.danger),
             NavButton("rdig_go", f"{hunt_id}.brace", label="Brace", emoji="🪵", style=discord.ButtonStyle.success),
             NavButton("hub", label="Step away", emoji="⬅️", row=1)]
    return embed_screen("🧭 Relic extraction", "\n".join(lines), nav_view(*items), note, TEAL)


def relic_shop_screen(c, note: str | None = None) -> dict:
    from game.data import invent_runs
    plans = RH.exchange_plans()
    lines = ["The collectors keep a vault of Tech II blueprint copies, and they only take Relic Marks. A copy from "
             f"here has twice the runs an invented one does ({invent_runs(plans[0]) * RH.MARK_RUNS} for modules "
             "and charges, 2 for rigs). You can't buy Tech II blueprints anywhere else: otherwise they come from "
             "🧪 invention or rare drops.", "",
             f"🏺 You have **{RH.marks(c)} Relic Marks** · each copy costs **{RH.MARK_PRICE}**."]
    items: list[discord.ui.Item] = []
    if c.docked:
        for row, chunk in enumerate((plans[:25], plans[25:50])):
            if chunk:
                items.append(NavSelect("relic_buy", [discord.SelectOption(
                    label=U.product_name(b)[:100], value=b, emoji="📄",
                    description=f"{invent_runs(b) * RH.MARK_RUNS} runs · {RH.MARK_PRICE} marks") for b in chunk],
                    placeholder="Trade marks for a Tech II copy…" if not row else "More Tech II copies…", row=row))
    else:
        lines.append("Dock at a station to trade.")
    items.append(NavButton("relics", label="Relic hunts", emoji="🧭", row=2))
    items.append(NavButton("hub", label="Back", emoji="⬅️", row=2))
    return embed_screen("🏺 Collector's Exchange", "\n".join(lines), nav_view(*items), note, TEAL)


@action("relic_shop")
async def _relic_shop(interaction, arg):
    from cogs.station import with_char
    await with_char(interaction, relic_shop_screen)


@action("relic_buy")
async def _relic_buy(interaction, arg):
    from cogs.station import act
    await act(interaction, lambda c: RH.buy_plan(c, arg), relic_shop_screen)


@action("relics")
async def _relics(interaction, arg):
    from cogs.station import with_char
    await with_char(interaction, relic_board_screen)


@action("relic_take")
async def _relic_take(interaction, arg):
    from cogs.station import act
    await act(interaction, lambda c: RH.accept(c, arg, time.time()), relic_board_screen)


@action("relic_drop")
async def _relic_drop(interaction, arg):
    from cogs.station import act
    await act(interaction, lambda c: RH.abandon(c, arg), relic_board_screen)


@action("rdig")
async def _rdig(interaction, arg):
    bot = interaction.client
    c = _load(bot, interaction.user.id)
    if not c:
        return await show(interaction, lambda: _hub(bot, interaction.user, None))
    ok, msg = RH.start_dig(c, arg)
    if not ok:
        return await show(interaction, lambda: _hub(bot, interaction.user, "❌ " + msg))
    bot.db.save(c)
    await show(interaction, lambda: dig_screen(c, arg))


@action("rdig_go")
async def _rdig_go(interaction, arg):
    bot = interaction.client
    c = _load(bot, interaction.user.id)
    hunt_id, _, how = arg.partition(".")
    if not c:
        return await show(interaction, lambda: _hub(bot, interaction.user, None))
    if c.site != f"relic:{hunt_id}":
        return await show(interaction, lambda: _hub(bot, interaction.user, "❌ Warp to the relic first."))
    ok, msg = RH.dig(c, hunt_id, how)
    bot.db.save(c)
    h = RH.find(c, hunt_id)
    if ok and h and h.get("dig"):
        return await show(interaction, lambda: dig_screen(c, hunt_id))
    await show(interaction, lambda: _hub(bot, interaction.user, msg if ok else "❌ " + msg))
