import os
import discord
from discord.ext import commands
from dotenv import load_dotenv

# 1. Load secret token from .env
base_dir = os.path.dirname(__file__)
load_dotenv(dotenv_path=os.path.join(base_dir, ".env"))
TOKEN = os.getenv("DISCORD_TOKEN", "").strip()

# 2. Configure intents
intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.reactions = True

class WiseOldManBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self):
        cogs_dir = os.path.join(base_dir, "cogs")
        for filename in sorted(os.listdir(cogs_dir)):
            if filename.endswith(".py") and not filename.startswith("_"):
                await self.load_extension(f"cogs.{filename[:-3]}")
                print(f"Loaded cog: cogs.{filename[:-3]}")
        await self.tree.sync()

bot = WiseOldManBot()

@bot.event
async def on_ready():
    print(f"Logged in as {bot.user} (ID: {bot.user.id})")

bot.run(TOKEN)