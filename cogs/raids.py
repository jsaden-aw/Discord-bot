"""The Sleeper raid clock: every few minutes, moves every structure's raid timer along and messages owners when a
raid is announced, beaten on its own, breaks through (reinforced), or destroys a structure.

Also the gank alarm: once a minute, messages pilots whose auto-mining rig gankers have just tackled."""
import logging
import time

import discord
from discord.ext import commands, tasks

from game import raids as R
from game import universe as U
from game.data import SYSTEMS

log = logging.getLogger("nebulizer.raids")


class RaidCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.watch.start()
        self.gank_watch.start()

    def cog_unload(self):
        self.watch.cancel()
        self.gank_watch.cancel()

    @tasks.loop(minutes=1)
    async def gank_watch(self):
        try:
            pings = gank_alerts(self.bot.db, time.time())
        except Exception:
            log.exception("gank alarm failed")
            return
        for owner, text in pings:
            await self.ping(owner, text)

    @gank_watch.before_loop
    async def _gank_ready(self):
        await self.bot.wait_until_ready()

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


def gank_alerts(db, now: float) -> list[tuple[int, str]]:
    """(user id, message) for every auto-mining rig gankers have tackled since the last check. Each rig once."""
    out = []
    for c in db.afk_miners():
        run = c.mining
        if run.get("warned") or not U.afk_ganked(c, now):
            continue
        run["warned"] = True
        db.save(c)
        where = SYSTEMS.get(run["system"], {}).get("name", "space")
        out.append((c.user_id, f"🚨 **{c.name}, gankers have your mining rig tackled in {where}!** Your lasers have "
                               f"stopped and you can't warp off. Press **Play** and then ⚔️ **Fight the gankers** when "
                               f"you're ready, and bring your 👥 party if you can. Nothing happens until you do."))
    return out


async def setup(bot):
    await bot.add_cog(RaidCog(bot))
