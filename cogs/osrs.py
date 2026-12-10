import os
import sqlite3
import time
import aiohttp
import discord
from discord import app_commands
from discord.ext import commands
from cogs.config import is_module_enabled, get_guild_color

db_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "oracle.db")
OSRS_API_BASE = "https://" + "prices.runescape.wiki" + "/api/v1/osrs"
OSRSPORTAL_PAGE = "https://" + "osrsportal.com" + "/shooting-stars-tracker"

class OSRS(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.ge_item_cache = {}
        self.conn = sqlite3.connect(db_path)
        self.cursor = self.conn.cursor()
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS active_stars (
                world INTEGER PRIMARY KEY,
                tier INTEGER NOT NULL,
                location TEXT NOT NULL,
                called_by TEXT NOT NULL,
                called_at INTEGER NOT NULL
            )
        """)
        self.conn.commit()

    async def get_ge_mapping(self, session: aiohttp.ClientSession):
        if not self.ge_item_cache:
            headers = {"User-Agent": "WiseOldManDiscordBot - Portfolio Project"}
            async with session.get(f"{OSRS_API_BASE}/mapping", headers=headers) as resp:
                items = await resp.json()
                for entry in items:
                    self.ge_item_cache[entry["name"].lower()] = entry
        return self.ge_item_cache

    @app_commands.command(name="price", description="Look up live OSRS Grand Exchange instant-buy/sell prices")
    @app_commands.describe(item="Exact or partial item name (e.g. Abyssal whip, Twisted bow)")
    async def price(self, interaction: discord.Interaction, item: str):
        if not is_module_enabled(interaction.guild.id, "osrs"):
            await interaction.response.send_message("❌ The **OSRS** module is disabled on this server. An admin can enable it with `/modules`.", ephemeral=True)
            return

        await interaction.response.defer()
        headers = {"User-Agent": "WiseOldManDiscordBot - Portfolio Project"}

        async with aiohttp.ClientSession() as session:
            mapping = await self.get_ge_mapping(session)
            query = item.strip().lower()
            match = mapping.get(query) or next((d for n, d in mapping.items() if query in n), None)

            if not match:
                await interaction.followup.send(f"❌ Could not find an OSRS item matching **{item}**.")
                return

            item_id = str(match["id"])
            async with session.get(f"{OSRS_API_BASE}/latest?id={item_id}", headers=headers) as resp:
                latest_data = await resp.json()

        price_info = latest_data.get("data", {}).get(item_id, {})
        high, low = price_info.get("high"), price_info.get("low")
        margin = (high - low) if (high and low) else None

        embed = discord.Embed(
            title=f"💰 {match['name']} — Live GE Price",
            description=f"**Item ID:** {item_id} | **GE Buy Limit:** {match.get('limit', 'Unknown')}",
            color=get_guild_color(interaction.guild.id)
        )
        embed.add_field(name="Instant Buy (High)", value=f"**{high:,} gp**" if high else "N/A", inline=True)
        embed.add_field(name="Instant Sell (Low)", value=f"**{low:,} gp**" if low else "N/A", inline=True)
        embed.add_field(name="Margin", value=f"**{margin:,} gp**" if margin is not None else "N/A", inline=True)
        if match.get("highalch"):
            embed.add_field(name="High Alch", value=f"{match['highalch']:,} gp", inline=True)
        await interaction.followup.send(embed=embed)

    @app_commands.command(name="callstar", description="Log an active OSRS Shooting Star for your clan/server")
    @app_commands.describe(world="OSRS World (301-750)", tier="Current star tier (1-9)", location="Exact landing site")
    async def callstar(
        self,
        interaction: discord.Interaction,
        world: app_commands.Range[int, 301, 750],
        tier: app_commands.Range[int, 1, 9],
        location: str
    ):
        if not is_module_enabled(interaction.guild.id, "osrs"):
            await interaction.response.send_message("❌ The **OSRS** module is disabled on this server. An admin can enable it with `/modules`.", ephemeral=True)
            return

        now = int(time.time())
        self.cursor.execute(
            "INSERT OR REPLACE INTO active_stars (world, tier, location, called_by, called_at) VALUES (?, ?, ?, ?, ?)",
            (world, tier, location.strip(), interaction.user.display_name, now)
        )
        self.conn.commit()
        await interaction.response.send_message(
            f"🌠 **Star Called!** World **{world}** — **Tier {tier}** at **{location.strip()}** (called by {interaction.user.mention})"
        )

    @app_commands.command(name="stars", description="Show active clan-called OSRS Shooting Stars with live tier decay")
    @app_commands.describe(min_tier="Only show stars at or above this tier (default 1)")
    async def stars(self, interaction: discord.Interaction, min_tier: app_commands.Range[int, 1, 9] = 1):
        if not is_module_enabled(interaction.guild.id, "osrs"):
            await interaction.response.send_message("❌ The **OSRS** module is disabled on this server. An admin can enable it with `/modules`.", ephemeral=True)
            return

        now = int(time.time())
        self.cursor.execute("SELECT world, tier, location, called_by, called_at FROM active_stars ORDER BY tier DESC, called_at DESC")

        live_stars = []
        for world, start_tier, location, called_by, called_at in self.cursor.fetchall():
            est_tier = start_tier - (max(0, (now - called_at) // 60) // 7)
            if est_tier <= 0:
                self.cursor.execute("DELETE FROM active_stars WHERE world = ?", (world,))
                continue
            if est_tier >= min_tier:
                live_stars.append(
                    f"⭐ **W{world}** | **T{est_tier}** *(was T{start_tier})* — **{location}** • by **{called_by}** <t:{called_at}:R>"
                )
        self.conn.commit()

        if not live_stars:
            await interaction.response.send_message(
                f"🔭 No clan-called stars at **Tier {min_tier}+** right now!\n"
                f"• Use `/callstar` when you scout one in-game, or view the global crowd-sourced table on **[OSRS Portal]({OSRSPORTAL_PAGE})**."
            )
            return

        embed = discord.Embed(
            title=f"🌠 Active Clan Shooting Stars (Tier {min_tier}+)",
            description="\n".join(live_stars[:15]) + f"\n\n🌐 *[Open Global Star Miners Table on OSRS Portal]({OSRSPORTAL_PAGE})*",
            color=get_guild_color(interaction.guild.id)
        )
        embed.set_footer(text="Tiers auto-decay ~7 mins per layer • Log new scouts anytime with /callstar")
        await interaction.response.send_message(embed=embed)

async def setup(bot: commands.Bot):
    await bot.add_cog(OSRS(bot))