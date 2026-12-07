"""The button-driven game UI.

- An admin runs /setup_panel once to post a permanent Game Panel with a Play button.
- Clicking Play (or typing /play) opens a private menu only that player can see.
- Every screen after that is buttons and menus. No more typing needed.
"""
import discord
from discord import app_commands
from discord.ext import commands

from cogs.character import CreateView, profile_embed
from cogs.skilltree import grid_screen

HOW_TO_PLAY = (
    "**1. Create a hero.** Pick a class. It decides where you start on the skill grid.\n"
    "**2. Fight.** Press ⚔️ to open a battle lobby in the channel. Friends press **Join**, "
    "then the battle plays itself out.\n"
    "**3. Level up.** Wins give XP and gold. Every level gives **3 AP**.\n"
    "**4. Grow.** Spend AP on the 🗺️ skill grid. You can unlock any node linked to one you own, "
    "and bridges let you cross into other classes' regions.\n\n"
    "📈 stat (1 AP) · ✴️ ability (2 AP) · 🌀 passive (3 AP) · 🌉 bridge (3 AP)"
)


def hub_screen(bot, user: discord.abc.User, note: str | None = None) -> dict:
    """The main menu. Returns kwargs for edit_message / send_message."""
    c = bot.db.get(user.id)
    if not c:
        e = discord.Embed(title="⚔️ Welcome, adventurer!",
                          description="You don't have a hero yet. Press **Create Character** to begin.",
                          color=discord.Color.blurple())
        return {"content": note, "embed": e, "view": NewPlayerView(bot, user.id), "attachments": []}
    e = profile_embed(c, user)
    e.set_footer(text="Use the buttons below to play")
    return {"content": note, "embed": e, "view": HubView(bot, user.id), "attachments": []}


def _for_send(screen: dict) -> dict:
    """send_message takes files= rather than attachments=, and no None values."""
    screen = dict(screen)
    files = screen.pop("attachments", [])
    if files:
        screen["files"] = files
    return {k: v for k, v in screen.items() if v is not None}


class OwnedView(discord.ui.View):
    """A view only its owner can click."""

    def __init__(self, bot, owner_id: int, timeout: float = 600):
        super().__init__(timeout=timeout)
        self.bot = bot
        self.owner_id = owner_id

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("This menu isn't yours. Press **Play** to open your own.",
                                                    ephemeral=True)
            return False
        return True


class NewPlayerView(OwnedView):
    @discord.ui.button(label="Create Character", emoji="✨", style=discord.ButtonStyle.success)
    async def create(self, interaction: discord.Interaction, button: discord.ui.Button):
        e = discord.Embed(title="Choose your class",
                          description="Pick a starting class from the menu. You'll see its stats before you confirm.",
                          color=discord.Color.blurple())
        await interaction.response.edit_message(content=None, embed=e, view=CreateView(self.bot, self.owner_id))

    @discord.ui.button(label="How to Play", emoji="📖", style=discord.ButtonStyle.secondary)
    async def how(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(embed=_how_embed(), view=BackView(self.bot, self.owner_id))


class HubView(OwnedView):
    @discord.ui.button(label="Fight", emoji="⚔️", style=discord.ButtonStyle.danger, row=0)
    async def fight(self, interaction: discord.Interaction, button: discord.ui.Button):
        battle = self.bot.get_cog("BattleCog")
        ok, msg = await battle.open_lobby(interaction.channel, interaction.user)
        note = "⚔️ Battle lobby opened in the channel. Friends can join there!" if ok else f"❌ {msg}"
        await interaction.response.edit_message(**hub_screen(self.bot, interaction.user, note))

    @discord.ui.button(label="Skill Grid", emoji="🗺️", style=discord.ButtonStyle.primary, row=0)
    async def grid(self, interaction: discord.Interaction, button: discord.ui.Button):
        c = self.bot.db.get(interaction.user.id)
        await interaction.response.edit_message(**grid_screen(self.bot, c))

    @discord.ui.button(label="How to Play", emoji="📖", style=discord.ButtonStyle.secondary, row=0)
    async def how(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content=None, embed=_how_embed(), view=BackView(self.bot, self.owner_id))

    @discord.ui.button(label="Refresh", emoji="🔄", style=discord.ButtonStyle.secondary, row=0)
    async def refresh(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(**hub_screen(self.bot, interaction.user))


class BackView(OwnedView):
    @discord.ui.button(label="Back to menu", emoji="⬅️", style=discord.ButtonStyle.secondary)
    async def back(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(**hub_screen(self.bot, interaction.user))


def _how_embed() -> discord.Embed:
    return discord.Embed(title="📖 How to Play", description=HOW_TO_PLAY, color=discord.Color.blurple())


class GamePanelView(discord.ui.View):
    """The permanent panel in a channel. It keeps working after the bot restarts (persistent view)."""

    def __init__(self, bot):
        super().__init__(timeout=None)
        self.bot = bot

    @discord.ui.button(label="Play", emoji="🎮", style=discord.ButtonStyle.success, custom_id="rpg:panel:play")
    async def play(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message(**_for_send(hub_screen(self.bot, interaction.user)), ephemeral=True)


def panel_embed() -> discord.Embed:
    e = discord.Embed(title="🏰 The Adventure Board",
                      description="Create a hero, team up with friends and battle monsters together.\n"
                                  "Grow your hero across a huge skill grid.\n\n"
                                  "Press **🎮 Play** to open your personal menu. Only you can see it.",
                      color=discord.Color.dark_gold())
    return e


class MenuCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="play", description="Open your game menu")
    async def play(self, interaction: discord.Interaction):
        await interaction.response.send_message(**_for_send(hub_screen(self.bot, interaction.user)), ephemeral=True)

    @app_commands.command(name="setup_panel", description="(Admin) Post the game panel with a Play button here")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.guild_only()
    async def setup_panel(self, interaction: discord.Interaction):
        await interaction.channel.send(embed=panel_embed(), view=GamePanelView(self.bot))
        await interaction.response.send_message("Panel posted! Pin it so players can find it.", ephemeral=True)


async def setup(bot):
    bot.add_view(GamePanelView(bot))  # re-attach the Play button after restarts
    await bot.add_cog(MenuCog(bot))
