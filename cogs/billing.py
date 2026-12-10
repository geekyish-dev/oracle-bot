import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import string
import time
import aiohttp
from aiohttp import web
import discord
from discord import app_commands
from discord.ext import commands
from cogs.config import get_guild_color

db_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "oracle.db")

AMOUNT_TO_DAYS = {
    499: 30,     # £4.99  -> 30 Days
    3999: 365,   # £39.99 -> 1 Year
    6999: 0,     # £69.99 -> Lifetime
}

class Billing(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.conn = sqlite3.connect(db_path)
        self.cursor = self.conn.cursor()
        self.runner = None
        self.bot.loop.create_task(self.start_webhook_server())

    def cog_unload(self):
        if self.runner:
            self.bot.loop.create_task(self.runner.cleanup())

    def generate_unique_key(self) -> str:
        alphabet = string.ascii_uppercase + string.digits
        while True:
            part1 = "".join(secrets.choice(alphabet) for _ in range(4))
            part2 = "".join(secrets.choice(alphabet) for _ in range(4))
            key = f"WOM-PRO-{part1}-{part2}"
            self.cursor.execute("SELECT 1 FROM premium_licenses WHERE license_key = ?", (key,))
            if not self.cursor.fetchone():
                return key

    def verify_stripe_signature(self, payload: bytes, sig_header: str, secret: str) -> bool:
        if not sig_header or not secret or secret == "whsec_placeholder":
            return False
        parts = dict(item.split("=", 1) for item in sig_header.split(",") if "=" in item)
        timestamp = parts.get("t")
        signature = parts.get("v1")
        if not timestamp or not signature:
            return False
        if abs(time.time() - int(timestamp)) > 300:
            return False
        signed_payload = f"{timestamp}.".encode("utf-8") + payload
        expected_sig = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected_sig, signature)

    def find_discord_user(self, raw_tag: str) -> discord.User | None:
        cleaned = raw_tag.strip().lstrip("@").lower()
        if not cleaned or cleaned == "not provided":
            return None
        for user in self.bot.users:
            if user.name.lower() == cleaned or str(user).lower() == cleaned or user.display_name.lower() == cleaned:
                return user
        return None

    async def send_key_email(self, to_email: str, license_key: str, duration_label: str) -> str:
        api_key = os.getenv("RESEND_API_KEY", "").strip()
        sender = os.getenv("SENDER_EMAIL", "onboarding@resend.dev").strip()
        if not api_key or not to_email or to_email == "Unknown":
            return "⚠️ Email skipped (no API key or email)"

        html_body = f"""
        <div style="font-family: Arial, sans-serif; max-width: 520px; margin: auto; padding: 24px; border: 1px solid #e5e7eb; border-radius: 10px;">
            <h2 style="color: #111827;">⭐ Thank You for Upgrading to Wise Old Man PRO!</h2>
            <p style="color: #374151;">Your <strong>{duration_label}</strong> Pro license key is ready:</p>
            <div style="background: #f3f4f6; padding: 14px; border-radius: 8px; font-size: 18px; font-weight: bold; letter-spacing: 1px; text-align: center; color: #111827;">
                {license_key}
            </div>
            <h3 style="color: #111827; margin-top: 20px;">How to Activate:</h3>
            <ol style="color: #374151; line-height: 1.6;">
                <li>Open the Discord server you want to upgrade (requires <strong>Manage Server</strong> permission).</li>
                <li>Run <code>/redeem {license_key}</code> in any channel.</li>
                <li>Enjoy custom embed colors (<code>/customize</code>), custom currency labels, and unlimited Clan Bingo teams!</li>
            </ol>
            <p style="color: #6b7280; font-size: 12px; margin-top: 20px;">Keep this key private — it is single-use.</p>
        </div>
        """

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        data = {
            "from": f"Wise Old Man PRO <{sender}>",
            "to": [to_email],
            "subject": f"Your Wise Old Man PRO License Key ({duration_label})",
            "html": html_body,
        }

        try:
            url = "https://api.resend.com/emails"
            async with aiohttp.ClientSession() as session:
                async with session.post(url, headers=headers, json=data) as resp:
                    if resp.status in (200, 201):
                        return f"✅ Sent to `{to_email}`"
                    err = await resp.text()
                    return f"⚠️ Email failed ({resp.status}): {err[:80]}"
        except Exception as e:
            return f"⚠️ Email error: {str(e)[:80]}"

    async def start_webhook_server(self):
        await self.bot.wait_until_ready()
        app = web.Application()
        app.router.add_get("/", lambda request: web.Response(text="Wise Old Man Bot is alive!"))
        app.router.add_post("/webhook/stripe", self.handle_stripe_webhook)
        self.runner = web.AppRunner(app)
        await self.runner.setup()
        port = int(os.getenv("PORT", os.getenv("WEBHOOK_PORT", "8080")))
        site = web.TCPSite(self.runner, "0.0.0.0", port)
        await site.start()
        print(f"Stripe webhook listener active on port {port} (/webhook/stripe)")

    async def handle_stripe_webhook(self, request: web.Request) -> web.Response:
        payload = await request.read()
        sig_header = request.headers.get("Stripe-Signature", "")
        webhook_secret = os.getenv("STRIPE_WEBHOOK_SECRET", "").strip()

        if not self.verify_stripe_signature(payload, sig_header, webhook_secret):
            return web.Response(status=400, text="Invalid Stripe signature")

        event = json.loads(payload.decode("utf-8"))
        if event.get("type") != "checkout.session.completed":
            return web.Response(status=200, text="Event ignored")

        session = event.get("data", {}).get("object", {})
        amount_total = session.get("amount_total", 499)
        currency = session.get("currency", "gbp").upper()
        customer_email = (session.get("customer_details") or {}).get("email", "Unknown")

        discord_tag = "Not provided"
        for field in session.get("custom_fields", []):
            if "discord" in field.get("key", "").lower() or "discord" in (field.get("label", {}).get("custom", "")).lower():
                discord_tag = (field.get("text") or {}).get("value") or "Not provided"

        days = AMOUNT_TO_DAYS.get(amount_total, 30)
        duration_label = "Lifetime" if days == 0 else f"{days} Days"
        license_key = self.generate_unique_key()

        self.cursor.execute(
            "INSERT INTO premium_licenses (license_key, tier, duration_days) VALUES (?, 'pro', ?)",
            (license_key, days)
        )
        self.conn.commit()

        dm_status = "⚠️ User not in shared servers"
        buyer = self.find_discord_user(discord_tag)
        if buyer:
            try:
                dm_embed = discord.Embed(
                    title="⭐ Thank You for Purchasing Wise Old Man PRO!",
                    description=(
                        f"Your **{duration_label}** Pro license key is ready:\n\n"
                        f"🔑 **`{license_key}`**\n\n"
                        "**How to Activate:**\n"
                        "1. Open the Discord server you want to upgrade (requires **Manage Server** permission).\n"
                        f"2. Run **`/redeem {license_key}`**.\n"
                        "3. Enjoy custom embed colors (`/customize`), custom currency labels, and unlimited Clan Bingo teams!\n\n"
                        "*Keep this key private—it is single-use.*"
                    ),
                    color=discord.Color.gold()
                )
                await buyer.send(embed=dm_embed)
                dm_status = f"✅ Delivered via DM to {buyer.mention}"
            except discord.Forbidden:
                dm_status = f"⚠️ {buyer.mention} has DMs closed"

        email_status = await self.send_key_email(customer_email, license_key, duration_label)

        log_channel_id = int(os.getenv("SALES_LOG_CHANNEL_ID", "0"))
        log_channel = self.bot.get_channel(log_channel_id) if log_channel_id else None
        if log_channel:
            price_str = f"£{amount_total / 100:.2f}" if currency == "GBP" else f"{amount_total / 100:.2f} {currency}"
            embed = discord.Embed(
                title="💳 New Wise Old Man Pro Purchase!",
                color=discord.Color.green()
            )
            embed.add_field(name="License Key", value=f"`{license_key}`", inline=False)
            embed.add_field(name="Plan Duration", value=f"**{duration_label}**", inline=True)
            embed.add_field(name="Amount Paid", value=f"**{price_str}**", inline=True)
            embed.add_field(name="Discord Username", value=discord_tag, inline=True)
            embed.add_field(name="DM Delivery", value=dm_status, inline=False)
            embed.add_field(name="Email Delivery", value=email_status, inline=False)
            await log_channel.send(embed=embed)

        return web.Response(status=200, text="Key generated")

    @app_commands.command(name="buy", description="Upgrade this server to Wise Old Man Pro via Stripe Checkout")
    async def buy(self, interaction: discord.Interaction):
        link_30d = os.getenv("STRIPE_LINK_30D", os.getenv("STRIPE_PAYMENT_LINK", "")).strip()
        link_1y = os.getenv("STRIPE_LINK_1Y", "").strip()
        link_life = os.getenv("STRIPE_LINK_LIFE", "").strip()

        if not link_30d or "placeholder" in link_30d:
            await interaction.response.send_message(
                "💳 **Wise Old Man Pro** checkout is currently being configured by the bot owner. Check back shortly!",
                ephemeral=True
            )
            return

        embed = discord.Embed(
            title="⭐ Upgrade to Wise Old Man Pro",
            description=(
                "Unlock the full SaaS suite for your Discord community:\n\n"
                "• 🎨 **Custom Embed Branding** (`/customize` hex colors)\n"
                "• 🪙 **Custom XP / Currency Name** (e.g. *GP*, *Credits*, *Rep*)\n"
                "• 🎲 **Unlimited Clan Bingo Teams** (removes the 2-team Free cap)\n"
                "• ⚡ **Instant DM & Email Key Delivery** — keep your Discord DMs open for instant delivery!\n\n"
                "**Choose your plan below (one-time payment, no extra fees):**\n"
                "🥉 **30 Days:** `£4.99` • 🥈 **1 Year:** `£39.99` • 🥇 **Lifetime:** `£69.99`"
            ),
            color=get_guild_color(interaction.guild.id)
        )
        view = discord.ui.View()
        view.add_item(discord.ui.Button(label="30 Days • £4.99", style=discord.ButtonStyle.link, url=link_30d, emoji="🥉"))
        if link_1y:
            view.add_item(discord.ui.Button(label="1 Year • £39.99", style=discord.ButtonStyle.link, url=link_1y, emoji="🥈"))
        if link_life:
            view.add_item(discord.ui.Button(label="Lifetime • £69.99", style=discord.ButtonStyle.link, url=link_life, emoji="🥇"))

        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

async def setup(bot: commands.Bot):
    await bot.add_cog(Billing(bot))
