"""📣 Posts rare drops (game/brag.py) to the server's loot channel. An admin picks it with /set_loot_channel."""
import logging

import discord
from discord import app_commands
from discord.ext import commands, tasks

from game import brag as BRAG

log = logging.getLogger("nebulizer.brag")
GOLD = discord.Color.from_rgb(255, 200, 80)


class BragCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.post.start()

    def cog_unload(self):
        self.post.cancel()

    def channels(self) -> list[int]:
        return list((self.bot.db.world("loot_channels") or {}).values())

    @tasks.loop(seconds=15)
    async def post(self):
        found = BRAG.drain()
        if not found:
            return
        for cid in self.channels():
            ch = self.bot.get_channel(cid)
            if ch is None:
                continue
            for i in range(0, len(found), 10):  # one embed per find, up to 10 a message
                embeds = [discord.Embed(description=f"🌟 **{name}** {text}!", color=GOLD) for _, name, text in found[i:i + 10]]
                try:
                    await ch.send(embeds=embeds, allowed_mentions=discord.AllowedMentions.none())
                except discord.HTTPException:
                    log.warning("couldn't post rare drops to channel %s (missing permissions?)", cid)

    @post.before_loop
    async def _ready(self):
        await self.bot.wait_until_ready()

    @app_commands.command(name="set_loot_channel", description="(Admin) Post everyone's rare drops in this channel")
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.guild_only()
    async def set_loot_channel(self, interaction: discord.Interaction):
        chans = self.bot.db.world("loot_channels") or {}
        chans[str(interaction.guild_id)] = interaction.channel_id
        self.bot.db.set_world("loot_channels", chans)
        await interaction.response.send_message(
            "📣 Rare drops (Tech II and better blueprints, Tech II modules, rare gear, hacking jackpots) will be "
            "posted here.", ephemeral=True)


async def setup(bot):
    await bot.add_cog(BragCog(bot))
