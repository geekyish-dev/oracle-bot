# 🧙‍♂️ The Wise Old Man — OSRS Clan & Community Discord Bot

A modular, full-stack Discord bot built with **Python (`discord.py`)**, **SQLite (`sqlite3`)**, and **asynchronous HTTP requests (`aiohttp`)** for Old School RuneScape (OSRS) clans, trading communities, and gaming servers.

## ✨ Key Features

- **💰 Live Grand Exchange Tracker (`/price`):** Queries the official OSRS Wiki Real-Time Prices API with in-memory item mapping caching to display instant-buy, instant-sell, flip margins, buy limits, and High Alch values.
- **🌠 Clan Shooting Star Tracker (`/callstar`, `/stars`):** Crowdsourced clan star scouting backed by SQLite with automatic ~7-minute tier-decay calculations, depletion cleanup, and a direct fallback link to OSRS Portal.
- **🎲 Clan Bingo Scoreboard (`/bingo_create`, `/bingo_team`, `/bingo_points`, `/bingo_board`):** Automated event management with live Discord Unix countdowns, customizable prize pools, roster assignments, and ranked team leaderboards.
- **🤝 Staff-Monitored Trade Tickets (`/ticketpanel`, `/addtrader`):** Persistent `discord.ui.View` button workflows that spin up private, permission-locked trade channels across bot restarts.
- **🛡️ Marketplace Reputation (`/feedback`, `/rep`):** User-to-user trade reviews with 1-hour anti-spam cooldowns, live Trust Score percentages, and review history embeds.
- **🔨 Moderation & Audit Logs (`/modlog`, `/timeout`, `/unmute`, `/warn`, `/warnings`, `/kick`, `/ban`, `/purge`):** Role-hierarchy-safe moderation commands with persistent SQLite warning histories and automated staff audit embeds.
- **📊 XP Leveling & Reaction Roles (`/rank`, `/leaderboard`, `/reactionrole`):** Anti-spam chat XP progression and reaction-based role assignment.

## 🏗️ Architecture