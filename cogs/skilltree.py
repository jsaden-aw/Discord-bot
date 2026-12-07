"""/skilltree: see where you are on the grid and unlock linked nodes."""
import discord
from discord import app_commands
from discord.ext import commands

from game.character import Character
from game.skilltree import TREE

KIND_ICON = {"stat": "📈", "ability": "✴️", "passive": "🌀", "bridge": "🌉"}


def tree_embed(c: Character) -> discord.Embed:
    e = discord.Embed(title=f"🗺️ {c.name}'s Skill Grid",
                      description=f"**{c.ap} AP** to spend · {len(c.unlocked)}/{len(TREE.nodes)} nodes unlocked",
                      color=discord.Color.teal())
    for region_id, region in TREE.regions.items():
        owned = [n for n in sorted(c.unlocked) if TREE.nodes[n]["region"] == region_id]
        if owned:
            e.add_field(name=f"{region['emoji']} {region['name']}",
                        value="\n".join(f"✅ {TREE.nodes[n]['name']}" for n in owned), inline=True)
    frontier = TREE.available(c.unlocked)
    lines = [f"{KIND_ICON[TREE.nodes[n]['kind']]} **{TREE.nodes[n]['name']}** ({TREE.cost(n)} AP) "
             f"{TREE.region_label(n)}\n  ↳ {TREE.describe(n)}" for n in frontier]
    e.add_field(name="Can unlock next", value="\n".join(lines)[:1024] or "Nothing. You own the whole grid!",
                inline=False)
    e.set_footer(text="📈 stat  ✴️ ability  🌀 passive  🌉 bridge to another region")
    return e


class UnlockSelect(discord.ui.Select):
    def __init__(self, c: Character):
        options = []
        for n in TREE.available(c.unlocked)[:25]:  # Discord allows 25 options per menu
            node = TREE.nodes[n]
            affordable = c.ap >= TREE.cost(n)
            options.append(discord.SelectOption(
                label=f"{node['name']} ({TREE.cost(n)} AP)"[:100], value=n,
                description=TREE.describe(n)[:100], emoji=KIND_ICON[node["kind"]] if affordable else "🔒"))
        super().__init__(placeholder="Unlock a node…", options=options or
                         [discord.SelectOption(label="Nothing available", value="none")],
                         disabled=not options)

    async def callback(self, interaction: discord.Interaction):
        view: SkillTreeView = self.view
        c = view.bot.db.get(interaction.user.id)
        ok, msg = c.unlock(self.values[0])
        if ok:
            view.bot.db.save(c)
        new_view = SkillTreeView(view.bot, c)
        await interaction.response.edit_message(content=("✅ " if ok else "❌ ") + msg, embed=tree_embed(c), view=new_view)


class SkillTreeView(discord.ui.View):
    def __init__(self, bot, c: Character):
        super().__init__(timeout=300)
        self.bot = bot
        self.owner_id = c.user_id
        self.add_item(UnlockSelect(c))

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.user.id == self.owner_id


class SkillTreeCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="skilltree", description="View your skill grid and spend AP")
    async def skilltree(self, interaction: discord.Interaction):
        c = self.bot.db.get(interaction.user.id)
        if not c:
            await interaction.response.send_message("Create a character first with `/create`.", ephemeral=True)
            return
        await interaction.response.send_message(embed=tree_embed(c), view=SkillTreeView(self.bot, c), ephemeral=True)


async def setup(bot):
    await bot.add_cog(SkillTreeCog(bot))
