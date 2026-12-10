import asyncio
import os
import random
import sqlite3
import time
import discord
from discord import app_commands
from discord.ext import commands
from cogs.config import is_module_enabled, get_guild_config, get_guild_color

db_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "oracle.db")

def xp_for_next_level(level: int) -> int:
    return 100 * (level ** 2)

class CloseTicketView(discord.ui.View):
    def __init__(self, conn: sqlite3.Connection):
        super().__init__(timeout=None)
        self.conn = conn

    @discord.ui.button(label="Close & Log Trade", style=discord.ButtonStyle.danger, custom_id="oracle_close_ticket")
    async def close_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.guild_permissions.manage_channels:
            await interaction.response.send_message("❌ Only staff can close trade tickets.", ephemeral=True)
            return
        await interaction.response.send_message("🔒 Closing trade ticket in 5 seconds...")
        cur = self.conn.cursor()
        cur.execute("DELETE FROM tickets WHERE channel_id = ?", (interaction.channel.id,))
        self.conn.commit()
        await asyncio.sleep(5)
        await interaction.channel.delete(reason=f"Trade ticket closed by {interaction.user}")

class OpenTicketView(discord.ui.View):
    def __init__(self, conn: sqlite3.Connection):
        super().__init__(timeout=None)
        self.conn = conn

    @discord.ui.button(label="Open Trade Ticket", style=discord.ButtonStyle.success, emoji="🤝", custom_id="oracle_open_ticket")
    async def open_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        guild = interaction.guild
        if not is_module_enabled(guild.id, "tickets"):
            await interaction.response.send_message("❌ Trade Tickets are currently disabled on this server.", ephemeral=True)
            return

        cur = self.conn.cursor()
        cur.execute("SELECT channel_id FROM tickets WHERE guild_id = ? AND opener_id = ?", (guild.id, interaction.user.id))
        existing = cur.fetchone()
        if existing and guild.get_channel(existing[0]):
            await interaction.response.send_message(f"❌ You already have an open ticket: <#{existing[0]}>", ephemeral=True)
            return

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            interaction.user: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
            guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True)
        }
        channel = await guild.create_text_channel(name=f"trade-{interaction.user.name[:15]}", overwrites=overwrites)
        cur.execute("INSERT INTO tickets (channel_id, guild_id, opener_id) VALUES (?, ?, ?)", (channel.id, guild.id, interaction.user.id))
        self.conn.commit()

        embed = discord.Embed(
            title="🤝 Marketplace Trade Ticket",
            description=f"Opened by {interaction.user.mention}.\nAn Admin can add the other trader using `/addtrader`.",
            color=get_guild_color(guild.id)
        )
        await channel.send(content=interaction.user.mention, embed=embed, view=CloseTicketView(self.conn))
        await interaction.response.send_message(f"✅ Trade ticket created: {channel.mention}", ephemeral=True)

class Community(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.conn = sqlite3.connect(db_path)
        self.cursor = self.conn.cursor()
        self.xp_cooldowns = {}
        self.feedback_cooldowns = {}

        self.cursor.execute("CREATE TABLE IF NOT EXISTS levels (guild_id INTEGER, user_id INTEGER, xp INTEGER DEFAULT 0, level INTEGER DEFAULT 1, PRIMARY KEY (guild_id, user_id))")
        self.cursor.execute("CREATE TABLE IF NOT EXISTS reaction_roles (guild_id INTEGER, message_id INTEGER, emoji TEXT, role_id INTEGER, PRIMARY KEY (message_id, emoji))")
        self.cursor.execute("CREATE TABLE IF NOT EXISTS tickets (channel_id INTEGER PRIMARY KEY, guild_id INTEGER, opener_id INTEGER, partner_id INTEGER)")
        self.cursor.execute("CREATE TABLE IF NOT EXISTS feedback_logs (id INTEGER PRIMARY KEY AUTOINCREMENT, target_id INTEGER, author_id INTEGER, rating TEXT, comment TEXT, created_at INTEGER)")
        self.conn.commit()

        self.bot.add_view(OpenTicketView(self.conn))
        self.bot.add_view(CloseTicketView(self.conn))

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return
        key = (message.guild.id, message.author.id)
        now = time.time()
        if now - self.xp_cooldowns.get(key, 0) < 60:
            return
        self.xp_cooldowns[key] = now

        self.cursor.execute("SELECT xp, level FROM levels WHERE guild_id = ? AND user_id = ?", key)
        row = self.cursor.fetchone()
        xp, level = row if row else (0, 1)
        xp += random.randint(15, 25)
        leveled_up = False
        while xp >= xp_for_next_level(level):
            level += 1
            leveled_up = True

        self.cursor.execute("INSERT OR REPLACE INTO levels (guild_id, user_id, xp, level) VALUES (?, ?, ?, ?)", (message.guild.id, message.author.id, xp, level))
        self.conn.commit()
        if leveled_up:
            await message.channel.send(f"🎉 {message.author.mention} leveled up to **Level {level}**!")

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent):
        if not payload.guild_id or payload.user_id == self.bot.user.id:
            return
        self.cursor.execute("SELECT role_id FROM reaction_roles WHERE message_id = ? AND emoji = ?", (payload.message_id, str(payload.emoji)))
        row = self.cursor.fetchone()
        if not row:
            return
        guild = self.bot.get_guild(payload.guild_id)
        role = guild.get_role(row[0]) if guild else None
        member = payload.member or (guild.get_member(payload.user_id) if guild else None)
        if role and member and not member.bot:
            try:
                await member.add_roles(role, reason="Wise Old Man Reaction Role")
            except discord.Forbidden:
                pass

    @commands.Cog.listener()
    async def on_raw_reaction_remove(self, payload: discord.RawReactionActionEvent):
        if not payload.guild_id or payload.user_id == self.bot.user.id:
            return
        self.cursor.execute("SELECT role_id FROM reaction_roles WHERE message_id = ? AND emoji = ?", (payload.message_id, str(payload.emoji)))
        row = self.cursor.fetchone()
        if not row:
            return
        guild = self.bot.get_guild(payload.guild_id)
        role = guild.get_role(row[0]) if guild else None
        member = guild.get_member(payload.user_id) if guild else None
        if role and member and not member.bot:
            try:
                await member.remove_roles(role, reason="Wise Old Man Reaction Role Removed")
            except discord.Forbidden:
                pass
    @app_commands.command(name="ping", description="Check if The Wise Old Man is online")
    async def ping(self, interaction: discord.Interaction):
        await interaction.response.send_message(f"Pong! Latency: {round(self.bot.latency * 1000)}ms")

    @app_commands.checks.has_permissions(manage_roles=True)
    @app_commands.describe(message_id="Right-click message -> Copy Message ID", emoji="Emoji users click", role="Role to grant")
    @app_commands.command(name="reactionrole", description="Bind an emoji reaction on any message/image to auto-give a role")
    async def reactionrole(self, interaction: discord.Interaction, message_id: str, emoji: str, role: discord.Role):
        if not message_id.isdigit():
            await interaction.response.send_message("❌ Please paste a valid numeric Message ID.", ephemeral=True)
            return
        msg_id = int(message_id)
        try:
            target_msg = await interaction.channel.fetch_message(msg_id)
            await target_msg.add_reaction(emoji.strip())
        except discord.NotFound:
            await interaction.response.send_message("❌ Message not found! Run `/reactionrole` in the **same channel** as that message.", ephemeral=True)
            return
        except discord.HTTPException:
            await interaction.response.send_message("❌ Invalid emoji!", ephemeral=True)
            return

        self.cursor.execute("INSERT OR REPLACE INTO reaction_roles (guild_id, message_id, emoji, role_id) VALUES (?, ?, ?, ?)", (interaction.guild.id, msg_id, emoji.strip(), role.id))
        self.conn.commit()
        await interaction.response.send_message(f"✅ Reaction role linked! Clicking {emoji.strip()} will grant {role.mention}.", ephemeral=True)

    @app_commands.checks.has_permissions(manage_channels=True)
    @app_commands.command(name="ticketpanel", description="Post the Marketplace Trade Ticket button in this channel")
    async def ticketpanel(self, interaction: discord.Interaction):
        if not is_module_enabled(interaction.guild.id, "tickets"):
            await interaction.response.send_message("❌ The **Trade & Support Tickets** module is disabled on this server. An admin can enable it with `/modules`.", ephemeral=True)
            return

        embed = discord.Embed(
            title="🤝 Start a Verified Trade",
            description="All marketplace trades must take place inside a private staff-monitored ticket.\n\nClick **Open Trade Ticket** below to create your private channel.",
            color=get_guild_color(interaction.guild.id)
        )
        await interaction.channel.send(embed=embed, view=OpenTicketView(self.conn))
        await interaction.response.send_message("✅ Trade ticket panel posted!", ephemeral=True)

    @app_commands.checks.has_permissions(manage_channels=True)
    @app_commands.describe(trader="The member to bring into this trade ticket")
    @app_commands.command(name="addtrader", description="Admin command: Add the other trader into this active trade ticket")
    async def addtrader(self, interaction: discord.Interaction, trader: discord.Member):
        if not is_module_enabled(interaction.guild.id, "tickets"):
            await interaction.response.send_message("❌ The **Trade & Support Tickets** module is disabled on this server. An admin can enable it with `/modules`.", ephemeral=True)
            return

        self.cursor.execute("SELECT opener_id FROM tickets WHERE channel_id = ?", (interaction.channel.id,))
        if not self.cursor.fetchone():
            await interaction.response.send_message("❌ Run this command inside an active trade ticket channel.", ephemeral=True)
            return
        await interaction.channel.set_permissions(trader, view_channel=True, send_messages=True, read_message_history=True)
        self.cursor.execute("UPDATE tickets SET partner_id = ? WHERE channel_id = ?", (trader.id, interaction.channel.id))
        self.conn.commit()
        await interaction.response.send_message(f"✅ {trader.mention} has been added to this trade ticket by {interaction.user.mention}.")

    @app_commands.describe(member="Optional member to check")
    @app_commands.command(name="rank", description="Check your current level and XP")
    async def rank(self, interaction: discord.Interaction, member: discord.Member = None):
        target = member or interaction.user
        cfg = get_guild_config(interaction.guild.id)
        xp_label = cfg["xp_name"]

        self.cursor.execute("SELECT xp, level FROM levels WHERE guild_id = ? AND user_id = ?", (interaction.guild.id, target.id))
        row = self.cursor.fetchone()
        xp, level = row if row else (0, 1)

        embed = discord.Embed(title=f"📊 {target.display_name}'s Rank", color=get_guild_color(interaction.guild.id))
        embed.set_thumbnail(url=target.display_avatar.url)
        embed.add_field(name="Level", value=f"**{level}**", inline=True)
        embed.add_field(name=xp_label, value=f"**{xp} / {xp_for_next_level(level)} {xp_label}**", inline=True)
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="leaderboard", description="Show the top 10 highest-level members in this server")
    async def leaderboard(self, interaction: discord.Interaction):
        cfg = get_guild_config(interaction.guild.id)
        xp_label = cfg["xp_name"]

        self.cursor.execute("SELECT user_id, level, xp FROM levels WHERE guild_id = ? ORDER BY level DESC, xp DESC LIMIT 10", (interaction.guild.id,))
        rows = self.cursor.fetchall()
        if not rows:
            await interaction.response.send_message(f"No {xp_label} recorded yet—start chatting to get on the board!")
            return
        lines = [f"**#{i}** <@{uid}> — Level **{lvl}** ({xp} {xp_label})" for i, (uid, lvl, xp) in enumerate(rows, start=1)]
        await interaction.response.send_message(embed=discord.Embed(title=f"🏆 {interaction.guild.name} Leaderboard", description="\n".join(lines), color=get_guild_color(interaction.guild.id)))

    @app_commands.describe(user="User you traded with", rating="Positive or Negative", comment="Short description")
    @app_commands.choices(rating=[app_commands.Choice(name="Positive (+)", value="positive"), app_commands.Choice(name="Negative (-)", value="negative")])
    @app_commands.command(name="feedback", description="Leave positive or negative marketplace feedback for a user")
    async def feedback(self, interaction: discord.Interaction, user: discord.User, rating: app_commands.Choice[str], comment: app_commands.Range[str, 3, 200]):
        if user.id == interaction.user.id or user.bot:
            await interaction.response.send_message("❌ You cannot leave feedback for yourself or a bot.", ephemeral=True)
            return
        pair, now = (interaction.user.id, user.id), time.time()
        if now - self.feedback_cooldowns.get(pair, 0) < 3600:
            mins_left = int((3600 - (now - self.feedback_cooldowns[pair])) // 60) + 1
            await interaction.response.send_message(f"⏳ Already left feedback recently. Try again in **{mins_left}m**.", ephemeral=True)
            return
        self.feedback_cooldowns[pair] = now
        self.cursor.execute("INSERT INTO feedback_logs (target_id, author_id, rating, comment, created_at) VALUES (?, ?, ?, ?, ?)", (user.id, interaction.user.id, rating.value, comment, int(now)))
        self.conn.commit()
        is_pos = rating.value == "positive"
        embed = discord.Embed(
            title="✅ Positive Feedback Logged" if is_pos else "⚠️ Negative Feedback Logged",
            description=f"**Recipient:** {user.mention} ({user.id})\n**From:** {interaction.user.mention}\n**Comment:** {comment}",
            color=discord.Color.green() if is_pos else discord.Color.red()
        )
        await interaction.response.send_message(embed=embed)

    @app_commands.describe(user="Optional user to check")
    @app_commands.command(name="rep", description="Check a user's marketplace feedback score and recent reviews")
    async def rep(self, interaction: discord.Interaction, user: discord.User = None):
        target = user or interaction.user
        self.cursor.execute("SELECT COUNT(*) FROM feedback_logs WHERE target_id = ? AND rating = 'positive'", (target.id,))
        pos_count = self.cursor.fetchone()[0]
        self.cursor.execute("SELECT COUNT(*) FROM feedback_logs WHERE target_id = ? AND rating = 'negative'", (target.id,))
        neg_count = self.cursor.fetchone()[0]
        total = pos_count + neg_count
        trust_pct = f"{round((pos_count / total) * 100)}%" if total > 0 else "N/A"
        self.cursor.execute("SELECT author_id, rating, comment FROM feedback_logs WHERE target_id = ? ORDER BY id DESC LIMIT 5", (target.id,))
        recent = self.cursor.fetchall()

        embed = discord.Embed(title=f"🛡️ {target.display_name}'s Marketplace Reputation", description=f"**Account ID:** {target.id}", color=discord.Color.green() if pos_count >= neg_count else discord.Color.red())
        embed.set_thumbnail(url=target.display_avatar.url)
        embed.add_field(name="Positive (+)", value=f"**+{pos_count}**", inline=True)
        embed.add_field(name="Negative (-)", value=f"**-{neg_count}**", inline=True)
        embed.add_field(name="Trust Score", value=f"**{trust_pct}**", inline=True)
        if recent:
            lines = [f"{'🟢' if r == 'positive' else '🔴'} **<@{aid}>:** {c}" for aid, r, c in recent]
            embed.add_field(name="Recent Reviews (Last 5)", value="\n".join(lines), inline=False)
        else:
            embed.add_field(name="Recent Reviews", value="No feedback recorded yet.", inline=False)
        await interaction.response.send_message(embed=embed)

async def setup(bot: commands.Bot):
    await bot.add_cog(Community(bot))
