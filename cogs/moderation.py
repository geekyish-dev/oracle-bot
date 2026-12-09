import os
import sqlite3
import time
from datetime import timedelta
import discord
from discord import app_commands
from discord.ext import commands

db_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "oracle.db")

class Moderation(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.conn = sqlite3.connect(db_path)
        self.cursor = self.conn.cursor()
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS warnings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                mod_id INTEGER NOT NULL,
                reason TEXT NOT NULL,
                created_at INTEGER NOT NULL
            )
        """)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS mod_settings (
                guild_id INTEGER PRIMARY KEY,
                log_channel_id INTEGER
            )
        """)
        self.conn.commit()

    async def send_mod_log(self, guild: discord.Guild, title: str, color: discord.Color, fields: list[tuple[str, str]]):
        self.cursor.execute("SELECT log_channel_id FROM mod_settings WHERE guild_id = ?", (guild.id,))
        row = self.cursor.fetchone()
        if not row or not row[0]:
            return
        channel = guild.get_channel(row[0])
        if not channel:
            return
        embed = discord.Embed(title=title, color=color, timestamp=discord.utils.utcnow())
        for name, val in fields:
            embed.add_field(name=name, value=val, inline=False)
        await channel.send(embed=embed)

    def can_moderate(self, interaction: discord.Interaction, target: discord.Member) -> str | None:
        if target.id == interaction.user.id:
            return "❌ You cannot moderate yourself."
        if target.id == interaction.guild.owner_id:
            return "❌ You cannot moderate the server owner."
        if target.top_role >= interaction.user.top_role and interaction.user.id != interaction.guild.owner_id:
            return "❌ That member has an equal or higher role than you."
        if target.top_role >= interaction.guild.me.top_role:
            return "❌ My role needs to be higher than that member's role in Server Settings."
        return None

    @app_commands.command(name="modlog", description="Set the channel where moderation actions are automatically logged")
    @app_commands.describe(channel="The staff channel for audit logs (e.g. #mod-logs)")
    @app_commands.checks.has_permissions(manage_guild=True)
    async def modlog(self, interaction: discord.Interaction, channel: discord.TextChannel):
        self.cursor.execute("INSERT OR REPLACE INTO mod_settings (guild_id, log_channel_id) VALUES (?, ?)", (interaction.guild.id, channel.id))
        self.conn.commit()
        await interaction.response.send_message(f"✅ Moderation audit logs will now be sent to {channel.mention}.", ephemeral=True)

    @app_commands.command(name="purge", description="Delete a number of messages from this channel")
    @app_commands.describe(amount="Number of messages to delete (1-100)")
    @app_commands.checks.has_permissions(manage_messages=True)
    async def purge(self, interaction: discord.Interaction, amount: app_commands.Range[int, 1, 100]):
        await interaction.response.defer(ephemeral=True)
        deleted = await interaction.channel.purge(limit=amount)
        await interaction.followup.send(f"Deleted **{len(deleted)}** messages.", ephemeral=True)
        await self.send_mod_log(
            interaction.guild, "🧹 Messages Purged", discord.Color.light_grey(),
            [("Channel", interaction.channel.mention), ("Moderator", interaction.user.mention), ("Count", str(len(deleted)))]
        )

    @app_commands.command(name="timeout", description="Mute/timeout a member so they cannot chat or join voice")
    @app_commands.describe(member="The member to mute", minutes="Duration in minutes (1-40320)", reason="Reason for the timeout")
    @app_commands.checks.has_permissions(moderate_members=True)
    async def timeout(self, interaction: discord.Interaction, member: discord.Member, minutes: app_commands.Range[int, 1, 40320], reason: str = "No reason provided"):
        err = self.can_moderate(interaction, member)
        if err:
            await interaction.response.send_message(err, ephemeral=True)
            return
        await member.timeout(timedelta(minutes=minutes), reason=f"{reason} (by {interaction.user})")
        await interaction.response.send_message(f"🔇 **{member.mention}** has been timed out for **{minutes} minute(s)**.\n**Reason:** {reason}")
        await self.send_mod_log(
            interaction.guild, "🔇 Member Timed Out", discord.Color.orange(),
            [("User", f"{member.mention} ({member.id})"), ("Moderator", interaction.user.mention), ("Duration", f"{minutes} mins"), ("Reason", reason)]
        )

    @app_commands.command(name="unmute", description="Remove an active timeout/mute from a member")
    @app_commands.describe(member="The member to unmute")
    @app_commands.checks.has_permissions(moderate_members=True)
    async def unmute(self, interaction: discord.Interaction, member: discord.Member):
        await member.timeout(None, reason=f"Unmuted by {interaction.user}")
        await interaction.response.send_message(f"🔊 **{member.mention}** has been unmuted by {interaction.user.mention}.")
        await self.send_mod_log(
            interaction.guild, "🔊 Member Unmuted", discord.Color.green(),
            [("User", f"{member.mention} ({member.id})"), ("Moderator", interaction.user.mention)]
        )

    @app_commands.command(name="warn", description="Issue and log a formal warning for a member")
    @app_commands.describe(member="The member to warn", reason="Rule broken or reason for warning")
    @app_commands.checks.has_permissions(moderate_members=True)
    async def warn(self, interaction: discord.Interaction, member: discord.Member, reason: str):
        err = self.can_moderate(interaction, member)
        if err:
            await interaction.response.send_message(err, ephemeral=True)
            return
        self.cursor.execute(
            "INSERT INTO warnings (guild_id, user_id, mod_id, reason, created_at) VALUES (?, ?, ?, ?, ?)",
            (interaction.guild.id, member.id, interaction.user.id, reason, int(time.time()))
        )
        self.conn.commit()
        self.cursor.execute("SELECT COUNT(*) FROM warnings WHERE guild_id = ? AND user_id = ?", (interaction.guild.id, member.id))
        total_warns = self.cursor.fetchone()[0]
        await interaction.response.send_message(f"⚠️ **{member.mention}** has been warned (**Warning #{total_warns}**).\n**Reason:** {reason}")
        await self.send_mod_log(
            interaction.guild, f"⚠️ Warning #{total_warns} Issued", discord.Color.gold(),
            [("User", f"{member.mention} ({member.id})"), ("Moderator", interaction.user.mention), ("Reason", reason)]
        )

    @app_commands.command(name="warnings", description="View a member's warning history")
    @app_commands.describe(member="The member to inspect")
    @app_commands.checks.has_permissions(moderate_members=True)
    async def warnings(self, interaction: discord.Interaction, member: discord.Member):
        self.cursor.execute("SELECT id, mod_id, reason, created_at FROM warnings WHERE guild_id = ? AND user_id = ? ORDER BY id DESC LIMIT 10", (interaction.guild.id, member.id))
        rows = self.cursor.fetchall()
        if not rows:
            await interaction.response.send_message(f"✅ **{member.display_name}** has 0 warnings.", ephemeral=True)
            return
        lines = [f"**#{wid}** • <t:{ts}:d> by <@{mod_id}>: {reason}" for wid, mod_id, reason, ts in rows]
        embed = discord.Embed(title=f"⚠️ Warnings for {member.display_name} ({len(rows)} shown)", description="\n".join(lines), color=discord.Color.gold())
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="kick", description="Kick a member from the server")
    @app_commands.describe(member="The member to kick", reason="Reason for the kick")
    @app_commands.checks.has_permissions(kick_members=True)
    async def kick(self, interaction: discord.Interaction, member: discord.Member, reason: str = "No reason provided"):
        err = self.can_moderate(interaction, member)
        if err:
            await interaction.response.send_message(err, ephemeral=True)
            return
        await member.kick(reason=f"{reason} (by {interaction.user})")
        await interaction.response.send_message(f"👢 **{member.name}** was kicked.\n**Reason:** {reason}")
        await self.send_mod_log(
            interaction.guild, "👢 Member Kicked", discord.Color.red(),
            [("User", f"{member.name} ({member.id})"), ("Moderator", interaction.user.mention), ("Reason", reason)]
        )

    @app_commands.command(name="ban", description="Ban a member from the server")
    @app_commands.describe(member="The member to ban", reason="Reason for the ban")
    @app_commands.checks.has_permissions(ban_members=True)
    async def ban(self, interaction: discord.Interaction, member: discord.Member, reason: str = "No reason provided"):
        err = self.can_moderate(interaction, member)
        if err:
            await interaction.response.send_message(err, ephemeral=True)
            return
        await member.ban(reason=f"{reason} (by {interaction.user})", delete_message_days=0)
        await interaction.response.send_message(f"🔨 **{member.name}** was banned.\n**Reason:** {reason}")
        await self.send_mod_log(
            interaction.guild, "🔨 Member Banned", discord.Color.dark_red(),
            [("User", f"{member.name} ({member.id})"), ("Moderator", interaction.user.mention), ("Reason", reason)]
        )

async def setup(bot: commands.Bot):
    await bot.add_cog(Moderation(bot))