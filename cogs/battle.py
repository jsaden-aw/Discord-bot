"""/fight: open a party lobby, then watch the battle play itself out."""
import asyncio
import random

import discord
from discord import app_commands
from discord.ext import commands

from game.combat import Fighter, pick_enemies, rewards_for, run_battle

LOBBY_SECONDS = 30
MAX_PARTY = 4
ROUND_DELAY = 1.5  # seconds between rounds while the fight plays out
MAX_ANIMATED_ROUNDS = 8  # after this many, skip straight to the end


def hp_bar(f: Fighter, width: int = 10) -> str:
    filled = round(width * f.hp / f.max_hp) if f.max_hp else 0
    return "█" * filled + "░" * (width - filled)


def battle_embed(title: str, fighters: list[Fighter], log_lines: list[str], color) -> discord.Embed:
    e = discord.Embed(title=title, color=color)
    for side, label in (("players", "🛡️ Party"), ("enemies", "👹 Enemies")):
        rows = [f"{'☠️' if not f.alive else ''}**{f.name}** `{hp_bar(f)}` {f.hp}/{f.max_hp}"
                for f in fighters if f.side == side]
        e.add_field(name=label, value="\n".join(rows), inline=True)
    lines = log_lines[-18:]
    while lines and len("\n".join(lines)) > 1024:  # Discord field limit
        lines = lines[1:]
    e.add_field(name="Battle log", value="\n".join(lines) or "…", inline=False)
    return e


class LobbyView(discord.ui.View):
    def __init__(self, cog: "BattleCog", leader: discord.User):
        super().__init__(timeout=LOBBY_SECONDS)
        self.cog = cog
        self.leader = leader
        self.members: list[int] = [leader.id]
        self.started = False
        self.message: discord.Message | None = None

    def lobby_embed(self) -> discord.Embed:
        names = []
        for uid in self.members:
            c = self.cog.bot.db.get(uid)
            names.append(f"{c.class_info['emoji']} **{c.name}** (Lv {c.level} {c.class_info['name']})")
        e = discord.Embed(title="⚔️ A battle is forming!",
                          description=f"Click **Join** to fight with {self.leader.display_name}. "
                                      f"The fight starts in {LOBBY_SECONDS}s or when the leader clicks **Start**.",
                          color=discord.Color.orange())
        e.add_field(name=f"Party ({len(self.members)}/{MAX_PARTY})", value="\n".join(names))
        return e

    @discord.ui.button(label="Join", style=discord.ButtonStyle.primary, emoji="🙋")
    async def join(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = interaction.user.id
        if not self.cog.bot.db.get(uid):
            return await interaction.response.send_message("Make a character first with `/create`.", ephemeral=True)
        if uid in self.members:
            return await interaction.response.send_message("You're already in this party.", ephemeral=True)
        if uid in self.cog.busy:
            return await interaction.response.send_message("You're already in another battle.", ephemeral=True)
        if len(self.members) >= MAX_PARTY:
            return await interaction.response.send_message("The party is full.", ephemeral=True)
        self.members.append(uid)
        self.cog.busy.add(uid)
        await interaction.response.edit_message(embed=self.lobby_embed(), view=self)

    @discord.ui.button(label="Start", style=discord.ButtonStyle.success, emoji="▶️")
    async def start(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.leader.id:
            return await interaction.response.send_message("Only the party leader can start.", ephemeral=True)
        await interaction.response.defer()
        await self.begin()

    async def on_timeout(self):
        await self.begin()

    async def begin(self):
        if self.started:
            return
        self.started = True
        self.stop()
        try:
            await self.cog.play_battle(self.message, self.members)
        finally:
            for uid in self.members:
                self.cog.busy.discard(uid)


class BattleCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.busy: set[int] = set()  # players currently in a lobby or battle

    @app_commands.command(name="fight", description="Start a battle. Other players can join your party!")
    async def fight(self, interaction: discord.Interaction):
        ok, msg = await self.open_lobby(interaction.channel, interaction.user)
        await interaction.response.send_message("⚔️ Lobby opened!" if ok else f"❌ {msg}", ephemeral=True)

    async def open_lobby(self, channel, user: discord.abc.User) -> tuple[bool, str]:
        """Post a public battle lobby in the channel. Used by /fight and the menu's Fight button."""
        if not self.bot.db.get(user.id):
            return False, "Make a character first. Press Play, then Create Character."
        if user.id in self.busy:
            return False, "You're already in a battle."
        if channel is None:
            return False, "Battles need a server channel."
        self.busy.add(user.id)
        view = LobbyView(self, user)
        try:
            view.message = await channel.send(embed=view.lobby_embed(), view=view)
        except discord.HTTPException:
            self.busy.discard(user.id)
            return False, "I can't post in this channel. Check my permissions."
        return True, ""

    async def play_battle(self, message: discord.Message, member_ids: list[int]):
        chars = [self.bot.db.get(uid) for uid in member_ids]
        chars = [c for c in chars if c]  # someone may have deleted their character mid-lobby
        if not chars:
            return await message.edit(content="The party disbanded.", embed=None, view=None)
        players = [Fighter.from_character(c) for c in chars]
        avg_level = sum(c.level for c in chars) / len(chars)
        enemies = pick_enemies(avg_level, len(chars), random.Random())

        # Work out the whole fight first, then replay it round by round.
        result = run_battle(players, enemies)
        final_hp = [f.hp for f in result.fighters]

        rounds: list[list[str]] = []
        for line in result.log:
            if line.startswith("**— Round"):
                rounds.append([])
            rounds[-1].append(line)

        shown: list[str] = []
        title = "⚔️ Battle in progress…"
        for i, rnd in enumerate(rounds[:MAX_ANIMATED_ROUNDS]):
            shown.extend(rnd)
            for f, hp in zip(result.fighters, result.hp_after_round[i]):
                f.hp = hp
            await message.edit(embed=battle_embed(title, result.fighters, shown, discord.Color.orange()), view=None)
            await asyncio.sleep(ROUND_DELAY)

        skipped = len(rounds) - MAX_ANIMATED_ROUNDS - 1
        if skipped > 0:
            shown.append(f"*…{skipped} more rounds…*")
        if len(rounds) > MAX_ANIMATED_ROUNDS:
            shown.extend(rounds[-1])
        for f, hp in zip(result.fighters, final_hp):
            f.hp = hp

        if result.winner == "players":
            xp, gold = rewards_for(enemies)
            lines = [f"🏆 **Victory!** Each hero gets **{xp} XP** and **{gold} gold**."]
            for c in chars:
                c.gold += gold
                levels = c.gain_xp(xp)
                self.bot.db.save(c)
                if levels:
                    lines.append(f"⬆️ {c.name} reached **level {c.level}**! (+{3 * levels} AP, see `/skilltree`)")
            color, title = discord.Color.green(), "🏆 Victory!"
        elif result.winner == "enemies":
            lines = ["💀 **Defeat…** Your party retreats to rest. No rewards this time."]
            color, title = discord.Color.red(), "💀 Defeat"
        else:
            lines = ["⏳ **Stalemate.** Both sides withdraw."]
            color, title = discord.Color.light_grey(), "⏳ Stalemate"

        e = battle_embed(title, result.fighters, shown, color)
        e.add_field(name="Result", value="\n".join(lines), inline=False)
        await message.edit(embed=e, view=None)


async def setup(bot):
    await bot.add_cog(BattleCog(bot))
