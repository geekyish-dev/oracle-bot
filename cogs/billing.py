import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import string
import time
from aiohttp import web
import discord
from discord import app_commands
from discord.ext import commands
from cogs.config import get_guild_color

db_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "oracle.db")

# Map GBP payment amounts (in pence) to Pro duration in days (0 = Lifetime)
AMOUNT_TO_DAYS = {
    499: 30,     # £4.99  -> 30 Days
    3999: 365,   # £39.99 -> 1 Year
    7999: 0,     # £79.99 -> Lifetime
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
        # Reject replay payloads older than 5 minutes
        if abs(time.time() - int(timestamp)) > 300:
            return False
        signed_payload = f"{timestamp}.".encode("utf-8") + payload
        expected_sig = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected_sig, signature)

    async def start_webhook_server(self):
        await self.bot.wait_until_ready()
        app = web.Application()
        app.router.add_post("/webhook/stripe", self.handle_stripe_webhook)
        self.runner = web.AppRunner(app)
        await self.runner.setup()
        port = int(os.getenv("WEBHOOK_PORT", "8080"))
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

        # Extract optional custom Discord Username field if configured on Payment Link
        discord_tag = "Not provided"
        for field in session.get("custom_fields", []):
            if "discord" in field.get("key", "").lower() or "discord" in (field.get("label", {}).get("custom", "")).lower():
                discord_tag = (field.get("text") or {}).get("value") or "Not provided"

        days = AMOUNT_TO_DAYS.get(amount_total, 30)
        license_key = self.generate_unique_key()

        self.cursor.execute(
            "INSERT INTO premium_licenses (license_key, tier, duration_days) VALUES (?, 'pro', ?)",
            (license_key, days)
        )
        self.conn.commit()

        # Post receipt & license key to private #sales-logs channel
        log_channel_id = int(os.getenv("SALES_LOG_CHANNEL_ID", "0"))
        log_channel = self.bot.get_channel(log_channel_id) if log_channel_id else None
        if log_channel:
            duration_label = "Lifetime" if days == 0 else f"{days} Days"
            price_str = f"£{amount_total / 100:.2f}" if currency == "GBP" else f"{amount_total / 100:.2f} {currency}"
            embed = discord.Embed(
                title="💳 New Wise Old Man Pro Purchase!",
                color=discord.Color.green()
            )
            embed.add_field(name="License Key", value=f"`{license_key}`", inline=False)
            embed.add_field(name="Plan Duration", value=f"**{duration_label}**", inline=True)
            embed.add_field(name="Amount Paid", value=f"**{price_str}**", inline=True)
            embed.add_field(name="Discord Username", value=discord_tag, inline=True)
            embed.add_field(name="Customer Email", value=customer_email, inline=False)
            await log_channel.send(embed=embed)

        return web.Response(status=200, text="Key generated")

    @app_commands.command(name="buy", description="Upgrade this server to Wise Old Man Pro via Stripe Checkout")
    async def buy(self, interaction: discord.Interaction):
        payment_url = os.getenv("STRIPE_PAYMENT_LINK", "").strip()
        if not payment_url or "placeholder" in payment_url:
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
                "• ⚡ **Instant Key Delivery** — redeem immediately with `/redeem`\n\n"
                "**Pricing (GBP):** `£4.99` (30 Days) • `£39.99` (1 Year) • `£79.99` (Lifetime)"
            ),
            color=get_guild_color(interaction.guild.id)
        )
        view = discord.ui.View()
        view.add_item(discord.ui.Button(label="Checkout with Stripe", style=discord.ButtonStyle.link, url=payment_url, emoji="💳"))
        await interaction.response.send_message(embed=embed, view=view)

async def setup(bot: commands.Bot):
    await bot.add_cog(Billing(bot))
