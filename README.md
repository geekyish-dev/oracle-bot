# 🧙‍♂️ Oracle — Multi-Community & OSRS Discord Bot (`v1.1.2`)

A modular, multi-server Discord bot built with **`discord.py`**, **`aiohttp`**, and **`SQLite`**. Designed as a customizable community platform with per-server feature toggles, live Old School RuneScape (OSRS) utilities, clan event management, marketplace trade tickets, and a built-in **Free vs. Pro SaaS licensing, Stripe Checkout & dual DM/Email fulfillment system**.

---

## ✨ Features

### 💳 Automated Stripe Billing & Dual Fulfillment (`cogs/billing.py` & `cogs/config.py`)
* **Stripe Checkout Integration (`/buy`):** Ephemeral Pro upgrade card with a direct Stripe Checkout link in GBP (`£`).
* **Webhook Key Automation (`POST /webhook/stripe`):** Built-in `aiohttp` listener with cryptographic `HMAC-SHA256` signature verification (`Stripe-Signature`) that automatically mints collision-proof `ORACLE-PRO-XXXX-XXXX` keys upon payment.
* **Instant DM & Email Key Delivery:** Automatically delivers generated license keys and `/redeem` activation instructions via private **Discord DM** and **HTML Email** (Resend API), with full delivery status tracking in a private `#sales-logs` channel.
  > **💡 Pro Buyer Tip — Keep Discord DMs Open:** For instant, automated license key delivery right after checkout, make sure **Direct Messages from server members** are enabled in your Discord Privacy Settings and enter your exact Discord username at checkout. If your DMs are closed, your order is still safely logged and your key will be sent manually to your checkout email.
* **Per-Server Configuration & Module Toggles (`/modules` & `/settings`):** Isolated SQLite settings per Discord guild (`guild_config`) allowing admins to toggle **OSRS**, **Clan Bingo**, or **Trade Tickets** ON or OFF.
* **License Key Paywall (`/genkey` & `/redeem`):** Single-use database locking, duration stacking, and automatic expiration downgrades.
* **Pro Server Branding (`/customize`):** Pro servers unlock custom hex embed accent colors, custom XP/currency naming (e.g., *GP*, *Credits*, *Rep*), and unlimited Clan Bingo teams.

### ⚔️ Old School RuneScape (`cogs/osrs.py`)
* **Live Grand Exchange Lookup (`/price`):** Queries the official OSRS Wiki Real-Time Prices API for instant-buy, instant-sell, margin, and high-alch values.
* **Shooting Stars Tracker (`/callstar` & `/stars`):** Clan-crowdsourced star scouting with automatic tier-decay math (~7 minutes per layer) and OSRS Portal integration.

### 🎲 Clan Bingo Scoreboard (`cogs/bingo.py`)
* **Event & Prize Management (`/bingo_create`, `/bingo_team`, `/bingo_points`, `/bingo_board`):** Live Discord timestamp countdowns, podium + custom bounty prize pools, team rosters, and ranked leaderboards (2-team cap on Free tier; unlimited teams on Pro).

### 🤝 Marketplace, Tickets & Community (`cogs/community.py`)
* **Persistent Trade Tickets (`/ticketpanel` & `/addtrader`):** Button-driven private trade channels that survive bot restarts.
* **Marketplace Reputation (`/feedback` & `/rep`):** Anti-spam cooldown-protected `+` / `-` trust ratings and recent trade reviews.
* **Chat XP & Leaderboards (`/rank` & `/leaderboard`):** Cooldown-protected chat leveling with customizable currency labels on Pro servers.
* **Reaction Roles (`/reactionrole`):** Bind any emoji on any message to grant and remove roles automatically.

### 🛡️ Moderation (`cogs/moderation.py`)
* **Staff Utilities (`/ban`, `/kick`, `/timeout`, `/purge`):** Permission-gated moderation suite with clean audit-log reasons.

---

## 🛠️ Tech Stack
* **Language:** Python 3.11+
* **Discord Framework:** `discord.py` 2.x (`app_commands` slash commands & persistent `discord.ui.View` components)
* **Async HTTP, Webhooks & Email:** `aiohttp` (REST API client, `aiohttp.web` webhook server with `hmac`/`hashlib` signature verification, and Resend transactional email delivery)
* **Database:** `sqlite3` (relational storage across `guild_config`, `premium_licenses`, `active_stars`, `bingo_*`, `levels`, `tickets`, `feedback_logs`, and `reaction_roles`)

---

## 📋 Release History
* **`v1.1.2` — Dual Discord DM & Email License Delivery:** Upgraded `cogs/billing.py` to automatically deliver minted `ORACLE-PRO-XXXX-XXXX` keys via private Discord DM and formatted HTML email (Resend API) immediately upon Stripe payment, with delivery status tracking in `#sales-logs`.
* **`v1.1.1` — Stripe Checkout & Automated Webhook Key Delivery:** Added `cogs/billing.py` featuring `/buy` checkout prompts and a built-in `aiohttp` Stripe webhook listener (`HMAC-SHA256` verified) that automatically mints and logs Pro license keys upon payment.
* **`v1.1.0` — Multi-Server SaaS & Pro Licensing:** Added `cogs/config.py` with per-server SQLite configurations, `/modules` toggles (OSRS, Bingo, Tickets), `/customize` Pro branding (custom hex colors & currency labels), collision-proof `ORACLE-PRO-XXXX-XXXX` license generation, and Free vs. Pro tier limits.
* **`v1.0.0` — Core OSRS, Clan Events & Marketplace Release:** Initial modular architecture (`cogs/osrs.py`, `cogs/bingo.py`, `cogs/community.py`, `cogs/moderation.py`) featuring live OSRS Wiki GE pricing, tier-decaying Shooting Stars tracker, Clan Bingo scoreboards, persistent trade tickets, marketplace reputation, chat XP leveling, reaction roles, and staff moderation.

## 🚀 Setup & Installation

1. **Clone the repository:**
   ```bash
   git clone https://github.com
   cd wise-old-man-discord-bot
   ```

2. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure environment variables:**
   Create a `.env` file in the root directory:
   ```env
   DISCORD_TOKEN=your_discord_bot_token_here
   MASTER_KEY=your_optional_owner_master_key
   STRIPE_PAYMENT_LINK=your_stripe_payment_link_here
   STRIPE_WEBHOOK_SECRET=your_stripe_webhook_secret_here
   SALES_LOG_CHANNEL_ID=your_private_sales_log_channel_id
   WEBHOOK_PORT=8080
   RESEND_API_KEY=your_resend_api_key_here
   SENDER_EMAIL=onboarding@resend.dev
   ```

4. **Run the bot:**
   ```bash
   python bot.py
   ```
