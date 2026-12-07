"""Starts the bot. Run with:  python bot.py"""
import logging
import os

import discord
from discord.ext import commands
from dotenv import load_dotenv

from game.db import Database

load_dotenv()
logging.basicConfig(level=logging.INFO)

EXTENSIONS = ["cogs.character", "cogs.skilltree", "cogs.battle", "cogs.menu"]


class RPGBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="!", intents=discord.Intents.default())
        self.db = Database(os.getenv("DB_PATH", "game.db"))

    async def setup_hook(self):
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

    async def on_ready(self):
        logging.info("Logged in as %s", self.user)


if __name__ == "__main__":
    token = os.getenv("DISCORD_TOKEN")
    if not token:
        raise SystemExit("Set DISCORD_TOKEN in a .env file (see .env.example)")
    RPGBot().run(token)
