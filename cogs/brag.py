"""📣 Posts rare drops (game/brag.py) in the channel the finder is playing in (bot.on_interaction records it)."""
import logging

import discord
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

    @tasks.loop(seconds=15)
    async def post(self):
        by_channel: dict[int, list[tuple[str, str]]] = {}
        for uid, name, text in BRAG.drain():
            cid = getattr(self.bot, "play_channel", {}).get(uid)
            if cid:
                by_channel.setdefault(cid, []).append((name, text))
        for cid, found in by_channel.items():
            ch = self.bot.get_channel(cid)
            if ch is None:
                continue
            for i in range(0, len(found), 10):  # one embed per find, up to 10 a message
                embeds = [discord.Embed(description=f"🌟 **{name}** {text}!", color=GOLD) for name, text in found[i:i + 10]]
                try:
                    await ch.send(embeds=embeds, allowed_mentions=discord.AllowedMentions.none())
                except discord.HTTPException:
                    log.warning("couldn't post rare drops to channel %s (missing permissions?)", cid)

    @post.before_loop
    async def _ready(self):
        await self.bot.wait_until_ready()


async def setup(bot):
    await bot.add_cog(BragCog(bot))
