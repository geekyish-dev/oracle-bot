import os
import sqlite3
import time
import discord
from discord import app_commands
from discord.ext import commands
from cogs.config import is_module_enabled, is_pro_guild, get_guild_color

db_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "oracle.db")

class Bingo(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.conn = sqlite3.connect(db_path)
        self.cursor = self.conn.cursor()
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS bingo_events (
                guild_id INTEGER PRIMARY KEY,
                title TEXT NOT NULL,
                end_timestamp INTEGER NOT NULL,
                prize_1st TEXT NOT NULL,
                prize_2nd TEXT NOT NULL,
                prize_3rd TEXT NOT NULL,
                extra_prizes TEXT
            )
        """)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS bingo_teams (
                guild_id INTEGER NOT NULL,
                team_name TEXT NOT NULL,
                points INTEGER DEFAULT 0,
                PRIMARY KEY (guild_id, team_name)
            )
        """)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS bingo_members (
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                team_name TEXT NOT NULL,
                PRIMARY KEY (guild_id, user_id)
            )
        """)
        self.conn.commit()

    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.describe(
        title="Name of the Bingo event (e.g. Summer PvM Bingo)",
        duration_hours="How many hours until the event ends (e.g. 168 for 7 days)",
        first_prize="1st Place Prize (e.g. 150M GP)",
        second_prize="2nd Place Prize (e.g. 75M GP)",
        third_prize="3rd Place Prize (e.g. 30M GP)",
        extra_prizes="Extra bounty slots (e.g. First Pet: 25M GP | Most Purples: 20M GP)"
    )
    @app_commands.command(name="bingo_create", description="Create or reset an OSRS Clan Bingo event with countdown & prize slots")
    async def bingo_create(
        self,
        interaction: discord.Interaction,
        title: str,
        duration_hours: app_commands.Range[int, 1, 720],
        first_prize: str,
        second_prize: str,
        third_prize: str,
        extra_prizes: str = "None"
    ):
        if not is_module_enabled(interaction.guild.id, "bingo"):
            await interaction.response.send_message("❌ The **Clan Bingo** module is disabled on this server. An admin can enable it with `/modules`.", ephemeral=True)
            return

        end_ts = int(time.time()) + (duration_hours * 3600)
        self.cursor.execute("DELETE FROM bingo_teams WHERE guild_id = ?", (interaction.guild.id,))
        self.cursor.execute("DELETE FROM bingo_members WHERE guild_id = ?", (interaction.guild.id,))
        self.cursor.execute(
            """
            INSERT OR REPLACE INTO bingo_events
            (guild_id, title, end_timestamp, prize_1st, prize_2nd, prize_3rd, extra_prizes)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (interaction.guild.id, title, end_ts, first_prize, second_prize, third_prize, extra_prizes)
        )
        self.conn.commit()
        await interaction.response.send_message(
            f"🎲 **{title}** created! Ends <t:{end_ts}:R> (<t:{end_ts}:F>).\n"
            f"Use `/bingo_team` to assign players to teams and `/bingo_board` to display the live board!"
        )

    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.describe(team_name="Team name (e.g. Team Zamorak)", member="The server member to place on this team")
    @app_commands.command(name="bingo_team", description="Assign a player to a Bingo team (creates the team automatically)")
    async def bingo_team(self, interaction: discord.Interaction, team_name: str, member: discord.Member):
        if not is_module_enabled(interaction.guild.id, "bingo"):
            await interaction.response.send_message("❌ The **Clan Bingo** module is disabled on this server. An admin can enable it with `/modules`.", ephemeral=True)
            return

        clean_team = team_name.strip()

        # Check Free tier 2-team limit when creating a new team
        self.cursor.execute(
            "SELECT team_name FROM bingo_teams WHERE guild_id = ? AND LOWER(team_name) = LOWER(?)",
            (interaction.guild.id, clean_team)
        )
        existing_team = self.cursor.fetchone()

        if not existing_team and not is_pro_guild(interaction.guild.id):
            self.cursor.execute("SELECT COUNT(*) FROM bingo_teams WHERE guild_id = ?", (interaction.guild.id,))
            team_count = self.cursor.fetchone()[0]
            if team_count >= 2:
                await interaction.response.send_message(
                    "🔒 **Free Tier Limit Reached:** Free servers can create up to **2 Bingo teams** per event. Upgrade to **Pro** via `/redeem` for unlimited teams!",
                    ephemeral=True
                )
                return

        self.cursor.execute(
            "INSERT OR IGNORE INTO bingo_teams (guild_id, team_name, points) VALUES (?, ?, 0)",
            (interaction.guild.id, clean_team)
        )
        self.cursor.execute(
            "INSERT OR REPLACE INTO bingo_members (guild_id, user_id, team_name) VALUES (?, ?, ?)",
            (interaction.guild.id, member.id, clean_team)
        )
        self.conn.commit()
        await interaction.response.send_message(f"✅ Added {member.mention} to **{clean_team}**!")

    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.describe(team_name="Exact team name", points="Points to add (use negative like -5 to subtract)")
    @app_commands.command(name="bingo_points", description="Add or subtract points for a Bingo team")
    async def bingo_points(self, interaction: discord.Interaction, team_name: str, points: int):
        if not is_module_enabled(interaction.guild.id, "bingo"):
            await interaction.response.send_message("❌ The **Clan Bingo** module is disabled on this server. An admin can enable it with `/modules`.", ephemeral=True)
            return

        clean_team = team_name.strip()
        self.cursor.execute(
            "SELECT points FROM bingo_teams WHERE guild_id = ? AND LOWER(team_name) = LOWER(?)",
            (interaction.guild.id, clean_team)
        )
        row = self.cursor.fetchone()
        if not row:
            await interaction.response.send_message(f"❌ Team **{clean_team}** not found.", ephemeral=True)
            return

        new_total = max(0, row[0] + points)
        self.cursor.execute(
            "UPDATE bingo_teams SET points = ? WHERE guild_id = ? AND LOWER(team_name) = LOWER(?)",
            (new_total, interaction.guild.id, clean_team)
        )
        self.conn.commit()
        await interaction.response.send_message(f"🏆 **{clean_team}** now has **{new_total} pts** ({points:+d})!")

    @app_commands.command(name="bingo_board", description="Display the live OSRS Clan Bingo countdown, prizes, teams & scores")
    async def bingo_board(self, interaction: discord.Interaction):
        if not is_module_enabled(interaction.guild.id, "bingo"):
            await interaction.response.send_message("❌ The **Clan Bingo** module is disabled on this server. An admin can enable it with `/modules`.", ephemeral=True)
            return

        self.cursor.execute(
            "SELECT title, end_timestamp, prize_1st, prize_2nd, prize_3rd, extra_prizes FROM bingo_events WHERE guild_id = ?",
            (interaction.guild.id,)
        )
        event = self.cursor.fetchone()
        if not event:
            await interaction.response.send_message("❌ No active Bingo event yet! An admin can start one with `/bingo_create`.")
            return

        title, end_ts, p1, p2, p3, extra = event
        status_line = f"⏳ **Ends:** <t:{end_ts}:R> (<t:{end_ts}:F>)" if time.time() < end_ts else "🏁 **Status:** Event Ended!"

        embed = discord.Embed(title=f"🎲 {title}", description=status_line, color=get_guild_color(interaction.guild.id))
        embed.add_field(
            name="💰 Prize Pool",
            value=f"🥇 **1st Place:** {p1}\n🥈 **2nd Place:** {p2}\n🥉 **3rd Place:** {p3}\n✨ **Extra Bounties:** {extra}",
            inline=False
        )

        self.cursor.execute("SELECT team_name, points FROM bingo_teams WHERE guild_id = ? ORDER BY points DESC", (interaction.guild.id,))
        teams = self.cursor.fetchall()
        if teams:
            for rank_idx, (t_name, pts) in enumerate(teams, start=1):
                self.cursor.execute("SELECT user_id FROM bingo_members WHERE guild_id = ? AND team_name = ?", (interaction.guild.id, t_name))
                members = [f"<@{r[0]}>" for r in self.cursor.fetchall()]
                roster = ", ".join(members) if members else "*No players assigned yet*"
                embed.add_field(name=f"#{rank_idx} {t_name} — {pts} pts", value=roster, inline=False)
        else:
            embed.add_field(name="Teams", value="No teams created yet—admins can use `/bingo_team`.", inline=False)

        await interaction.response.send_message(embed=embed)

async def setup(bot: commands.Bot):
    await bot.add_cog(Bingo(bot))
