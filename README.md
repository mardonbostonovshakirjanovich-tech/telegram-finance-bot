# SQL + Telegram Finance Bot

A Telegram bot backed by **SQLite** that helps users log expenses and income, categorize spending, and view monthly financial summaries directly inside Telegram.

## Tech Stack
- **Python 3**
- **python-telegram-bot** — Async Telegram bot commands & handlers
- **SQLite (`sqlite3`)** — Persistent local database for transactions

## Commands
- `/start` — Welcome message & usage guide
- `/add <amount> <category> [note]` — Log an expense (e.g., `/add 45000 food lunch`)
- `/income <amount> [note]` — Log income (e.g., `/income 500 stipend`)
- `/summary` — Show total income, total expenses, balance, and breakdown by category

## How to Run
```bash
pip install -r requirements.txt
export TELEGRAM_BOT_TOKEN="your_bot_token_here"
python bot.py
