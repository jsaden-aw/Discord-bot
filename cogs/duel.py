"""Duels: two players fight each other for practice. Nobody dies, nothing is lost and nobody gets paid.

Start one with /duel @player, or the ⚔️ Duel button at a station (pick who to challenge). The challenge is posted in
the channel; the other player presses Accept and the fight plays out like any battle.
"""
import time

import discord
from discord import app_commands
from discord.ext import commands

from cogs.common import NavButton, action, nav_view
from game import universe as U
from game.combat import Fighter

CHALLENGE_SECONDS = 120
ORANGE = discord.Color.from_rgb(255, 170, 90)
MODES = {"foot": ("🪖", "on foot"), "ship": ("🚀", "in ships")}


def can_fly(c) -> bool:
    return bool(c.flags.get("rustwing") and U.active_ship(c))


def check(bot, challenger: discord.abc.User, target: discord.abc.User, mode: str) -> tuple[bool, str]:
    """Can challenger duel target? Returns (ok, reason)."""
    if target.bot:
        return False, "Bots don't duel."
    if target.id == challenger.id:
        return False, "You can't duel yourself."
    a, b = bot.db.get(challenger.id), bot.db.get(target.id)
    if not a:
        return False, "Make a character first: press **Play**."
    if not b:
        return False, f"{target.display_name} has no character yet."
    busy = bot.get_cog("BattleCog").busy
    if challenger.id in busy:
        return False, "You're already in a fight."
    if target.id in busy:
        return False, f"{b.name} is already in a fight."
    if mode == "ship":
        if not can_fly(a):
            return False, "You need a ship to duel in ships. Try **on foot** instead."
        if not can_fly(b):
            return False, f"{b.name} has no ship yet. Try **on foot** instead."
    return True, ""


class ChallengeView(discord.ui.View):
    """The public challenge: the challenged player accepts or declines; the challenger can call it off."""

    def __init__(self, cog: "DuelCog", challenger: discord.abc.User, target: discord.abc.User, mode: str):
        super().__init__(timeout=CHALLENGE_SECONDS)
        self.cog, self.challenger, self.target, self.mode = cog, challenger, target, mode
        self.message: discord.Message | None = None
        self.done = False
        self.expires = int(time.time()) + CHALLENGE_SECONDS

    def text(self) -> str:
        bot = self.cog.bot
        a, b = bot.db.get(self.challenger.id), bot.db.get(self.target.id)
        emoji, how = MODES[self.mode]
        def who(c):
            return f"**{c.name}** (Lv {c.level} {c.class_info['emoji']} {c.class_info['name']})" if c else "?"
        return (f"⚔️ {self.target.mention}, {who(a)} challenges you to a **practice duel** {emoji} {how}!\n"
                f"{who(a)} vs {who(b)}\n"
                "-# A duel is just practice: nobody dies, nothing is lost and nobody gets paid. "
                f"The challenge ends <t:{self.expires}:R>.")

    async def _close(self, text: str):
        self.done = True
        self.stop()
        if self.message:
            try:
                await self.message.edit(content=text, view=None)
            except discord.HTTPException:
                pass

    @discord.ui.button(label="Accept", style=discord.ButtonStyle.success, emoji="⚔️")
    async def accept(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.target.id:
            return await interaction.response.send_message("This challenge isn't for you.", ephemeral=True)
        if self.done:
            return await interaction.response.send_message("This challenge is over.", ephemeral=True)
        ok, msg = check(self.cog.bot, self.challenger, self.target, self.mode)
        if not ok:
            return await interaction.response.send_message(f"❌ {msg}", ephemeral=True)
        self.done = True
        self.stop()
        await interaction.response.defer()
        await self.cog.fight(self.message, self.challenger.id, self.target.id, self.mode)

    @discord.ui.button(label="Decline", style=discord.ButtonStyle.secondary, emoji="✋")
    async def decline(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id == self.target.id:
            await interaction.response.defer()
            return await self._close(f"✋ {self.target.display_name} declined the duel.")
        if interaction.user.id == self.challenger.id:
            await interaction.response.defer()
            return await self._close(f"✋ {self.challenger.display_name} called off the duel.")
        await interaction.response.send_message("This challenge isn't for you.", ephemeral=True)

    async def on_timeout(self):
        if not self.done:
            await self._close(f"⌛ {self.target.display_name} didn't answer the duel challenge in time.")


class PickOpponentView(discord.ui.View):
    """Private: pick who to challenge (any member of this server) and whether it's on foot or in ships."""

    def __init__(self, cog: "DuelCog", owner: discord.abc.User, mode: str = "foot"):
        super().__init__(timeout=300)
        self.cog, self.owner, self.mode = cog, owner, mode
        self.pick = discord.ui.UserSelect(placeholder="Challenge who?", row=0)
        self.pick.callback = self._picked
        self.add_item(self.pick)
        for key, (emoji, how) in MODES.items():
            b = discord.ui.Button(label=how.capitalize(), emoji=emoji, row=1,
                                  style=discord.ButtonStyle.primary if key == mode else discord.ButtonStyle.secondary)
            b.callback = self._mode_cb(key)
            self.add_item(b)
        self.add_item(NavButton("hub", label="Back to station", emoji="⬅️", row=1))

    @staticmethod
    def screen_text(mode: str) -> str:
        return ("## ⚔️ Duel\nChallenge another player to a practice fight. **Nobody dies, nothing is lost and nobody "
                "gets paid**: it's just to test your build against theirs.\n"
                f"Mode: **{MODES[mode][0]} {MODES[mode][1]}**"
                + (" (ship against ship: hull, fit and 🚀 License board; both of you need a ship)" if mode == "ship"
                   else " (your class, gear and Skill board)")
                + "\nPick a player below. The challenge is posted in this channel for them to accept.")

    def _mode_cb(self, key: str):
        async def cb(interaction: discord.Interaction):
            await interaction.response.edit_message(content=self.screen_text(key), embed=None, attachments=[],
                                                    view=PickOpponentView(self.cog, self.owner, key))
        return cb

    async def _picked(self, interaction: discord.Interaction):
        target = self.pick.values[0]
        ok, msg = await self.cog.challenge(interaction.channel, interaction.user, target, self.mode)
        note = f"✅ Challenge sent to **{target.display_name}**." if ok else f"❌ {msg}"
        await interaction.response.edit_message(content=self.screen_text(self.mode) + "\n\n" + note, view=self)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.user.id == self.owner.id


@action("duel")
async def _duel(interaction: discord.Interaction, arg: str):
    cog = interaction.client.get_cog("DuelCog")
    await interaction.response.edit_message(content=PickOpponentView.screen_text("foot"), embed=None, attachments=[],
                                            view=PickOpponentView(cog, interaction.user))


class DuelCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.pending: dict[int, ChallengeView] = {}  # challenged player -> their open challenge (for the website)

    def open_for(self, uid: int) -> list["ChallengeView"]:
        """Open challenges this player sent or received."""
        return [v for v in self.pending.values() if not v.done and time.time() < v.expires
                and uid in (v.challenger.id, v.target.id)]

    async def answer(self, uid: int, challenger_id: int, accept: bool) -> tuple[bool, str]:
        """🌐 Accept or decline a challenge from the website (or call off your own)."""
        v = self.pending.get(uid)
        if not v or v.done or v.challenger.id != challenger_id or time.time() >= v.expires:
            mine = next((x for x in self.pending.values() if x.challenger.id == uid and not x.done
                         and x.target.id == challenger_id), None)
            if mine and not accept:
                await mine._close(f"✋ {mine.challenger.display_name} called off the duel.")
                return True, "Challenge called off."
            return False, "That challenge is over."
        if not accept:
            await v._close(f"✋ {v.target.display_name} declined the duel.")
            return True, "Duel declined."
        ok, msg = check(self.bot, v.challenger, v.target, v.mode)
        if not ok:
            return False, msg
        v.done = True
        v.stop()
        self.bot.loop.create_task(self.fight(v.message, v.challenger.id, v.target.id, v.mode))
        return True, "⚔️ Duel accepted! Watch it on the ⚔️ Fight page (it also plays in Discord)."

    @app_commands.command(name="duel", description="Challenge another player to a practice duel (nobody dies)")
    @app_commands.describe(player="Who to challenge", mode="On foot (default) or in ships")
    @app_commands.choices(mode=[app_commands.Choice(name="On foot", value="foot"),
                                app_commands.Choice(name="In ships", value="ship")])
    async def duel(self, interaction: discord.Interaction, player: discord.User, mode: str = "foot"):
        ok, msg = await self.challenge(interaction.channel, interaction.user, player, mode)
        await interaction.response.send_message("⚔️ Challenge sent!" if ok else f"❌ {msg}", ephemeral=True)

    async def challenge(self, channel, challenger, target, mode: str) -> tuple[bool, str]:
        ok, msg = check(self.bot, challenger, target, mode)
        if not ok:
            return False, msg
        if channel is None or getattr(channel, "guild", None) is None:
            return False, "Duels need a server channel."
        view = ChallengeView(self, challenger, target, mode)
        try:
            view.message = await channel.send(view.text(), view=view,
                                              allowed_mentions=discord.AllowedMentions(users=[target]))
        except discord.HTTPException:
            return False, "I can't post in this channel. Check my permissions (Send Messages, Attach Files)."
        self.pending[target.id] = view
        return True, ""

    async def fight(self, message: discord.Message, a_id: int, b_id: int, mode: str):
        """Play the duel out on the challenge message. Nothing about either character is saved."""
        battle = self.bot.get_cog("BattleCog")
        a, b = self.bot.db.get(a_id), self.bot.db.get(b_id)
        in_ship = mode == "ship"
        from game import livefight as LF  # 🌐 the website's Fight page shows the duel live too
        LF.open_feed(message.id, [a_id, b_id], f"Duel: {a.name} vs {b.name}", ship=in_ship)
        left = Fighter.from_character(a, in_ship)
        right = Fighter.from_character(b, in_ship)
        right.side = "enemies"
        battle.busy.update({a_id, b_id})
        try:
            result, rounds, live = await battle.animate_fight(message, None, [left], [right], "Duel!", duel=True)
        except Exception:
            LF.finish(message.id, None, "The duel broke off.")
            raise
        finally:
            battle.busy.difference_update({a_id, b_id})
        if result.winner:
            win, lose = (left, right) if result.winner == "players" else (right, left)
            head = f"🏆 **{win.name} wins the duel** with {win.hp}/{win.max_hp} HP left. {lose.name} is patched up."
            color, banner, sub = discord.Color.gold(), f"{win.name.upper()[:14]} WINS", "Practice duel · nothing lost"
        else:
            head = "⏳ **Draw.** Both duellists are still standing after the time limit."
            color, banner, sub = discord.Color.light_grey(), "DRAW", "Practice duel · nothing lost"
        battle.logs[message.id] = result.log
        LF.finish(message.id, {a_id: head, b_id: head})
        view = nav_view(NavButton("rematch", f"{a_id}-{b_id}-{mode}", label="Rematch", emoji="🔁",
                                  style=discord.ButtonStyle.primary),
                        NavButton("log", str(message.id), label="Full battle log", emoji="📜"))
        await battle._frame(message, result.fighters, result.hp_after_round[-1], result.effects_after_round[-1],
                            result.rounds, rounds[-1], head, color, view=view, banner=banner, banner_sub=sub,
                            labels=(left.name.upper()[:16], right.name.upper()[:16]))
        await live.finish(result.rounds, rounds[-1], head, color)


@action("rematch")
async def _rematch(interaction: discord.Interaction, arg: str):
    """Under a finished duel: either duellist can challenge the other again (the other side must accept)."""
    try:
        a_id, b_id, mode = arg.split("-")
        a_id, b_id = int(a_id), int(b_id)
    except ValueError:
        return await interaction.response.send_message("That duel is too old to rematch.", ephemeral=True)
    me = interaction.user.id
    if me not in (a_id, b_id):
        return await interaction.response.send_message("Only the two duellists can call a rematch. Start your own "
                                                       "with `/duel`.", ephemeral=True)
    other_id = b_id if me == a_id else a_id
    other = interaction.guild.get_member(other_id) if interaction.guild else None
    other = other or await interaction.client.fetch_user(other_id)
    ok, msg = await interaction.client.get_cog("DuelCog").challenge(interaction.channel, interaction.user, other, mode)
    await interaction.response.send_message("🔁 Rematch challenge sent!" if ok else f"❌ {msg}", ephemeral=True)


async def setup(bot):
    await bot.add_cog(DuelCog(bot))
