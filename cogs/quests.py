"""📖 The quest journal: every story arc, what unlocks it, where you are in it, and its buttons."""
import discord
from discord.ext import commands

from cogs.common import NavButton, NavSelect, action, embed_screen, nav_view, show
from game import quests as Q

COLOR = discord.Color.from_rgb(240, 190, 90)


def _status(c, arc_id: str) -> tuple[str, str]:
    """(emoji, short state) for the list."""
    s = Q.state(c, arc_id)
    n = len(Q.ARCS[arc_id]["steps"])
    if s and s.get("done"):
        return "✅", "complete"
    if s:
        ready = Q.progress(c, arc_id)[0]
        return ("🟢" if ready else "▶️"), f"step {s['step'] + 1}/{n}" + (" · ready" if ready else "")
    why = Q.locked_reason(c, arc_id)
    if why:
        return "🔒", why
    here = c.docked and Q.ARCS[arc_id].get("giver", {}).get("station") == c.docked
    return ("✨", f"start it here · {n} steps") if here else ("📍", f"ready to start · {n} steps")


def journal_screen(c, note: str | None = None) -> dict:
    lines = ["Long story arcs, each 10-15 steps: fights in space and on foot, errands, and profession work. "
             "Steps pay as you go and every arc ends with a big reward. Fights can be done with your 👥 party.",
             "Start an arc by docking where its 📍 quest giver is: the station shows a 📖 button.", ""]
    for key, title in Q.GROUPS:
        arcs = [a for a, arc in Q.ARCS.items() if arc["group"] == key]
        if not arcs:
            continue
        lines.append(f"**{title}**")
        for a in arcs:
            emo, st = _status(c, a)
            lines.append(f"{emo} {Q.ARCS[a]['emoji']} **{Q.ARCS[a]['name']}** · {st}")
            if not Q.state(c, a):
                lines.append(f"-# 📍 {Q.where_to_start(a)}")
        lines.append("")
    opts = []
    order = sorted(Q.ARCS, key=lambda a: (0 if a in Q.active(c) else 1 if not Q.state(c, a) and not
                                          Q.locked_reason(c, a) else 2 if not Q.state(c, a) else 3))
    for a in order[:25]:
        emo, st = _status(c, a)
        arc = Q.ARCS[a]
        opts.append(discord.SelectOption(label=arc["name"][:100], value=a, description=st[:100], emoji=emo))
    items = [NavSelect("quest", opts, placeholder="Open a story…", row=0) if opts else None,
             NavButton("hub", label="Back", emoji="⬅️", row=1)]
    return embed_screen("📖 Story & quests", "\n".join(lines)[:4000], nav_view(*[i for i in items if i]), note,
                        COLOR)


def arc_screen(c, arc_id: str, note: str | None = None) -> dict:
    if arc_id not in Q.ARCS:
        return journal_screen(c, note)
    arc = Q.ARCS[arc_id]
    s = Q.state(c, arc_id)
    n = len(arc["steps"])
    lines = [f"*{arc['blurb']}*", ""]
    items = []
    if not s:
        why = Q.locked_reason(c, arc_id)
        lines.append(f"**{n} steps.** Reward at the end: {reward_text(arc.get('reward', {}), arc_id)}.")
        lines.append(f"📍 {Q.where_to_start(arc_id)}.")
        if why:
            lines.append(f"🔒 {why}.")
        here = not arc.get("giver") or c.docked == arc["giver"]["station"]
        items.append(NavButton("quest_start", arc_id, label="Start this story" if here else "Dock at the giver to start",
                               emoji="📖", style=discord.ButtonStyle.success, disabled=bool(why) or not here))
    elif s.get("done"):
        lines.append(f"✅ **Complete.** You earned: {reward_text(arc.get('reward', {}), arc_id)}.")
        if arc.get("outro"):
            lines += ["", f"> {arc['outro']}"]
    else:
        st = arc["steps"][s["step"]]
        ready, goal = Q.progress(c, arc_id)
        bar = "🟨" * s["step"] + "🟧" + "⬛" * (n - s["step"] - 1)
        lines += [f"{bar}  step **{s['step'] + 1}/{n}**", "", f"### {st['title']}", st["text"], "",
                  f"🎯 {Q.directions(c, arc_id)}" + (" ✅" if ready else "")]
        if st.get("reward"):
            lines.append(f"-# Pays {reward_text(st['reward'])}.")
        t = st["goal"]["type"]
        if t == "fight_foot":
            here = c.docked == st["goal"]["station"]
            items.append(NavButton("quest_fight", arc_id, label=f"Fight: {st['goal']['name']}"[:80], emoji="⚔️",
                                   style=discord.ButtonStyle.danger, disabled=not here))
        elif not t.startswith("fight"):
            items.append(NavButton("quest_turn", arc_id, label="Continue" if t == "talk" else "Turn in",
                                   emoji="➡️" if t == "talk" else "✅", style=discord.ButtonStyle.success,
                                   disabled=not ready))
        if st.get("skip") and not ready:
            items.append(NavButton("quest_skip", arc_id, label="Skip this step", emoji="⏭️"))
            lines.append("-# ⏭️ You can skip this step: you'll still get what it unlocks, but not its pay.")
    fly = Q.fly_target(c, arc_id)
    if fly and (s or not Q.locked_reason(c, arc_id)):  # 🛰️ a station: the autopilot docks you there
        items.append(NavButton("travel", fly[0], label=f"Fly there: {fly[1]} (autopilot)"[:80],
                               emoji="🚀", style=discord.ButtonStyle.primary))
    items += [NavButton("quests", label="All stories", emoji="📖"), NavButton("hub", label="Back", emoji="⬅️")]
    title = f"{arc['emoji']} {arc['name']}"
    return embed_screen(title, "\n".join(lines)[:4000], nav_view(*items), note, COLOR)


def reward_text(r: dict, arc_id: str | None = None) -> str:
    from game import universe  # noqa: F401  (settles story ships' licenses)
    from game.data import COMMODITIES, HULLS
    parts = [f"{r[k]:,} {k.upper()}" for k in ("sp", "lp", "pp") if r.get(k)]
    if r.get("cr"):
        parts.append(f"{r['cr']:,} Cr")
    parts += [f"{n:,} {COMMODITIES[i]['name']}" for i, n in r.get("items", {}).items()]
    if r.get("blueprints"):
        parts.append(f"{len(r['blueprints'])} blueprint{'s' if len(r['blueprints']) > 1 else ''}")
    if r.get("ship"):
        q = HULLS.get(f"q_{arc_id}") if arc_id else None
        parts.append(f"a **{r.get('ship_name') or HULLS[r['ship']]['name']}** (a unique story ship built on the "
                     f"{HULLS[r['ship']]['name']}{'' if q and q.get('license') else ', no license needed'}: you can "
                     "buy it again once the arc is done)")
    if r.get("sidekick") or r.get("crew"):
        from game.data import CLASSES
        sk = r.get("sidekick")
        sk = sk if isinstance(sk, dict) else {"cls": sk}
        cls = CLASSES.get(sk.get("cls") or "", {}).get("name")
        who = ", ".join(x for x in (sk.get("name"), cls and f"a {cls}") if x)
        parts.append("a 🧑‍🤝‍🧑 sidekick" + (f" ({who})" if who else ""))
    for spec in r.get("shipcrew", []):
        from game import crew as CREW
        spec = spec if isinstance(spec, dict) else {"role": spec}
        role = CREW.ROLES[spec["role"]]
        parts.append(f"{role[1]} {spec['name']} ({role[0].lower()}) for your ship crew" if spec.get("name")
                     else f"{role[1]} a {role[0].lower()} for your ship crew".replace(" a a", " an a"))
    if r.get("standing"):
        parts.append("standing")
    if r.get("title"):
        parts.append(f"the title **{r['title']}**")
    return ", ".join(parts) or "nothing"


async def _with(interaction: discord.Interaction, build):
    bot = interaction.client
    c = bot.db.get(interaction.user.id)
    if not c:
        from cogs.menu import hub_screen  # imported here to avoid a circular import
        return await show(interaction, lambda: hub_screen(bot, interaction.user))
    await show(interaction, lambda: build(c))


@action("quests")
async def _quests(interaction, arg):
    await _with(interaction, journal_screen)


@action("quest")
async def _quest(interaction, arg):
    await _with(interaction, lambda c: arc_screen(c, arg))


def _do(interaction, arc_id, fn):
    async def run():
        bot = interaction.client
        c = bot.db.get(interaction.user.id)
        if not c:
            return await _with(interaction, journal_screen)
        ok, msg = fn(c)
        if ok:
            bot.db.save(c)
        await show(interaction, lambda: arc_screen(c, arc_id, msg if ok else f"❌ {msg}"))
    return run()


@action("quest_start")
async def _quest_start(interaction, arg):
    await _do(interaction, arg, lambda c: Q.start(c, arg))


@action("quest_turn")
async def _quest_turn(interaction, arg):
    await _do(interaction, arg, lambda c: Q.turn_in(c, arg))


@action("quest_skip")
async def _quest_skip(interaction, arg):
    await _do(interaction, arg, lambda c: Q.skip(c, arg))


@action("quest_fight")
async def _quest_fight(interaction, arg):
    bot = interaction.client
    c = bot.db.get(interaction.user.id)
    if not c:
        return await _with(interaction, journal_screen)
    site, why = Q.foot_site(c, arg)
    if not site:
        return await show(interaction, lambda: arc_screen(c, arg, f"❌ {why}"))
    ok, msg = await bot.get_cog("BattleCog").open_lobby(interaction.channel, interaction.user, interaction,
                                                         menu=True, site=site)
    note = (f"⚔️ **{site['name'][2:]}** is on in {msg}, with any party members docked here. You'll be back here "
            "when it's over.") if ok else f"❌ {msg}"
    from cogs.menu import hub_screen  # imported here to avoid a circular import
    await show(interaction, lambda: hub_screen(bot, interaction.user, note))


class QuestCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot


async def setup(bot):
    await bot.add_cog(QuestCog(bot))
