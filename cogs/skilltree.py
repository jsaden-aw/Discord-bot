"""Skill grid screen: a drawn map of the grid plus a menu to unlock nodes."""
import discord
from discord import app_commands
from discord.ext import commands

from game.character import Character
from game.render import render_grid
from game.skilltree import TREE

KIND_ICON = {"stat": "📈", "ability": "✴️", "passive": "🌀", "bridge": "🌉"}


def grid_screen(bot, c: Character, note: str | None = None, back: bool = True) -> dict:
    """Everything needed to show the grid screen. Use it as **kwargs for send/edit."""
    frontier = TREE.available(c.unlocked)
    e = discord.Embed(title=f"🗺️ {c.name}'s Skill Grid",
                      description=f"**{c.ap} AP** to spend · {len(c.unlocked)}/{len(TREE.nodes)} nodes unlocked\n"
                                  "Glowing nodes are next to ones you own. Pick one below to unlock it.",
                      color=discord.Color.teal())
    lines = [f"{KIND_ICON[TREE.nodes[n]['kind']]} **{TREE.nodes[n]['name']}** · {TREE.cost(n)} AP · {TREE.describe(n)}"
             for n in frontier]
    if lines:
        e.add_field(name="Can unlock next", value="\n".join(lines)[:1024], inline=False)
    e.set_image(url="attachment://grid.png")
    file = discord.File(render_grid(c.unlocked, f"{c.name} - Skill Grid"), filename="grid.png")
    return {"content": note, "embed": e, "view": SkillTreeView(bot, c, back), "attachments": [file]}


class UnlockSelect(discord.ui.Select):
    def __init__(self, c: Character):
        options = []
        for n in TREE.available(c.unlocked)[:25]:  # Discord allows 25 options per menu
            node = TREE.nodes[n]
            affordable = c.ap >= TREE.cost(n)
            options.append(discord.SelectOption(
                label=f"{node['name']} ({TREE.cost(n)} AP)"[:100], value=n,
                description=TREE.describe(n)[:100], emoji=KIND_ICON[node["kind"]] if affordable else "🔒"))
        super().__init__(placeholder="Unlock a node…", row=0, options=options or
                         [discord.SelectOption(label="Nothing available", value="none")],
                         disabled=not options)

    async def callback(self, interaction: discord.Interaction):
        view: SkillTreeView = self.view
        c = view.bot.db.get(interaction.user.id)
        ok, msg = c.unlock(self.values[0])
        if ok:
            view.bot.db.save(c)
        await interaction.response.edit_message(**grid_screen(view.bot, c, ("✅ " if ok else "❌ ") + msg, view.back))


class SkillTreeView(discord.ui.View):
    def __init__(self, bot, c: Character, back: bool = True):
        super().__init__(timeout=600)
        self.bot = bot
        self.owner_id = c.user_id
        self.back = back
        self.add_item(UnlockSelect(c))
        if not back:
            self.remove_item(self.back_button)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.user.id == self.owner_id

    @discord.ui.button(label="Back to menu", emoji="⬅️", style=discord.ButtonStyle.secondary, row=1)
    async def back_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        from cogs.menu import hub_screen
        await interaction.response.edit_message(**hub_screen(self.bot, interaction.user))


class SkillTreeCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="skilltree", description="View your skill grid and spend AP")
    async def skilltree(self, interaction: discord.Interaction):
        c = self.bot.db.get(interaction.user.id)
        if not c:
            await interaction.response.send_message("Create a character first with `/play`.", ephemeral=True)
            return
        screen = grid_screen(self.bot, c)
        screen["files"] = screen.pop("attachments")
        await interaction.response.send_message(**{k: v for k, v in screen.items() if v is not None}, ephemeral=True)


async def setup(bot):
    await bot.add_cog(SkillTreeCog(bot))
