"""Starts the bot. Run with:  python bot.py"""
import asyncio
import time
import logging
import os

import discord
from discord.ext import commands
from dotenv import load_dotenv

from game.db import Database
from web.server import WebServer

load_dotenv()
# Log to the terminal and to bot.log (so problems can be checked after the fact).
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s", datefmt="%H:%M:%S",
                    handlers=[logging.StreamHandler(), logging.FileHandler("bot.log", mode="w", encoding="utf-8")])

EXTENSIONS = ["cogs.character", "cogs.skilltree", "cogs.battle", "cogs.contracts", "cogs.shop", "cogs.station", "cogs.menu", "cogs.duel", "cogs.raids", "cogs.party", "cogs.quests", "cogs.crew", "cogs.brag"]


class RPGBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="!", intents=discord.Intents.default())
        self.db = Database(os.getenv("DB_PATH", "game.db"))
        self.play_channel: dict[int, int] = {}  # user id -> the channel they last played in
        self.db.register_towers()  # player Citadels and Fortresses are stations you can dock at
        # The clickable skill grid web page. Listens on this PC only unless WEB_HOST says otherwise.
        self.web = WebServer(self.db, host=os.getenv("WEB_HOST", "127.0.0.1"), port=int(os.getenv("WEB_PORT", "8080")),
                             public_url=os.getenv("PUBLIC_URL") or None)
        self.web.bot = self  # 🌐 flying from the website checks you aren't mid-fight here
        from web import play as WP  # pages list your open duel challenges
        WP.BOT[:] = [self]

    async def setup_hook(self):
        await self.web.start()
        for ext in EXTENSIONS:
            await self.load_extension(ext)
        guild_id = os.getenv("DEV_GUILD_ID")
        if guild_id:
            # Syncing to one server is instant; syncing globally can take up to an hour.
            guild = discord.Object(id=int(guild_id))
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
        else:
            await self.tree.sync()

    async def close(self):
        await self.web.stop()
        await super().close()

    async def on_interaction(self, interaction: discord.Interaction):
        # One line per click, to make "didn't respond" problems easy to track down.
        cid = (interaction.data or {}).get("custom_id") or (interaction.data or {}).get("name")
        logging.info("Interaction from %s: %s %s", interaction.user, interaction.type.name, cid)
        ch = interaction.channel  # 📣 rare finds are announced where the player is playing (a fight thread's parent)
        if ch is not None:
            self.play_channel[interaction.user.id] = getattr(ch, "parent_id", None) or ch.id
        try:  # 🕒 for the "Who's active" list
            self.db.touch(interaction.user.id, time.time())
        except Exception:  # noqa: BLE001 - never let bookkeeping break a click
            logging.exception("Couldn't record activity")
        if isinstance(ch, discord.Thread) and ch.archived:  # a click on a menu in a fight thread that has since been
            asyncio.create_task(self._reopen(ch))  # closed: open it again so the answer can be shown there
        if interaction.type == discord.InteractionType.component:
            asyncio.create_task(self._answer_if_unhandled(interaction))

    async def _reopen(self, thread: discord.Thread):
        try:
            await thread.edit(archived=False)
        except discord.HTTPException:
            logging.info("Couldn't reopen archived thread %s", thread.id)

    async def _answer_if_unhandled(self, interaction: discord.Interaction):
        """Buttons on menus from an old run of the bot have no handler, and Discord would just say
        "didn't respond". If nothing has answered after a moment, tell the player what to do instead."""
        await asyncio.sleep(2)
        if not interaction.response.is_done():
            logging.info("Nothing handled that click (expired or old menu); telling the player to press Play")
            try:
                await interaction.response.send_message(
                    "⌛ That button has expired (a lobby that already launched or closed, or a menu from before "
                    "the bot restarted). Press **🎮 Play** (or type `/play`) to open a fresh one.", ephemeral=True)
            except discord.HTTPException:
                pass

    async def on_ready(self):
        logging.info("Logged in as %s", self.user)


if __name__ == "__main__":
    token = os.getenv("DISCORD_TOKEN")
    if not token:
        raise SystemExit("Set DISCORD_TOKEN in a .env file (see .env.example)")
    RPGBot().run(token, log_handler=None)  # use the logging set up above
