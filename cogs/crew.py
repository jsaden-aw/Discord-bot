"""👥 The Crew screens: hire crew, train them with crew XP, and give them ship posts."""
import discord
from discord.ext import commands

from cogs.common import NavButton, image_screen, NavSelect, action, embed_screen, nav_view, show
from game import crew as CREW
from game.render import render_grid

COLOR = discord.Color.from_rgb(120, 200, 160)


def _pct(v: float) -> str:
    return f"{v * 100:+.0f}%" if abs(v) < 1 else f"{v:+g}"


def _bonus_text(bonus: dict) -> str:
    names = {"weapon_dmg": "weapon damage", "ship_acc": "ACC", "armor_pct": "armor", "shield_pct": "shields",
             "ship_cap": "capacitor", "ship_eva": "EVA", "camp_dodge": "gate-camp dodge", "warp_speed": "warp speed",
             "scan_strength": "scan strength", "mining_yield": "mining yield", "cargo_bonus": "cargo"}
    out = []
    for k, v in bonus.items():
        out.append(f"{v * 100:+.1f}% {names.get(k, k)}".replace(".0%", "%") if v < 1 and k not in ("ship_acc", "ship_eva", "ship_cap")
                   else f"{v:+.1f} {names.get(k, k)}".replace(".0 ", " "))
    return ", ".join(out) or "nothing"


def crew_screen(c, note: str | None = None) -> dict:
    ms = CREW.members(c)
    lines = ["Crew fight beside you **on foot** (they fill empty party slots: real players always come first) and "
             "each can man one **post on your ship**. They never die: down in a lost fight, in the pod when your "
             "ship goes.",
             f"Whenever you earn SP, LP or PP, **{CREW.XP_SHARE:.0%} extra** goes into your crew XP pool. Spend it "
             f"on any crew member's training. Each one specialises in up to **{CREW.MAX_LANES} branches** of their Crew "
             f"board, so build a few specialists and swap them in: up to **{CREW.ON_DUTY} are on duty** (they fight and "
             f"man posts), the rest wait on the 🪑 bench.", "",
             f"🎓 **Crew XP: {CREW.pool(c):,}**", ""]
    if not ms and not CREW.can_hire(c):
        lines.append("You have no crew yet. Your first one joins you in the 👥 **Hands on Deck** story: talk to "
                     "**Hollis Brandt** at Port Calder (after Juno's Last Run).")
    elif not ms:
        lines.append("You have no crew yet. Hire someone at any station.")
    for m in ms:
        nxt = CREW.next_level_in(m)
        lines.append(f"👤 **{m['name']}** · {CREW.describe(m)}" + (f" · next level in {nxt:,} XP" if nxt else ""))
    cost = CREW.hire_cost(c)
    items = []
    if ms:
        opts = [discord.SelectOption(label=m["name"], value=str(m["id"]), description=CREW.describe(m)[:100], emoji="👤")
                for m in ms]
        items.append(NavSelect("crew_open", opts, placeholder="Open a crew member…", row=0))
    if cost is not None and not CREW.can_hire(c):
        from game import quests as Q
        lines.append("-# 🔒 Hiring more crew opens when you finish 👥 **Hands on Deck** (Hollis Brandt, Port Calder).")
        items.append(NavButton("quest", CREW.QUEST, label="Hands on Deck (story)", emoji="📖", row=1,
                               style=discord.ButtonStyle.success if Q.state(c, CREW.QUEST) else
                               discord.ButtonStyle.secondary))
    elif cost is not None:
        items.append(NavButton("crew_hire", label=f"Hire crew ({cost:,} Cr)", emoji="➕", row=1,
                               style=discord.ButtonStyle.success, disabled=not c.docked or c.gold < cost))
        if not c.docked:
            lines.append("-# Dock at a station to hire.")
    else:
        lines.append(f"-# Your crew is full ({CREW.MAX_CREW}).")
    items.append(NavButton("hub", label="Back", emoji="⬅️", row=1))
    return embed_screen("👥 Crew", "\n".join(lines), nav_view(*items), note, COLOR)


def member_screen(c, crew_id, note: str | None = None) -> dict:
    m = CREW.find(c, crew_id)
    if not m:
        return crew_screen(c, note)
    you = c.stats()
    st = CREW.foot_stats(you, m)
    nxt = CREW.next_level_in(m)
    lines = [f"**Level {CREW.level(m)}**" + (f" · next level in {nxt:,} crew XP" if nxt else " · top level")
             + f" · 🎓 pool: **{CREW.pool(c):,} crew XP**", "",
             "**On foot** (a share of your stats):",
             f"HP {st['hp']:,} · ATK {st['str']:,} · TECH {st['mag']:,} · DEF {st['def']:,} · SPD {st['spd']} · "
             f"CRIT {st.get('crit', 0)}% · ACC {st.get('acc', 0)}% · EVA {st.get('eva', 0)}%", ""]
    post = m.get("post")
    if not CREW.on_duty(m):
        lines.append("**🪑 On the bench:** they don't fight or man a post until you put them on duty.")
    elif post:
        name, emo, _, what = CREW.POSTS[post]
        lines.append(f"**Ship post:** {emo} {name} ({what}): {_bonus_text(CREW.post_bonus(m))}")
    else:
        lines.append("**Ship post:** none. Give them one below.")
    ln = CREW.lanes(m)
    lines += ["", "**🗺️ Crew board** (top right: on foot · bottom left: ship posts). Each branch: skill → advanced skill → "
                  "capstone. A post's capstone counts as 3 ranks of that post.",
              f"**Branches: {len(ln)}/{CREW.MAX_LANES}**" + (f" ({', '.join(CREW.lane_name(r) for r in ln)})" if ln else
                                                         ": pick up to 3 to specialise in.")
              + (" 🔄 Retrain to change them." if len(ln) >= CREW.MAX_LANES else "")]
    for bid, reg in CREW.CREW_TREE.regions.items():
        chain = [bid, f"{bid}_2", f"{bid}_cap"]
        dots = " ".join(("★" if CREW.rank(m, n) else "☆") if CREW.ranks_of(n) == 1 else
                        f"{CREW.rank(m, n)}/{CREW.ranks_of(n)}" for n in chain)
        lines.append(f"{reg['emoji']} {reg['name']}: {dots}")
    train = []
    for node in CREW.open_nodes(m):
        n = CREW.CREW_TREE.nodes[node]
        cost = CREW.train_cost(m, node)
        nxt = CREW.rank(m, node) + 1
        label = n["name"] + (f" → rank {nxt}" if CREW.ranks_of(node) > 1 else " (capstone)")
        train.append(discord.SelectOption(label=f"{label} ({cost:,} XP)"[:100], value=f"{m['id']}.{node}",
                                          description=n["desc"][:100], emoji=CREW.NODES[node][1]))
    posts = [discord.SelectOption(label=f"{v[0]}: {v[3]}"[:100], value=f"{m['id']}.{k}", emoji=v[1],
                                  description=("now" if post == k else
                                               next((f"replaces {o['name']}" for o in CREW.members(c)
                                                     if o.get("post") == k), "free"))[:100])
             for k, v in CREW.POSTS.items()]
    posts.append(discord.SelectOption(label="No post", value=f"{m['id']}.none", emoji="➖"))
    items = [NavSelect("crew_train", train[:25], placeholder="Train on the crew board…", row=0) if train else None,
             NavSelect("crew_post", posts, placeholder="Ship post…", row=1) if CREW.on_duty(m) else None,
             NavButton("crew", label="All crew", emoji="👥", row=2),
             NavButton("crew_duty", f"{m['id']}.{'off' if CREW.on_duty(m) else 'on'}",
                       label="Bench them" if CREW.on_duty(m) else "Put on duty", emoji="🪑" if CREW.on_duty(m) else "🟢",
                       row=2, disabled=not CREW.on_duty(m) and len(CREW.duty(c)) >= CREW.ON_DUTY),
             NavButton("crew_retrain", str(m["id"]), label="Retrain", emoji="🔄", row=2, disabled=not ln),
             NavButton("crew_dismiss", str(m["id"]), label="Dismiss", emoji="👋", row=2,
                       style=discord.ButtonStyle.danger)]
    png = render_grid(CREW.owned(m), f"{m['name']} · Crew board", full=True, tree=CREW.CREW_TREE)
    return image_screen(png, nav_view(*[i for i in items if i]), note=note,
                        text=(f"## 👤 {m['name']}\n" + "\n".join(lines))[:2000], filename="crew.png")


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


@action("crew")
async def _crew(interaction, arg):
    await _crew_go(interaction, crew_screen)


@action("crew_open")
async def _crew_open(interaction, arg):
    await _crew_go(interaction, lambda c: member_screen(c, arg))


@action("crew_hire")
async def _crew_hire(interaction, arg):
    await _change(interaction, CREW.hire, crew_screen)


@action("crew_train")
async def _crew_train(interaction, arg):
    cid, _, node = arg.partition(".")
    await _change(interaction, lambda c: CREW.train(c, cid, node), lambda c, n: member_screen(c, cid, n))


@action("crew_post")
async def _crew_post(interaction, arg):
    cid, _, post = arg.partition(".")
    await _change(interaction, lambda c: CREW.set_post(c, cid, None if post == "none" else post),
                  lambda c, n: member_screen(c, cid, n))


@action("crew_duty")
async def _crew_duty(interaction, arg):
    cid, _, on = arg.partition(".")
    await _change(interaction, lambda c: CREW.set_duty(c, cid, on == "on"), lambda c, n: member_screen(c, cid, n))


@action("crew_retrain")
async def _crew_retrain(interaction, arg):
    def build(c):
        m = CREW.find(c, arg)
        if not m:
            return crew_screen(c)
        view = nav_view(NavButton("crew_retrain_yes", arg, label=f"Yes, retrain {m['name']}"[:80], emoji="🔄",
                                  style=discord.ButtonStyle.danger),
                        NavButton("crew_open_btn", arg, label="Keep their training", emoji="⬅️"))
        return embed_screen(f"🔄 Retrain {m['name']}?", f"Their whole Crew board is wiped and "
                            f"**{CREW.RETRAIN_REFUND:.0%}** of the crew XP spent on it comes back to your pool (the rest "
                            f"is lost, and their level drops to match). Then pick up to {CREW.MAX_LANES} new branches. "
                            "You must be docked.", view, None, COLOR)
    await _crew_go(interaction, build)


@action("crew_retrain_yes")
async def _crew_retrain_yes(interaction, arg):
    await _change(interaction, lambda c: CREW.retrain(c, arg), lambda c, n: member_screen(c, arg, n))


@action("crew_dismiss")
async def _crew_dismiss(interaction, arg):
    def build(c):
        m = CREW.find(c, arg)
        if not m:
            return crew_screen(c)
        view = nav_view(NavButton("crew_dismiss_yes", arg, label=f"Yes, dismiss {m['name']}"[:80], emoji="👋",
                                  style=discord.ButtonStyle.danger),
                        NavButton("crew_open_btn", arg, label="Keep them", emoji="⬅️"))
        return embed_screen(f"👋 Dismiss {m['name']}?", f"**{m['name']}** (level {CREW.level(m)}) leaves for good, and "
                            f"the {m.get('spent', 0):,} crew XP spent on them is lost.", view, None, COLOR)
    await _crew_go(interaction, build)


@action("crew_open_btn")
async def _crew_open_btn(interaction, arg):
    await _crew_go(interaction, lambda c: member_screen(c, arg))


@action("crew_dismiss_yes")
async def _crew_dismiss_yes(interaction, arg):
    await _change(interaction, lambda c: CREW.dismiss(c, arg), crew_screen)


class CrewCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot


async def setup(bot):
    await bot.add_cog(CrewCog(bot))
