"""/create, /profile and /delete: character setup with Discord menus, buttons and forms."""
import discord
from discord import app_commands
from discord.ext import commands

from game.character import Character, xp_to_next
from game.data import ABILITIES, CLASSES
from game.skilltree import TREE


def profile_embed(c: Character, user: discord.abc.User | None = None) -> discord.Embed:
    info = c.class_info
    s = c.stats()
    e = discord.Embed(title=f"{info['emoji']} {c.name}", description=f"Level {c.level} {info['name']}",
                      color=discord.Color.gold())
    if user:
        e.set_thumbnail(url=user.display_avatar.url)
    e.add_field(name="Stats", value=(
        f"❤️ HP **{s['hp']}**\n💪 STR **{s['str']}**\n🔮 MAG **{s['mag']}**\n"
        f"🛡️ DEF **{s['def']}**\n💨 SPD **{s['spd']}**"), inline=True)
    e.add_field(name="Progress", value=(
        f"XP {c.xp}/{xp_to_next(c.level)}\nAP **{c.ap}**\nGold {c.gold}\n"
        f"Grid nodes {len(c.unlocked)}/{len(TREE.nodes)}"), inline=True)
    abilities = ", ".join(ABILITIES[a]["name"] for a in c.abilities()) or "Attack only"
    e.add_field(name="Abilities", value=abilities, inline=False)
    passives = [TREE.nodes[n]["name"] for n in sorted(c.unlocked) if TREE.nodes[n].get("passive")]
    if passives:
        e.add_field(name="Passives", value=", ".join(passives), inline=False)
    return e


class NameModal(discord.ui.Modal, title="Name your hero"):
    hero_name = discord.ui.TextInput(label="Character name", min_length=2, max_length=24)

    def __init__(self, bot, class_id: str):
        super().__init__()
        self.bot = bot
        self.class_id = class_id

    async def on_submit(self, interaction: discord.Interaction):
        if self.bot.db.get(interaction.user.id):
            await interaction.response.send_message("You already have a character.", ephemeral=True)
            return
        c = Character.new(interaction.user.id, str(self.hero_name.value).strip(), self.class_id)
        self.bot.db.save(c)
        from cogs.menu import hub_screen  # imported here to avoid a circular import
        note = (f"🎉 **{c.name}** the {c.class_info['name']} is ready! You have **{c.ap} AP**. "
                "Open the 🗺️ Skill Grid to spend it, then ⚔️ Fight!")
        await interaction.response.edit_message(**hub_screen(self.bot, interaction.user, note))


class ClassSelect(discord.ui.Select):
    def __init__(self):
        options = [discord.SelectOption(label=c["name"], value=cid, emoji=c["emoji"], description=c["description"][:100])
                   for cid, c in CLASSES.items()]
        super().__init__(placeholder="Choose your starting class…", options=options)

    async def callback(self, interaction: discord.Interaction):
        view: CreateView = self.view
        view.class_id = self.values[0]
        info = CLASSES[view.class_id]
        b = info["base"]
        start = info["start_node"]
        e = discord.Embed(title=f"{info['emoji']} {info['name']}", description=info["description"],
                          color=discord.Color.blurple())
        e.add_field(name="Base stats", value=f"HP {b['hp']} · STR {b['str']} · MAG {b['mag']} · DEF {b['def']} · SPD {b['spd']}")
        e.add_field(name="Starting node", value=f"{TREE.nodes[start]['name']} ({TREE.region_label(start)})", inline=False)
        e.set_footer(text="You can still reach every region of the skill grid. Your class only sets where you start.")
        view.confirm.disabled = False
        await interaction.response.edit_message(embed=e, view=view)


class CreateView(discord.ui.View):
    def __init__(self, bot, owner_id: int):
        super().__init__(timeout=300)
        self.bot = bot
        self.owner_id = owner_id
        self.class_id: str | None = None
        self.add_item(ClassSelect())

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.user.id == self.owner_id

    @discord.ui.button(label="Confirm & name", emoji="✅", style=discord.ButtonStyle.success, disabled=True, row=1)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(NameModal(self.bot, self.class_id))

    @discord.ui.button(label="Back", emoji="⬅️", style=discord.ButtonStyle.secondary, row=1)
    async def back(self, interaction: discord.Interaction, button: discord.ui.Button):
        from cogs.menu import hub_screen
        await interaction.response.edit_message(**hub_screen(self.bot, interaction.user))


class ConfirmDeleteView(discord.ui.View):
    def __init__(self, bot, owner_id: int):
        super().__init__(timeout=60)
        self.bot = bot
        self.owner_id = owner_id

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.user.id == self.owner_id

    @discord.ui.button(label="Yes, delete my character", style=discord.ButtonStyle.danger)
    async def yes(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.bot.db.delete(interaction.user.id)
        await interaction.response.edit_message(content="Character deleted. Use `/create` to start again.", view=None)

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def no(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content="Cancelled.", view=None)


class CharacterCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="create", description="Create your RPG character")
    async def create(self, interaction: discord.Interaction):
        if self.bot.db.get(interaction.user.id):
            await interaction.response.send_message("You already have a character. See `/profile`.", ephemeral=True)
            return
        await interaction.response.send_message("Pick a starting class:", view=CreateView(self.bot, interaction.user.id),
                                                ephemeral=True)

    @app_commands.command(name="profile", description="Show your character, or another player's")
    async def profile(self, interaction: discord.Interaction, player: discord.User | None = None):
        target = player or interaction.user
        c = self.bot.db.get(target.id)
        if not c:
            await interaction.response.send_message(f"{target.display_name} has no character yet. Use `/create`.",
                                                    ephemeral=True)
            return
        await interaction.response.send_message(embed=profile_embed(c, target))

    @app_commands.command(name="delete", description="Delete your character and start over")
    async def delete(self, interaction: discord.Interaction):
        if not self.bot.db.get(interaction.user.id):
            await interaction.response.send_message("You don't have a character.", ephemeral=True)
            return
        await interaction.response.send_message("Are you sure? This can't be undone.",
                                                view=ConfirmDeleteView(self.bot, interaction.user.id), ephemeral=True)


async def setup(bot):
    await bot.add_cog(CharacterCog(bot))
