"""Character screens: class select, naming, the character card, /create, /profile and /delete."""
import discord
from discord import app_commands
from discord.ext import commands

from cogs.common import NavButton, OwnedView, action, class_color, for_send, image_screen, nav_view, show
from game.character import Character, xp_to_next
from game.data import STARTER_CLASSES as CLASSES  # only the 4 starters can be picked
from game.render import render_card, render_class_select


def card_screen(c: Character, view: discord.ui.View | None, note: str | None = None) -> dict:
    titles = c.flags.get("titles") or []  # earned by finishing 📖 story arcs
    text = ("🎖️ **Titles:** " + " · ".join(titles)) if titles else None
    return image_screen(render_card(c, xp_to_next(c.level)), view, note=note, text=text,
                        color=class_color(c.class_info), filename="card.png")


def class_select_screen(bot, owner_id: int, selected: str | None = None) -> dict:
    text = None
    if selected:
        info = CLASSES[selected]
        text = (f"{info['emoji']} **{info['name']}** selected. Press **Confirm** to name your hero.\n"
                "-# You start with your class's license. Later you can buy 2 more class licenses on the board, "
                "including the 4 advanced ones: 🔧 Engineer, 🔮 Psion, 🗡️ Shade and ⚜️ Warden.")
    view = nav_view(*[NavButton("pick", cid, label=info["name"], emoji=info["emoji"], row=0,
                                style=discord.ButtonStyle.primary if cid == selected else discord.ButtonStyle.secondary)
                      for cid, info in CLASSES.items()],
                    NavButton("confirm", selected or "", label="Confirm & name", emoji="✅", row=1,
                              style=discord.ButtonStyle.success, disabled=selected is None),
                    NavButton("hub", label="Back", emoji="⬅️", row=1))
    return image_screen(render_class_select(selected), view, text=text,
                        color=class_color(CLASSES[selected]) if selected else discord.Color.blurple(),
                        filename="classes.png")


class NameModal(discord.ui.Modal, title="Name your hero"):
    hero_name = discord.ui.TextInput(label="Character name", min_length=2, max_length=20)

    def __init__(self, bot, class_id: str):
        super().__init__()
        self.bot = bot
        self.class_id = class_id

    async def on_submit(self, interaction: discord.Interaction):
        from cogs.menu import MAX_CHARACTERS  # imported here to avoid a circular import
        if self.bot.db.character_count(interaction.user.id) >= MAX_CHARACTERS:
            await interaction.response.send_message(f"You already have {MAX_CHARACTERS} characters.", ephemeral=True)
            return
        if interaction.user.id in self.bot.get_cog("BattleCog").busy:
            await interaction.response.send_message("Finish your fight first.", ephemeral=True)
            return
        self.bot.db.bench(interaction.user.id)  # your current character waits on the Characters screen
        c = Character.new(interaction.user.id, str(self.hero_name.value).strip(), self.class_id)
        self.bot.db.save(c)
        from cogs.menu import story_screen  # imported here to avoid a circular import
        note = (f"🚀 **{c.name}** the {c.class_info['name']} is ready. Missions on foot pay **SP** for the 🧠 "
                f"Skill board; ship fights pay **LP** for the 🚀 License board (you start with {c.ap} LP).")
        await show(interaction, lambda: story_screen(0, note))


@action("pick")
async def _pick(interaction: discord.Interaction, class_id: str):
    if class_id not in CLASSES:
        return
    await show(interaction, lambda: class_select_screen(interaction.client, interaction.user.id, class_id))


@action("confirm")
async def _confirm(interaction: discord.Interaction, class_id: str):
    if class_id not in CLASSES:
        return await interaction.response.send_message("Pick a class first.", ephemeral=True)
    await interaction.response.send_modal(NameModal(interaction.client, class_id))


class ConfirmDeleteView(OwnedView):
    def __init__(self, bot, owner_id: int):
        super().__init__(bot, owner_id, timeout=60)

    @discord.ui.button(label="Yes, delete my character", style=discord.ButtonStyle.danger)
    async def yes(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.bot.db.delete(interaction.user.id)
        await interaction.response.edit_message(content="Character deleted. Press **Play** to pick another or start again.",
                                                embed=None, attachments=[], view=None)

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def no(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content="Cancelled.", view=None)


class CharacterCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="create", description="Create your character")
    async def create(self, interaction: discord.Interaction):
        from cogs.menu import MAX_CHARACTERS  # imported here to avoid a circular import
        if self.bot.db.character_count(interaction.user.id) >= MAX_CHARACTERS:
            await interaction.response.send_message(
                f"You already have {MAX_CHARACTERS} characters (see 👥 **Characters** on your Profile). "
                "Delete one with `/delete` to make room.", ephemeral=True)
            return
        await show(interaction, lambda: class_select_screen(self.bot, interaction.user.id), new=True)

    @app_commands.command(name="profile", description="Show your character card, or another player's")
    async def profile(self, interaction: discord.Interaction, player: discord.User | None = None):
        target = player or interaction.user
        c = self.bot.db.get(target.id)
        if not c:
            await interaction.response.send_message(f"{target.display_name} has no character yet. Press **Play**.",
                                                    ephemeral=True)
            return
        await show(interaction, lambda: card_screen(c, None), new=True, ephemeral=False)

    @app_commands.command(name="delete", description="Delete the character you're playing now")
    async def delete(self, interaction: discord.Interaction):
        if not self.bot.db.get(interaction.user.id):
            await interaction.response.send_message("You don't have a character.", ephemeral=True)
            return
        c = self.bot.db.get(interaction.user.id)
        await interaction.response.send_message(f"Delete **{c.name}** (Lv {c.level})? This can't be undone. "
                                                "Your other characters are kept.",
                                                view=ConfirmDeleteView(self.bot, interaction.user.id), ephemeral=True)


async def setup(bot):
    await bot.add_cog(CharacterCog(bot))
