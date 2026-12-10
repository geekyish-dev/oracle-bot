# 🧙‍♂️ The Wise Old Man — Multi-Community & OSRS Discord Bot (`v1.1.0`)

A modular, multi-server Discord bot built with **`discord.py`**, **`aiohttp`**, and **`SQLite`**. Designed as a customizable community platform with per-server feature toggles, live Old School RuneScape (OSRS) utilities, clan event management, marketplace trade tickets, and a built-in **Free vs. Pro SaaS licensing system**.

---

## ✨ Features

### ⚙️ Multi-Server SaaS & Licensing (`cogs/config.py`)
* **Per-Server Configuration:** Isolated SQLite settings per Discord guild (`guild_config`), allowing any server to tailor the bot to its community.
* **Modular Feature Toggles (`/modules`):** Server admins can independently toggle **OSRS**, **Clan Bingo**, or **Trade Tickets** ON or OFF.
* **License Key Paywall (`/genkey` & `/redeem`):** Collision-proof `WOM-PRO-XXXX-XXXX` key generation using Python's `secrets` module, single-use database locking, duration stacking, and automatic expiration downgrades.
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
* **Async HTTP:** `aiohttp` (non-blocking REST API integration)
* **Database:** `sqlite3` (relational storage across `guild_config`, `premium_licenses`, `active_stars`, `bingo_*`, `levels`, `tickets`, `feedback_logs`, and `reaction_roles`)

---

## 📋 Release History
* **`v1.1.0` — Multi-Server SaaS & Pro Licensing:** Added `cogs/config.py` with per-server SQLite configurations, `/modules` toggles (OSRS, Bingo, Tickets), `/customize` Pro branding (custom hex colors & currency labels), collision-proof `WOM-PRO-XXXX-XXXX` license generation, and Free vs. Pro tier limits.
* **`v1.0.0` — Core OSRS, Clan Events & Marketplace Release:** Initial modular architecture (`cogs/osrs.py`, `cogs/bingo.py`, `cogs/community.py`, `cogs/moderation.py`) featuring live OSRS Wiki GE pricing, tier-decaying Shooting Stars tracker, Clan Bingo scoreboards, persistent trade tickets, marketplace reputation, chat XP leveling, reaction roles, and staff moderation.

## 🚀 Setup & Installation

1. **Clone the repository:**
   ```bash
   git clone https://github.com/geekyish-dev/wise-old-man-discord-bot.git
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
   ```

4. **Run the bot:**
   ```bash
   python bot.py
   ```
