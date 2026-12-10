import os
import secrets
import sqlite3
import string
import time
import discord
from discord import app_commands
from discord.ext import commands

db_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "oracle.db")

# --- REUSABLE HELPERS FOR OTHER COGS ---

def get_guild_config(guild_id: int) -> dict:
    """Fetch (or auto-create) a server's configuration and verify Pro expiration."""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS guild_config (
            guild_id INTEGER PRIMARY KEY,
            tier TEXT NOT NULL DEFAULT 'free',
            pro_expires_at INTEGER DEFAULT 0,
            osrs_enabled INTEGER NOT NULL DEFAULT 1,
            bingo_enabled INTEGER NOT NULL DEFAULT 1,
            tickets_enabled INTEGER NOT NULL DEFAULT 1,
            embed_color TEXT NOT NULL DEFAULT '#D4AF37',
            xp_name TEXT NOT NULL DEFAULT 'XP'
        )
    """)
    cursor.execute("SELECT * FROM guild_config WHERE guild_id = ?", (guild_id,))
    row = cursor.fetchone()

    if not row:
        cursor.execute("INSERT INTO guild_config (guild_id) VALUES (?)", (guild_id,))
        conn.commit()
        cursor.execute("SELECT * FROM guild_config WHERE guild_id = ?", (guild_id,))
        row = cursor.fetchone()

    config = {
        "guild_id": row[0],
        "tier": row[1],
        "pro_expires_at": row[2],
        "osrs_enabled": bool(row[3]),
        "bingo_enabled": bool(row[4]),
        "tickets_enabled": bool(row[5]),
        "embed_color": row[6],
        "xp_name": row[7],
    }

    now = int(time.time())
    if config["tier"] == "pro" and config["pro_expires_at"] != 0 and config["pro_expires_at"] < now:
        cursor.execute(
            "UPDATE guild_config SET tier = 'free', embed_color = '#D4AF37', xp_name = 'XP' WHERE guild_id = ?",
            (guild_id,)
        )
        conn.commit()
        config["tier"] = "free"
        config["embed_color"] = "#D4AF37"
        config["xp_name"] = "XP"

    conn.close()
    return config

def is_pro_guild(guild_id: int) -> bool:
    """Quick boolean check for Pro status."""
    return get_guild_config(guild_id)["tier"] == "pro"

def is_module_enabled(guild_id: int, module_name: str) -> bool:
    """Check if 'osrs', 'bingo', or 'tickets' is enabled in this server."""
    cfg = get_guild_config(guild_id)
    return cfg.get(f"{module_name}_enabled", True)

def get_guild_color(guild_id: int) -> discord.Color:
    """Return the server's custom Pro hex color (or default Wise Old Man gold)."""
    hex_str = get_guild_config(guild_id)["embed_color"].lstrip("#")
    try:
        return discord.Color(int(hex_str, 16))
    except ValueError:
        return discord.Color.gold()

# --- MAIN CONFIG & PAYWALL COG ---

class Config(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.conn = sqlite3.connect(db_path)
        self.cursor = self.conn.cursor()
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS guild_config (
                guild_id INTEGER PRIMARY KEY,
                tier TEXT NOT NULL DEFAULT 'free',
                pro_expires_at INTEGER DEFAULT 0,
                osrs_enabled INTEGER NOT NULL DEFAULT 1,
                bingo_enabled INTEGER NOT NULL DEFAULT 1,
                tickets_enabled INTEGER NOT NULL DEFAULT 1,
                embed_color TEXT NOT NULL DEFAULT '#D4AF37',
                xp_name TEXT NOT NULL DEFAULT 'XP'
            )
        """)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS premium_licenses (
                license_key TEXT PRIMARY KEY,
                tier TEXT NOT NULL DEFAULT 'pro',
                duration_days INTEGER NOT NULL,
                redeemed_by_guild INTEGER,
                redeemed_at INTEGER
            )
        """)
        self.conn.commit()

    def generate_key_string(self) -> str:
        alphabet = string.ascii_uppercase + string.digits
        part1 = "".join(secrets.choice(alphabet) for _ in range(4))
        part2 = "".join(secrets.choice(alphabet) for _ in range(4))
        return f"WOM-PRO-{part1}-{part2}"

    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.command(name="settings", description="View this server's active modules, tier status, and branding")
    async def settings(self, interaction: discord.Interaction):
        cfg = get_guild_config(interaction.guild.id)
        color = get_guild_color(interaction.guild.id)

        if cfg["tier"] == "pro":
            expiry_text = f"<t:{cfg['pro_expires_at']}:R>" if cfg["pro_expires_at"] else "Lifetime"
            tier_display = f"⭐ **PRO** (Expires {expiry_text})"
        else:
            tier_display = "🆓 **Free Tier** *(Use `/redeem` to unlock Pro branding & limits)*"

        modules_status = (
            f"• **OSRS Module:** {'✅ Enabled' if cfg['osrs_enabled'] else '❌ Disabled'}\n"
            f"• **Bingo Events:** {'✅ Enabled' if cfg['bingo_enabled'] else '❌ Disabled'}\n"
            f"• **Trade Tickets:** {'✅ Enabled' if cfg['tickets_enabled'] else '❌ Disabled'}"
        )

        branding_status = (
            f"• **Embed Color:** `{cfg['embed_color']}`\n"
            f"• **Currency / XP Name:** `{cfg['xp_name']}`"
        )

        embed = discord.Embed(
            title=f"⚙️ Server Configuration — {interaction.guild.name}",
            color=color,
            timestamp=discord.utils.utcnow()
        )
        embed.add_field(name="Plan & License", value=tier_display, inline=False)
        embed.add_field(name="Active Modules", value=modules_status, inline=False)
        embed.add_field(name="Custom Branding (Pro)", value=branding_status, inline=False)
        await interaction.response.send_message(embed=embed, ephemeral=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.describe(
        module="Which module to toggle",
        enabled="Turn this module ON (True) or OFF (False)"
    )
    @app_commands.choices(module=[
        app_commands.Choice(name="OSRS (Grand Exchange & Shooting Stars)", value="osrs"),
        app_commands.Choice(name="Clan Bingo Scoreboard", value="bingo"),
        app_commands.Choice(name="Trade & Support Tickets", value="tickets"),
    ])
    @app_commands.command(name="modules", description="Enable or disable bot modules for this server")
    async def modules(self, interaction: discord.Interaction, module: app_commands.Choice[str], enabled: bool):
        get_guild_config(interaction.guild.id)
        column = f"{module.value}_enabled"
        self.cursor.execute(
            f"UPDATE guild_config SET {column} = ? WHERE guild_id = ?",
            (1 if enabled else 0, interaction.guild.id)
        )
        self.conn.commit()

        state = "✅ **ENABLED**" if enabled else "❌ **DISABLED**"
        await interaction.response.send_message(
            f"⚙️ **{module.name}** is now {state} for **{interaction.guild.name}**.",
            ephemeral=True
        )

    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.describe(
        hex_color="Hex color code (e.g. #5865F2 or #00FF99)",
        xp_name="Custom name for chat XP/points (e.g. GP, Credits, Rep)"
    )
    @app_commands.command(name="customize", description="[PRO] Customize the bot's embed accent color and XP currency name")
    async def customize(
        self,
        interaction: discord.Interaction,
        hex_color: str | None = None,
        xp_name: app_commands.Range[str, 1, 20] | None = None
    ):
        cfg = get_guild_config(interaction.guild.id)
        if cfg["tier"] != "pro":
            embed = discord.Embed(
                title="🔒 Pro Feature Locked",
                description=(
                    "Custom embed branding and custom XP currency names require a **Wise Old Man Pro** license.\n\n"
                    "Already have a key? Activate it anytime with `/redeem <license_key>`!"
                ),
                color=discord.Color.orange()
            )
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return

        if not hex_color and not xp_name:
            await interaction.response.send_message("❌ Provide at least a `hex_color` or `xp_name` to update.", ephemeral=True)
            return

        if hex_color:
            clean_hex = hex_color.strip()
            if not clean_hex.startswith("#"):
                clean_hex = f"#{clean_hex}"
            if len(clean_hex) != 7:
                await interaction.response.send_message("❌ Invalid hex color. Use a 6-digit hex code like `#5865F2`.", ephemeral=True)
                return
            try:
                int(clean_hex[1:], 16)
            except ValueError:
                await interaction.response.send_message("❌ Invalid hex characters. Use `0-9` and `A-F` (e.g. `#00FF99`).", ephemeral=True)
                return
            self.cursor.execute("UPDATE guild_config SET embed_color = ? WHERE guild_id = ?", (clean_hex.upper(), interaction.guild.id))

        if xp_name:
            self.cursor.execute("UPDATE guild_config SET xp_name = ? WHERE guild_id = ?", (xp_name.strip(), interaction.guild.id))

        self.conn.commit()
        new_color = get_guild_color(interaction.guild.id)
        updated_cfg = get_guild_config(interaction.guild.id)

        embed = discord.Embed(
            title="🎨 Server Branding Updated",
            description=(
                f"**Embed Color:** `{updated_cfg['embed_color']}`\n"
                f"**Currency / XP Name:** `{updated_cfg['xp_name']}`"
            ),
            color=new_color
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)
    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.describe(license_key="Your WOM-PRO-XXXX-XXXX license key")
    @app_commands.command(name="redeem", description="Activate a Wise Old Man Pro license key on this server")
    async def redeem(self, interaction: discord.Interaction, license_key: str):
        clean_key = license_key.strip().upper()
        master_key = os.getenv("MASTER_KEY", "").strip().upper()

        # 1. Owner-only reusable Master Key from .env
        if master_key and clean_key == master_key:
            if not await self.bot.is_owner(interaction.user):
                await interaction.response.send_message("❌ Invalid license key. Double-check the code and try again.", ephemeral=True)
                return

            get_guild_config(interaction.guild.id)
            self.cursor.execute(
                "UPDATE guild_config SET tier = 'pro', pro_expires_at = 0 WHERE guild_id = ?",
                (interaction.guild.id,)
            )
            self.conn.commit()
            await interaction.response.send_message(
                f"👑 **Master License Activated!** **{interaction.guild.name}** now has **Lifetime PRO** access.",
                ephemeral=True
            )
            return

        # 2. Standard one-time database license keys
        self.cursor.execute(
            "SELECT tier, duration_days, redeemed_by_guild FROM premium_licenses WHERE license_key = ?",
            (clean_key,)
        )
        row = self.cursor.fetchone()

        if not row:
            await interaction.response.send_message("❌ Invalid license key. Double-check the code and try again.", ephemeral=True)
            return

        tier, duration_days, redeemed_by = row
        if redeemed_by is not None:
            await interaction.response.send_message("❌ This license key has already been redeemed.", ephemeral=True)
            return

        now = int(time.time())
        cfg = get_guild_config(interaction.guild.id)

        base_time = max(now, cfg["pro_expires_at"]) if cfg["tier"] == "pro" else now
        new_expiry = 0 if duration_days == 0 else base_time + (duration_days * 86400)

        self.cursor.execute(
            "UPDATE premium_licenses SET redeemed_by_guild = ?, redeemed_at = ? WHERE license_key = ?",
            (interaction.guild.id, now, clean_key)
        )
        self.cursor.execute(
            "UPDATE guild_config SET tier = ?, pro_expires_at = ? WHERE guild_id = ?",
            (tier, new_expiry, interaction.guild.id)
        )
        self.conn.commit()

        expiry_msg = "**Lifetime**" if new_expiry == 0 else f"until <t:{new_expiry}:F>"
        embed = discord.Embed(
            title="🎉 Wise Old Man Pro Activated!",
            description=(
                f"**{interaction.guild.name}** now has **PRO** access {expiry_msg}!\n\n"
                "You can now use `/customize` to set custom embed colors and XP currency names."
            ),
            color=discord.Color.gold()
        )
        await interaction.response.send_message(embed=embed)

    @app_commands.describe(days="Duration in days (e.g. 30 for 1 month, 365 for 1 year, 0 for Lifetime)")
    @app_commands.command(name="genkey", description="[BOT OWNER] Generate a new Pro license key")
    async def genkey(self, interaction: discord.Interaction, days: app_commands.Range[int, 0, 3650] = 30):
        if not await self.bot.is_owner(interaction.user):
            await interaction.response.send_message("❌ Only the bot owner can generate license keys.", ephemeral=True)
            return

        while True:
            key = self.generate_key_string()
            try:
                self.cursor.execute(
                    "INSERT INTO premium_licenses (license_key, tier, duration_days) VALUES (?, 'pro', ?)",
                    (key, days)
                )
                self.conn.commit()
                break
            except sqlite3.IntegrityError:
                continue

        duration_label = "Lifetime" if days == 0 else f"{days} days"
        await interaction.response.send_message(
            f"🔑 **New Pro License Key Generated**\n"
            f"• **Key:** `{key}`\n"
            f"• **Duration:** {duration_label}\n"
            f"*(Share this key with a server admin to redeem via `/redeem`)*",
            ephemeral=True
        )

async def setup(bot: commands.Bot):
    await bot.add_cog(Config(bot))

    