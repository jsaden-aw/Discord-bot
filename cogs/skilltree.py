"""Skill grid screen: a drawn map of the grid plus a menu to unlock nodes."""
import discord
from discord import app_commands
from discord.ext import commands

from cogs.common import NavButton, action, class_color, embed_screen, image_screen, nav_view, show
from game.character import Character
from game.describe import ability_text, node_text
from game.render import render_grid
from game.data import CLASSES, STARTER_CLASSES
from game.skilltree import TREE

def _blurb(n: str) -> str:
    """One menu line on a node: stats/passive as before, and for an ability its first sentence (what it hits)."""
    abilities = TREE.node_abilities(n)
    if not abilities:
        return TREE.describe(n)
    first = ability_text(abilities[0]).replace("**", "").split("\n")[0]
    return (TREE.describe(n).split("Abilit")[0] + first)[:100]


KIND_ICON = {"stat": "📈", "ability": "✴️", "passive": "🌀", "keystone": "🏅"}


def grid_screen(bot, c: Character, note: str | None = None, back: bool = True, full: bool = False) -> dict:
    """Everything needed to show the skill board. Use it as **kwargs for edit (for_send() for send)."""
    held = [TREE.nodes[n] for n in sorted(c.unlocked & TREE.keystones)]
    licenses = ", ".join(f"{TREE.regions[k['region']]['emoji']} {k['short']}" for k in held)
    text = (f"**{c.sp:,} SP** (skill points) to spend · {len(c.unlocked)}/{len(TREE.nodes)} nodes · "
            f"class licenses **{len(held)}/{TREE.max_keystones}** ({licenses})\n"
            "-# SP comes from missions on foot (merc contracts, guild runs). Every SP you spend here also raises your "
            "**level** (your class's stat growth). Unspent SP is lost if you die, unless your clone is insured. "
            "Glowing nodes connect to ones you own: pick one from the menu to see exactly what it gives, then "
            "unlock it. 🏅 Class licenses sit on the rim of the "
            "board and give a passive and 2 abilities, and open a wing of extra nodes behind them. "
            f"You can hold {TREE.max_keystones}.")
    items = [UnlockSelect(back, c),
             NavButton("grid", "" if full else "full", label="Zoom in" if full else "Whole board",
                       emoji="🔍" if full else "🗺️", row=1),
             NavButton("statguide", label="Stats & statuses", emoji="📘", row=1),
             NavButton("web", label="Open in browser", emoji="🌐", style=discord.ButtonStyle.primary, row=1),
             NavButton("prio", label="My abilities", emoji="⚔️", row=2),
             NavButton("respec", label="Reset board", emoji="♻️", row=2),
             NavButton("ship_board", label="License board", emoji="🚀", row=2)]
    if back:
        items.append(NavButton("hub", label="Back to station", emoji="⬅️", row=2))
    return image_screen(render_grid(c.unlocked, f"{c.name} · Skill Board", full=full), nav_view(*items),
                        note=note, text=text, color=class_color(c.class_info), filename="grid.png")


WEB_PAGES = {"skill": ("🧠", "Skill board"), "licenses": ("🚀", "License board"), "map": ("🌌", "Star map"),
             "profile": ("🪪", "Pilot profile"), "professions": ("🛠️", "Profession boards"),
             "ships": ("📖", "Ship catalog"), "trade": ("📈", "Trade routes"), "crafting": ("🏭", "Crafting tree"),
             "structures": ("🏰", "Structures dashboard"), "leaders": ("🏆", "Leaderboards"),
             "station": ("🛰️", "Station"), "market": ("📈", "Market"), "fitting": ("🛸", "Hangar & fitting"), "crew": ("👥", "Crew"),
             "assets": ("📋", "All my stuff"), "auto": ("🤖", "AFK & daily")}


async def send_browser_link(bot, interaction: discord.Interaction, page: str = "skill"):
    """Reply (privately) with a one-time login link to one of the browser pages."""
    page = page.replace("prof-", "prof:", 1) if page.startswith("prof-") else page  # button ids can't hold ":"
    base = "professions" if page.startswith("prof:") else page  # prof:<id> opens that profession's board
    emoji, label = WEB_PAGES.get(base, WEB_PAGES["skill"])
    url = bot.web.login_link(interaction.user.id, page if base in WEB_PAGES else "skill")
    text = (f"🌐 **Your {label.lower()} in the browser.** The tabs at the top switch between your station, the market, "
            "ship fitting, the boards, the Star map, your profile, ships, trade routes, crafting, structures and "
            "leaderboards: you can trade and refit right there. This link is just for you: it works once and expires in "
            "10 minutes, and keeps you logged in on that browser for a week. Don't share it.")
    view = discord.ui.View()
    view.add_item(discord.ui.Button(label=f"Open {label.lower()}", emoji=emoji, url=url))
    try:
        await interaction.response.send_message(text, view=view, ephemeral=True)
    except discord.HTTPException:
        # Discord can refuse some addresses for link buttons; a plain link always works.
        await interaction.response.send_message(f"{text}\n{url}", ephemeral=True)


def respec_screen(c: Character, note: str | None = None) -> dict:
    cost = c.respec_cost()
    start = CLASSES[c.cls]["keystone"]
    refund = c.board_paid()
    body = (f"Wipe your whole skill board and start again from one of the four starting classes.\n\n"
            f"♻️ Cost: **{cost:,} Cr** (you have {c.gold:,})\n"
            f"🧠 Refund: **{refund:,} SP** (everything you spent, as pending SP on top of your {c.sp:,})\n"
            "Your level, gear, credits and ship stay. Pick the class to restart as:")
    items = [NavButton("respec_go", k, label=f"{v['name']}", emoji=v.get("emoji"),
                       style=discord.ButtonStyle.danger, disabled=c.gold < cost, row=0)
             for k, v in STARTER_CLASSES.items()]
    items.append(NavButton("grid", label="Cancel", emoji="⬅️", row=1))
    return embed_screen("♻️ Reset skill board", body, nav_view(*items), note)


@action("respec")
async def _respec(interaction: discord.Interaction, arg: str):
    c = interaction.client.db.get(interaction.user.id)
    if not c:
        return await interaction.response.send_message("You don't have a character. Press **Play**.", ephemeral=True)
    await show(interaction, lambda: respec_screen(c))


@action("respec_go")
async def _respec_go(interaction: discord.Interaction, arg: str):
    bot = interaction.client
    c = bot.db.get(interaction.user.id)
    if not c:
        return await interaction.response.send_message("You don't have a character. Press **Play**.", ephemeral=True)
    ok, msg = c.respec(arg)
    if not ok:
        return await show(interaction, lambda: respec_screen(c, "❌ " + msg))
    bot.db.save(c)
    await show(interaction, lambda: grid_screen(bot, c, "✅ " + msg))


@action("web")
async def _web(interaction: discord.Interaction, arg: str):
    await send_browser_link(interaction.client, interaction, arg or "skill")


class UnlockSelect(discord.ui.DynamicItem[discord.ui.Select], template=r"neb:unlock:(?P<back>[01])"):
    """The unlock menu. Like NavButton, it keeps working after the bot restarts."""

    def __init__(self, back: bool, c: Character | None = None):
        options = []
        # Discord allows 25 options per menu: licenses, abilities and passives first, then stats
        for n in (sorted(TREE.available(c.unlocked), key=lambda n: -c.node_price(n))[:25] if c else []):
            node = TREE.nodes[n]
            affordable = c.sp >= c.node_price(n)
            options.append(discord.SelectOption(
                label=(f"{node['name']} ({c.node_price(n):,} SP" + (", 3rd license" if c.price_note(n) else "")
                       + ")")[:100], value=n,
                description=_blurb(n), emoji=KIND_ICON[node["kind"]] if affordable else "🔒"))
        super().__init__(discord.ui.Select(
            custom_id=f"neb:unlock:{int(back)}", placeholder="Unlock a license node…", row=0,
            options=options or [discord.SelectOption(label="Nothing available", value="none")],
            disabled=c is not None and not options))
        self.back = back

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Select, match):
        return cls(match["back"] == "1")

    async def callback(self, interaction: discord.Interaction):
        bot = interaction.client
        c = bot.db.get(interaction.user.id)
        if not c:
            return await interaction.response.send_message("You don't have a character. Press **Play**.",
                                                           ephemeral=True)
        node_id = self.item.values[0]
        if node_id not in TREE.nodes:
            return await show(interaction, lambda: grid_screen(bot, c, back=self.back))
        await show(interaction, lambda: node_screen(c, node_id))


def node_screen(c: Character, node_id: str, note: str | None = None) -> dict:
    """One skill board node in full, with an Unlock button."""
    node = TREE.nodes[node_id]
    owned = node_id in c.unlocked
    ok, why = TREE.can_unlock(node_id, c.unlocked, c.sp, c.node_price(node_id))
    body = node_text(node_id, c.unlocked, c.node_price(node_id), c.price_note(node_id)) + f"\n\n🧠 You have **{c.sp:,} SP**."
    if owned:
        body += " ✅ You own this node."
    elif not ok:
        body += f" ❌ {why.replace('AP', 'SP')}"
    unlock = NavButton("node_unlock", node_id, label=f"Unlock for {c.node_price(node_id):,} SP", emoji="🔓",
                       style=discord.ButtonStyle.success, disabled=owned or not ok)
    view = nav_view(unlock, NavButton("grid", label="Back to board", emoji="🗺️"),
                    NavButton("prio", label="My abilities", emoji="⚔️"))
    return embed_screen(f"{KIND_ICON.get(node['kind'], '')} {node['name']}", body, view, note,
                        class_color(c.class_info))


@action("node_unlock")
async def _node_unlock(interaction: discord.Interaction, arg: str):
    bot = interaction.client
    c = bot.db.get(interaction.user.id)
    if not c:
        return await interaction.response.send_message("You don't have a character. Press **Play**.", ephemeral=True)
    if arg not in TREE.nodes:
        return await show(interaction, lambda: grid_screen(bot, c))
    ok, msg = c.unlock(arg)
    if ok:
        bot.db.save(c)
        return await show(interaction, lambda: grid_screen(bot, c, "✅ " + msg))
    await show(interaction, lambda: node_screen(c, arg, "❌ " + msg))


class SkillTreeCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="skilltree", description="View your skill board and spend SP")
    async def skilltree(self, interaction: discord.Interaction):
        c = self.bot.db.get(interaction.user.id)
        if not c:
            await interaction.response.send_message("Create a character first with `/play`.", ephemeral=True)
            return
        await show(interaction, lambda: grid_screen(self.bot, c, back=False), new=True)


async def setup(bot):
    bot.add_dynamic_items(UnlockSelect)
    await bot.add_cog(SkillTreeCog(bot))
