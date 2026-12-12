"""👥 Parties: invite players, follow your leader, fight together (game/party.py has the rules)."""
import random
import time

import discord
from discord.ext import commands

from cogs.common import NavButton, NavSelect, NavUserSelect, action, embed_screen, nav_view, show
from cogs.station import join, load
from game import party as P
from game import universe as U
from game.data import SYSTEMS

PARTY_BLUE = discord.Color.from_rgb(90, 170, 255)


def party_button(row: int) -> NavButton:
    return NavButton("party", label="Party", emoji="👥", row=row)


def _where(bot, uid: int, leader) -> str:
    c = bot.db.get(uid)
    if not c:
        return "no character"
    if c.transit:
        return f"flying to {SYSTEMS[c.transit['path'][-1]]['name']}"
    place = U.system(c)["name"]
    if leader and uid != leader.user_id and c.location == leader.location:
        return f"{place} · with the leader"
    return place


def party_screen(bot, user, c, note: str | None = None) -> dict:
    now = time.time()
    note = join(P.news(user.id), note)
    p = P.party_of(user.id, now)
    lines, items = [], []
    for lid in P.invites_for(user.id, now)[:2]:
        lc = bot.db.get(lid)
        lines.append(f"📨 **{lc.name if lc else 'Someone'}** invited you to their party.")
        items += [NavButton("party_accept", str(lid), label=f"Join {lc.name if lc else 'party'}"[:80], emoji="✅",
                            style=discord.ButtonStyle.success, row=0),
                  NavButton("party_decline", str(lid), label="Decline", emoji="✖️", row=0)]
    if not p:
        lines += ["**You're not in a party.**",
                  f"Invite up to {P.MAX - 1} players. Once they accept, their autopilot flies them to you, they "
                  "follow you when you jump, and every fight you start pulls in the members who've caught up. "
                  "Fights start straight away.",
                  f"-# A party breaks up if its leader does nothing for {P.IDLE_MINUTES} minutes."]
        items.append(NavUserSelect("party_invite", placeholder="Invite a player…", row=1))
    else:
        leader = bot.db.get(p["leader"])
        lead = p["leader"] == user.id
        lines.append(f"👥 **{leader.name if leader else 'Leader'}'s party** ({len(p['members'])}/{P.MAX})")
        for uid in p["members"]:
            m = bot.db.get(uid)
            tag = "⭐ " if uid == p["leader"] else "• "
            lines.append(f"{tag}**{m.name if m else uid}** (<@{uid}>) · {_where(bot, uid, leader)}")
        for uid in p["invites"]:
            lines.append(f"📨 <@{uid}> · invited")
        if lead:
            lines.append("-# You lead: start a fight and members who've caught up join it. Jump somewhere and "
                         "they follow.")
            if len(p["members"]) + len(p["invites"]) < P.MAX:
                items.append(NavUserSelect("party_invite", placeholder="Invite a player…", row=1))
            others = [uid for uid in p["members"] if uid != user.id]
            if others:
                opts = []
                for uid in others:
                    m = bot.db.get(uid)
                    opts.append(discord.SelectOption(label=f"Kick {m.name if m else uid}"[:100], value=str(uid),
                                                     emoji="🥾"))
                items.append(NavSelect("party_kick", opts, placeholder="Remove a member…", row=2))
            items.append(NavButton("party_disband", label="Disband party", emoji="🛑",
                                   style=discord.ButtonStyle.danger, row=3))
        else:
            lines.append("-# You follow the leader: you're sent after them when they jump, and pulled into "
                         "their fights once you've caught up.")
            if leader and c.location != leader.location and not c.transit:
                items.append(NavButton("party_fly", label="Fly to the leader", emoji="🚀",
                                       style=discord.ButtonStyle.success, row=3))
            items.append(NavButton("party_leave", label="Leave party", emoji="🚪",
                                   style=discord.ButtonStyle.danger, row=3))
    items.append(NavButton("hub", label="Back", emoji="⬅️", row=4))
    return embed_screen("👥 Party", "\n".join(lines), nav_view(*items), note, color=PARTY_BLUE)


async def _with(interaction, fn):
    """Run fn(c) -> note for the presser, save them, and show the party screen."""
    bot = interaction.client
    c, note = load(bot, interaction.user.id)
    if not c:
        return await show(interaction, lambda: embed_screen("👥 Party", "Make a character first: press **Play**.",
                                                            None))
    msg = fn(c)
    bot.db.save(c)
    await show(interaction, lambda: party_screen(bot, interaction.user, c, join(note, msg)))


@action("party")
async def _party(interaction, arg):
    await _with(interaction, lambda c: None)


@action("party_invite")
async def _invite(interaction, arg):
    bot = interaction.client
    target = int(arg) if arg.isdigit() else 0
    tc = bot.db.get(target) if target else None
    if not tc:
        return await _with(interaction, lambda c: "❌ They don't have a character yet.")
    ok, msg = P.invite(interaction.user.id, target)
    if not ok:
        return await _with(interaction, lambda c: "❌ " + msg)
    me = bot.db.get(interaction.user.id)
    if interaction.channel is not None:
        view = nav_view(NavButton("party_accept", str(interaction.user.id), label="Accept", emoji="✅",
                                  style=discord.ButtonStyle.success),
                        NavButton("party_decline", str(interaction.user.id), label="Decline", emoji="✖️"))
        view.timeout = None
        try:
            await interaction.channel.send(
                f"📨 <@{target}>, **{me.name}** invites you to their party. Accept and your autopilot flies you "
                f"to them (they're in **{U.system(me)['name']}**).", view=view,
                allowed_mentions=discord.AllowedMentions(users=[discord.Object(target)]))
        except discord.HTTPException:
            msg += " (I couldn't post the invite here: they can accept from 👥 Party.)"
    await _with(interaction, lambda c: f"✅ Invited **{tc.name}**. {msg}")


@action("party_accept")
async def _accept(interaction, arg):
    bot = interaction.client
    lid_text, _, sure = arg.partition(".")
    lid = int(lid_text) if lid_text.isdigit() else 0
    c, note = load(bot, interaction.user.id)
    leader = bot.db.get(lid)
    if not c or not leader:
        return await interaction.response.send_message("That invite isn't for you, or has expired.", ephemeral=True)
    if interaction.user.id not in P._parties().get(lid, {}).get("invites", {}):
        return await interaction.response.send_message("That invite isn't for you, or has expired.", ephemeral=True)
    public = interaction.message is not None and not interaction.message.flags.ephemeral
    risky = P.risky_systems(c, leader.location)
    if risky and sure != "ok":  # warn before flying through dangerous space
        names = ", ".join(f"{SYSTEMS[s]['name']} ({SYSTEMS[s]['sec']:.1f})" for s in risky)
        screen = embed_screen("⚠️ Dangerous route", (
            f"The route to **{leader.name}** in {U.system(leader)['name']} runs through **low or null-sec**: "
            f"{names}.\nPirates camp gates there, the fights are level 20+, and losing a ship fight costs your "
            "ship and its cargo.\n\nFly anyway?"), nav_view(
            NavButton("party_accept", f"{lid}.ok", label="Join and fly anyway", emoji="🚀",
                      style=discord.ButtonStyle.danger),
            NavButton("party_decline", str(lid), label="Decline", emoji="✖️")), color=PARTY_BLUE)
        return await show(interaction, lambda: screen, new=public)
    ok, msg = P.accept(c.user_id, lid)
    if ok:
        fly_ok, fly = P.fly_to(c, leader, time.time(), random.Random())
        bot.db.save(c)
        msg += " " + (fly if fly_ok else f"Autopilot: {fly}")
    else:
        msg = "❌ " + msg
    await show(interaction, lambda: party_screen(bot, interaction.user, c, join(note, msg)), new=public)
    if ok and c.transit:
        from cogs.menu import start_ride  # imported here to avoid a circular import
        start_ride(bot, interaction, c)


@action("party_decline")
async def _decline(interaction, arg):
    P.decline(interaction.user.id, int(arg) if arg.isdigit() else 0)
    if interaction.message is not None and not interaction.message.flags.ephemeral:
        return await interaction.response.send_message("Invite declined.", ephemeral=True)
    await _with(interaction, lambda c: "Invite declined.")


@action("party_leave")
async def _leave(interaction, arg):
    await _with(interaction, _leave_msg)


def _leave_msg(c) -> str:
    ok, msg = P.leave(c.user_id)
    return ("✅ " if ok else "❌ ") + msg


@action("party_kick")
async def _kick(interaction, arg):
    def fn(c):
        ok, msg = P.kick(c.user_id, int(arg) if arg.isdigit() else 0)
        return ("✅ " if ok else "❌ ") + msg
    await _with(interaction, fn)


@action("party_disband")
async def _disband(interaction, arg):
    def fn(c):
        ok, msg = P.disband(c.user_id)
        return ("✅ " if ok else "❌ ") + msg
    await _with(interaction, fn)


@action("party_fly")
async def _fly(interaction, arg):
    bot = interaction.client
    lid = P.leader_of(interaction.user.id)
    leader = bot.db.get(lid) if lid else None

    def fn(c):
        if not leader:
            return "❌ You're not in a party."
        ok, msg = P.fly_to(c, leader, time.time(), random.Random())
        return ("" if ok else "❌ ") + msg
    await _with(interaction, fn)
    c = bot.db.get(interaction.user.id)
    if c and c.transit:
        from cogs.menu import start_ride  # imported here to avoid a circular import
        start_ride(bot, interaction, c)


def follow_leader(bot, leader, dest: str, now: float) -> list[str]:
    """The leader just set off for dest: send the members who were with them after them. Returns notes."""
    notes = []
    start = leader.transit["from"] if leader.transit else leader.location
    for uid in P.followers(leader.user_id, now):
        m = bot.db.get(uid)
        if not m or m.location != start or m.transit or U.busy_reason(m) or m.ambush:
            continue
        cog = bot.get_cog("BattleCog")
        if cog and uid in cog.busy:
            continue
        ok, _ = U.travel(m, dest, now, random.Random())
        if ok:
            bot.db.save(m)
            notes.append(m.name)
    return [f"👥 {', '.join(notes)} follow{'s' if len(notes) == 1 else ''} you."] if notes else []


class PartyCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot


async def setup(bot):
    await bot.add_cog(PartyCog(bot))
