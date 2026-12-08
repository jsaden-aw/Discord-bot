"""Wormhole space screens: your control tower (fuel, hangar, moon drill, clone bay), and what to do when you're
stranded (distress call, help from other pilots, self-destruct). The rules are in game/jspace.py and game/pos.py.
"""
import random
import time
from types import SimpleNamespace

import discord

from game.character import POS_CLONE_COST
from cogs.common import NavButton, NavSelect, action, embed_screen, nav_view, show
from game import jspace as J
from game import pos as P
from game import universe as U
from game.data import COMMODITIES

TEAL = discord.Color.from_rgb(90, 220, 210)
SOS_COOLDOWN = 600


def _st():
    import cogs.station as S  # imported late: cogs.station imports a lot
    return S


def _hub(bot, user, note):
    from cogs.menu import hub_screen  # imported here to avoid a circular import
    return hub_screen(bot, user, note)


def _my_tower_here(bot, c, now):
    """Your tower, if you're sitting at its moon. Fuel and drill are settled up to now."""
    t = bot.db.tower_of(c.user_id)
    if not t or t["system"] != c.location or c.site != f"moon:{t['moon']}":
        return None
    P.settle(t, now)
    bot.db.save_tower(t)
    return t


# ---------------------------------------------------------------- the tower
def tower_screen(bot, c, note: str | None = None) -> dict:
    now = time.time()
    t = _my_tower_here(bot, c, now)
    if not t:
        return _hub(bot, SimpleNamespace(id=c.user_id, guild=None), note)
    mat = P.material(t)
    on = P.online(t)
    j = J.JSYS[t["system"]]
    lines = [f"**{j['name']}** · Class {j['cls']} · moon {t['moon'] + 1} · drill on **{COMMODITIES[mat]['name']}**",
             (f"🟢 **Online** · ⛽ {t['fuel']:,.0f} fuel blocks · runs until <t:{int(P.fuel_until(t))}:f> "
              f"(<t:{int(P.fuel_until(t))}:R>)" if on else
              "🔴 **Offline: out of fuel.** The drill has stopped and the clone bay won't wake you."),
             f"⛏️ Moon drill: {P.MOON_RATE[mat]} {COMMODITIES[mat]['name']}/h while online · burns {P.FUEL_PER_HOUR} fuel/h",
             f"🏬 Hangar {P.hangar_volume(t):,.0f}/{P.HANGAR_M3:,} m³: "
             + (", ".join(f"{n:,} {COMMODITIES[i]['name']}" for i, n in t["hangar"].items()) or "empty")]
    clone = (c.clone.get("pos") or {}).get("id") == t["id"]
    lines.append("🧬 **Your clone is here.** You wake up at this tower when you die (while it's online)." if clone else
                 f"🧬 Clone bay: grow your clone here for {POS_CLONE_COST} Cr and wake up in J-space when you die.")
    lines.append(f"\n{_st().ship_line(c)} · ⛽ {c.cargo.get(P.FUEL, 0):,} fuel blocks aboard · 💰 {c.gold:,} Cr")
    lines.append("-# Moon materials exist nowhere else: haul them out through a wormhole and sell them in the Reach, "
                 "or build with them (fuel blocks, Gravimetric and Fire Control rigs).")
    items = [NavButton("pos_fuel", label="Load fuel", emoji="⛽", style=discord.ButtonStyle.success, row=0,
                       disabled=not c.cargo.get(P.FUEL)),
             NavButton("pos_store", label="Store hold", emoji="📥", row=0, disabled=not c.cargo),
             NavButton("pos_take", label="Take all", emoji="📤", row=0, disabled=not t["hangar"]),
             NavButton("pos_clone", label="Clone is here" if clone else "Grow clone here", emoji="🧬", row=0,
                       disabled=clone or not on)]
    if t["hangar"]:
        opts = [discord.SelectOption(label=f"{COMMODITIES[i]['name']} ({n:,})"[:100], value=i)
                for i, n in t["hangar"].items()][:25]
        items.append(NavSelect("pos_take", opts, placeholder="Take one thing…", row=1))
    items += [NavButton("pos_pack", label="Unanchor", emoji="📦", style=discord.ButtonStyle.danger, row=2),
              NavButton("hub", label="Back", emoji="⬅️", row=2)]
    return embed_screen("🏰 Control tower", "\n".join(lines), nav_view(*items), note, TEAL)


def _tower_act(fn):
    async def run(interaction: discord.Interaction, arg: str):
        bot = interaction.client
        S = _st()
        c, note = S.load(bot, interaction.user.id)
        if not c:
            return await show(interaction, lambda: _hub(bot, interaction.user, None))
        now = time.time()
        t = _my_tower_here(bot, c, now)
        if not t:
            return await show(interaction, lambda: _hub(bot, interaction.user, "❌ Warp to your tower first."))
        ok, msg = fn(bot, c, t, arg)
        if ok:
            bot.db.save(c)
            if t.get("id"):
                bot.db.save_tower(t)
        screen = (lambda: tower_screen(bot, c, S.join(note, ("✅ " if ok else "❌ ") + msg))) if t.get("id") else \
            (lambda: _hub(bot, interaction.user, S.join(note, ("✅ " if ok else "❌ ") + msg)))
        await show(interaction, screen)
    return run


@action("pos")
async def _pos(interaction, arg):
    bot = interaction.client
    await _st().with_char(interaction, lambda c, n: tower_screen(bot, c, n))


@action("pos_anchor")
async def _anchor(interaction, arg):
    bot = interaction.client
    S = _st()
    c, note = S.load(bot, interaction.user.id)
    if not c:
        return await show(interaction, lambda: _hub(bot, interaction.user, None))
    moon = int(arg) if arg.isdigit() else -1
    taken = any(t["moon"] == moon for t in bot.db.towers(c.location))
    ok, msg, t = P.anchor(c, moon, time.time(), taken, bot.db.tower_of(c.user_id) is not None)
    if ok:
        bot.db.add_tower(t)
        bot.db.save(c)
        return await show(interaction, lambda: tower_screen(bot, c, S.join(note, "✅ " + msg)))
    await show(interaction, lambda: _hub(bot, interaction.user, S.join(note, "❌ " + msg)))


action("pos_fuel")(_tower_act(lambda bot, c, t, arg: P.add_fuel(c, t)))
action("pos_store")(_tower_act(lambda bot, c, t, arg: P.store_all(c, t)))
action("pos_take")(_tower_act(lambda bot, c, t, arg: P.take(c, t, arg or None)))
action("pos_clone")(_tower_act(lambda bot, c, t, arg: P.clone_here(c, t, t["id"], POS_CLONE_COST)))


def _pack(bot, c, t, arg):
    ok, msg = P.unanchor(c, t)
    if ok:
        bot.db.delete_tower(t["id"])
        t.pop("id")
    return ok, msg


action("pos_pack")(_tower_act(_pack))


# ---------------------------------------------------------------- stranded: help, distress calls, self-destruct
@action("share")
async def _share(interaction, arg):
    """Give every pilot in this system your bookmarks here, and spare probes to anyone who has none."""
    bot = interaction.client
    S = _st()
    c, note = S.load(bot, interaction.user.id)
    if not c:
        return await show(interaction, lambda: _hub(bot, interaction.user, None))
    now = time.time()
    marks = [w["id"] for w in J.known(c, now)]
    helped = []
    for other in bot.db.pilots_in(c.location, exclude=c.user_id):
        new = [m for m in marks if m not in other.bookmarks]
        other.bookmarks += new
        gave = 0
        if not J.probes(other) and J.probes(c) > 1:
            gave = min(J.probes(c) // 2, 4)
            gave = U.add_cargo(other, J.PROBE, gave) if U.active_ship(other) else 0
            if gave:
                U.take_cargo(c, J.PROBE, gave)
        if new or gave:
            bot.db.save(other)
            helped.append(f"**{other.name}**" + (f" ({len(new)} bookmark{'s' if len(new) > 1 else ''}" if new else " (")
                          + (f"{', ' if new else ''}{gave} probes)" if gave else ")"))
    bot.db.save(c)
    msg = ("🤝 Shared with " + ", ".join(helped) + ".") if helped else "Nobody here needed anything you have."
    await show(interaction, lambda: _hub(bot, interaction.user, S.join(note, msg)))


@action("sos")
async def _sos(interaction, arg):
    """Post a public distress call in this channel."""
    bot = interaction.client
    S = _st()
    c, note = S.load(bot, interaction.user.id)
    if not c:
        return await show(interaction, lambda: _hub(bot, interaction.user, None))
    now = time.time()
    if not J.stranded(c, now):
        return await show(interaction, lambda: _hub(bot, interaction.user, "You're not stranded."))
    if now - c.flags.get("sos", 0) < SOS_COOLDOWN:
        return await show(interaction, lambda: _hub(bot, interaction.user, "❌ You sent one a few minutes ago."))
    c.flags["sos"] = now
    bot.db.save(c)
    s = U.system(c)
    text = (f"🆘 **Distress call:** {interaction.user.mention} is stranded in **{s['name']}** (Class {s['wh_class']} "
            f"wormhole space) with no probes and no way out. Anyone who can find a path in: fly there and press "
            f"**🤝 Share bookmarks & probes** to get them home.")
    sent = False
    if interaction.channel is not None:
        try:
            await interaction.channel.send(text, allowed_mentions=discord.AllowedMentions(users=False))
            sent = True
        except discord.HTTPException:
            pass
    await show(interaction, lambda: _hub(bot, interaction.user, S.join(
        note, "📡 Distress call sent to this channel." if sent else "❌ Couldn't post here.")))


@action("sd")
async def _sd(interaction, arg):
    bot = interaction.client
    S = _st()

    def screen(c, note):
        clone = "your clone in known space" + (" (your tower clone can't take you: self-destructing skips it)"
                                               if c.clone.get("pos") else "")
        body = (f"Your ship, **{U.active_ship(c)['name'] if U.active_ship(c) else 'nothing'}**, and its cargo will be "
                f"destroyed. Some cargo may survive in the wreck. You wake up in {clone}, like any death: pending "
                "SP is lost, and levels if your clone is out of date.")
        view = nav_view(NavButton("sd_go", label="Self-destruct", emoji="💥", style=discord.ButtonStyle.danger),
                        NavButton("hub", label="Cancel", emoji="⬅️"))
        return embed_screen("💥 Self-destruct?", body, view, note, discord.Color.red())
    await S.with_char(interaction, screen)


@action("sd_go")
async def _sd_go(interaction, arg):
    bot = interaction.client
    S = _st()
    c, note = S.load(bot, interaction.user.id)
    if not c:
        return await show(interaction, lambda: _hub(bot, interaction.user, None))
    ok, msg, lost, wreck = U.self_destruct(c, time.time(), random.Random())
    if ok:
        if wreck:
            bot.db.add_wreck(wreck)
        bot.db.save(c)
    await show(interaction, lambda: _hub(bot, interaction.user, S.join(note, msg if ok else "❌ " + msg)))
