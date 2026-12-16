"""👥 The Crew screens: your sidekicks (combat allies on foot) and your ship crew (specialists aboard your ships)."""
import discord
from discord.ext import commands

from cogs.common import NavButton, image_screen, NavSelect, action, embed_screen, nav_view, show
from game import crew as CREW
from game import quests as Q
from game.data import CLASSES
from game.render import render_grid

COLOR = discord.Color.from_rgb(120, 200, 160)
STAT_ORDER = ("hp", "str", "mag", "def", "spd", "crit", "acc", "eva")


def _stat_line(s: dict) -> str:
    return " · ".join(f"{k.upper()} {s[k]}" for k in STAT_ORDER if k in s)


def _join_hint() -> str:
    return ("Crew aren't hired: they join you. Carry survivors out of derelicts, save planet settlements, fly cover "
            "for haulers and miners under pirate threat, clear Xeno colonies, and finish stories (👥 **Hands on "
            "Deck** at Port Calder starts it all).")


def crew_screen(c, note: str | None = None) -> dict:
    CREW.tidy(c)
    from game import universe as U
    sks, crew = CREW.sidekicks(c), CREW.ship_crew(c)
    act = CREW.active_sidekick(c)
    ship = U.active_ship(c)
    lines = [f"Whenever you earn SP, LP or PP, **{CREW.XP_SHARE:.0%} extra** goes into your crew XP pool. "
             f"🎓 **Crew XP: {CREW.pool(c):,}**", "",
             f"**🧑‍🤝‍🧑 Sidekicks ({len(sks)}/{CREW.MAX_SIDEKICKS})**: one comes with you and fights on foot, "
             f"with half your class growth and half of every node's stats."]
    for sk in sks:
        mark = "⭐ " if act and sk["id"] == act["id"] else ""
        lines.append(f"{mark}**{sk['name']}** · {CLASSES[sk['cls']]['name']} · {len(sk['nodes'])} nodes")
    if not sks:
        lines.append("-# None yet.")
    lines += ["", f"**🛸 Ship crew ({len(crew)})**: specialists who help only aboard the ship they serve on."]
    if ship:
        aboard = CREW.aboard_of(c, ship)
        lines.append(f"Aboard the **{ship['name']}**: {len(aboard)}/{CREW.slots(ship)} slots · "
                     f"{CREW.bonus_text(CREW.crew_bonus(c, ship))}")
    for m in crew[:15]:
        where = next((s["name"] for s in c.ships if s.get("cid") == m.get("ship")), None)
        r = CREW.ROLES[m["role"]]
        lines.append(f"{r[1]} **{m['name']}** · rank {m['rank']} {r[0]} · {where or 'ashore'}")
    if len(crew) > 15:
        lines.append(f"-# …and {len(crew) - 15} more (see the website's Crew page).")
    if not sks and not crew:
        lines += ["", _join_hint()]
    items = []
    if sks:
        items.append(NavSelect("crew_sk", [discord.SelectOption(
            label=sk["name"], value=str(sk["id"]), emoji="⭐" if act and sk["id"] == act["id"] else "🧑‍🤝‍🧑",
            description=f"{CLASSES[sk['cls']]['name']} · {len(sk['nodes'])} nodes") for sk in sks],
            placeholder="Open a sidekick…", row=0))
    if crew:
        items.append(NavSelect("crew_m", [discord.SelectOption(
            label=m["name"], value=str(m["id"]), emoji=CREW.ROLES[m["role"]][1],
            description=f"Rank {m['rank']} {CREW.ROLES[m['role']][0]}") for m in crew[:25]],
            placeholder="Open a ship crew member…", row=1))
    if not Q.done(c, CREW.QUEST):
        items.append(NavButton("quest", CREW.QUEST, label="Hands on Deck (story)", emoji="📖", row=2))
    items += [NavButton("web", "crew", label="Crew page", emoji="🌐", row=2),
              NavButton("grp", "character", label="Back", emoji="⬅️", row=2)]
    return embed_screen("👥 Crew", "\n".join(lines), nav_view(*items), note, COLOR)


def sidekick_screen(c, sid, note: str | None = None) -> dict:
    sk = CREW.find_sidekick(c, sid)
    if not sk:
        return crew_screen(c, note)
    info = CLASSES[sk["cls"]]
    act = CREW.active_sidekick(c)
    on = bool(act and act["id"] == sk["id"])
    abil = CREW.sidekick_abilities(sk)
    lines = [f"**{info['name']}** sidekick · {'⭐ comes with you' if on else 'waiting at home'} · 🎓 pool: "
             f"**{CREW.pool(c):,} crew XP**", "",
             f"**On foot:** {_stat_line(CREW.sidekick_stats(c, sk))}",
             f"**Abilities:** {', '.join(abil) if abil else 'basic attack only'}",
             "", f"They learn only the **{info['name']}** part of the 🧠 Skill board, at half the stats (abilities "
             "work in full). A node costs as much crew XP as its SP price."]
    opts = []
    for node in CREW.open_nodes(sk)[:25]:
        n = CREW._tree().nodes[node]
        opts.append(discord.SelectOption(label=f"{n['name']} · {CREW.node_cost(node):,} XP"[:100],
                                         value=f"{sk['id']}.{node}", description=CREW._tree().describe(node)[:100]))
    items = [NavSelect("crew_learn", opts, placeholder="Learn a node…", row=0) if opts else None,
             NavButton("crew_bring", str(sk["id"]), label="Bring them", emoji="⭐", row=1, disabled=on,
                       style=discord.ButtonStyle.success),
             NavButton("crew_skretrain", str(sk["id"]), label="Retrain", emoji="🔄", row=1,
                       disabled=len(sk["nodes"]) <= 1),
             NavButton("crew_skdismiss", str(sk["id"]), label="Let go", emoji="👋", row=1,
                       style=discord.ButtonStyle.danger),
             NavButton("crew", label="All crew", emoji="👥", row=2)]
    png = render_grid(set(sk["nodes"]), f"{sk['name']} · {info['name']}")
    return image_screen(png, nav_view(*[i for i in items if i]), note=note, color=COLOR,
                        text=(f"## 🧑‍🤝‍🧑 {sk['name']}\n" + "\n".join(lines))[:2000], filename="sidekick.png")


def member_screen(c, cid, note: str | None = None) -> dict:
    CREW.tidy(c)
    m = CREW.find_crew(c, cid)
    if not m:
        return crew_screen(c, note)
    name, emo, perks, what = CREW.ROLES[m["role"]]
    cost = CREW.rank_cost(m)
    where = next((s for s in c.ships if s.get("cid") == m.get("ship")), None)
    lines = [f"**Rank {m['rank']}/{CREW.MAX_RANK} {name}** ({what}) · 🎓 pool: **{CREW.pool(c):,} crew XP**",
             f"**Serving on:** {where['name'] if where else 'nothing (ashore)'}",
             f"**Gives:** {CREW.bonus_text({k: v * m['rank'] for k, v in perks.items()})} while that ship is the one "
             f"you fly. Two of the same role on one ship stack at {CREW.STACK[1]:.0%}, then {CREW.STACK[2]:.0%}…",
             "", f"Next rank: **{cost:,} crew XP**." if cost else "Top rank."]
    ships = []
    for i, s in enumerate(c.ships[:24]):
        n, cap = len(CREW.aboard_of(c, s)), CREW.slots(s)
        ships.append(discord.SelectOption(label=f"{s['name']} ({n}/{cap})"[:100], value=f"{m['id']}.{i}",
                                          description=s["hull"].replace("_", " ").title()[:100],
                                          default=s.get("cid") == m.get("ship") and s.get("cid") is not None))
    ships.append(discord.SelectOption(label="Ashore", value=f"{m['id']}.none", emoji="🏠"))
    items = [NavSelect("crew_assign", ships, placeholder="Assign to a ship…", row=0),
             NavButton("crew_train", str(m["id"]), label=f"Train ({cost:,} XP)" if cost else "Top rank", emoji="🎓",
                       row=1, disabled=not cost or CREW.pool(c) < (cost or 0), style=discord.ButtonStyle.success),
             NavButton("crew_dismiss", str(m["id"]), label="Let go", emoji="👋", row=1,
                       style=discord.ButtonStyle.danger),
             NavButton("crew", label="All crew", emoji="👥", row=2)]
    return embed_screen(f"{emo} {m['name']}", "\n".join(lines), nav_view(*items), note, COLOR)


def _crew_go(interaction, build):
    bot = interaction.client
    c = bot.db.get(interaction.user.id)
    if not c:
        from cogs.menu import hub_screen  # imported here to avoid a circular import
        return show(interaction, lambda: hub_screen(bot, interaction.user))
    return show(interaction, lambda: build(c))


def _change(interaction, fn, after):
    bot = interaction.client
    c = bot.db.get(interaction.user.id)
    if not c:
        return _crew_go(interaction, crew_screen)
    ok, msg = fn(c)
    if ok:
        bot.db.save(c)
    return show(interaction, lambda: after(c, msg if ok else f"❌ {msg}"))


def _confirm(interaction, arg, find, yes, back, title, body):
    def build(c):
        x = find(c, arg)
        if not x:
            return crew_screen(c)
        view = nav_view(NavButton(yes, arg, label=f"Yes: {x['name']}"[:80], emoji="✅",
                                  style=discord.ButtonStyle.danger),
                        NavButton(back, arg, label="Never mind", emoji="⬅️"))
        return embed_screen(title.format(name=x["name"]), body(x), view, None, COLOR)
    return _crew_go(interaction, build)


@action("crew")
async def _crew(interaction, arg):
    await _crew_go(interaction, crew_screen)


@action("crew_sk")
async def _crew_sk(interaction, arg):
    await _crew_go(interaction, lambda c: sidekick_screen(c, arg))


@action("crew_m")
async def _crew_m(interaction, arg):
    await _crew_go(interaction, lambda c: member_screen(c, arg))


@action("crew_learn")
async def _crew_learn(interaction, arg):
    sid, _, node = arg.partition(".")
    await _change(interaction, lambda c: CREW.unlock(c, sid, node), lambda c, n: sidekick_screen(c, sid, n))


@action("crew_bring")
async def _crew_bring(interaction, arg):
    await _change(interaction, lambda c: CREW.set_active(c, arg), lambda c, n: sidekick_screen(c, arg, n))


@action("crew_skretrain")
async def _crew_skretrain(interaction, arg):
    await _confirm(interaction, arg, CREW.find_sidekick, "crew_skretrain_yes", "crew_sk", "🔄 Retrain {name}?",
                   lambda sk: f"Their board goes back to just their class license, and all **"
                              f"{CREW.sidekick_spent(sk):,} crew XP** spent on it comes back to your pool. You must be "
                              "docked.")


@action("crew_skretrain_yes")
async def _crew_skretrain_yes(interaction, arg):
    await _change(interaction, lambda c: CREW.retrain(c, arg), lambda c, n: sidekick_screen(c, arg, n))


@action("crew_skdismiss")
async def _crew_skdismiss(interaction, arg):
    await _confirm(interaction, arg, CREW.find_sidekick, "crew_skdismiss_yes", "crew_sk", "👋 Let {name} go?",
                   lambda sk: f"**{sk['name']}** leaves for good. The crew XP spent on them comes back to your pool.")


@action("crew_skdismiss_yes")
async def _crew_skdismiss_yes(interaction, arg):
    await _change(interaction, lambda c: CREW.dismiss_sidekick(c, arg), crew_screen)


@action("crew_assign")
async def _crew_assign(interaction, arg):
    cid, _, idx = arg.partition(".")
    await _change(interaction, lambda c: CREW.assign(c, cid, None if idx == "none" else idx),
                  lambda c, n: member_screen(c, cid, n))


@action("crew_train")
async def _crew_train(interaction, arg):
    await _change(interaction, lambda c: CREW.train(c, arg), lambda c, n: member_screen(c, arg, n))


@action("crew_dismiss")
async def _crew_dismiss(interaction, arg):
    await _confirm(interaction, arg, CREW.find_crew, "crew_dismiss_yes", "crew_m", "👋 Let {name} go?",
                   lambda m: f"**{m['name']}** leaves your ship crew for good. The crew XP spent on their ranks comes "
                             "back to your pool.")


@action("crew_dismiss_yes")
async def _crew_dismiss_yes(interaction, arg):
    await _change(interaction, lambda c: CREW.dismiss_crew(c, arg), crew_screen)


class CrewCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot


async def setup(bot):
    await bot.add_cog(CrewCog(bot))
