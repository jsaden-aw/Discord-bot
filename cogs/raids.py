"""The Sleeper raid clock: every few minutes, moves every structure's raid timer along and messages owners when a
raid is announced, beaten on its own, breaks through (reinforced), or destroys a structure."""
import logging
import time

import discord
from discord.ext import commands, tasks

from game import raids as R

log = logging.getLogger("nebulizer.raids")


class RaidCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.watch.start()

    def cog_unload(self):
        self.watch.cancel()

    @tasks.loop(minutes=5)
    async def watch(self):
        try:
            pings = R.run_clock(self.bot.db, time.time())
        except Exception:
            log.exception("raid clock failed")
            return
        for owner, text in pings:
            await self.ping(owner, text)

    @watch.before_loop
    async def _ready(self):
        await self.bot.wait_until_ready()

    async def ping(self, owner: int, text: str) -> None:
        """A direct message to the structure's owner. Players with DMs closed just miss it (the structure screen and
        the station hub show the raid too)."""
        try:
            user = self.bot.get_user(owner) or await self.bot.fetch_user(owner)
            await user.send(text, allowed_mentions=discord.AllowedMentions.none())
        except (discord.HTTPException, discord.Forbidden, discord.NotFound):
            log.info("couldn't message %s about a raid", owner)


async def setup(bot):
    await bot.add_cog(RaidCog(bot))
