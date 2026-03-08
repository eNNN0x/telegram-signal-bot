# 📊 Telegram Signal Bot

A production-grade Telegram bot for broadcasting crypto trading signals with real-time P&L tracking, TP/SL updates, and performance analytics.

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat&logo=python&logoColor=white)
![python-telegram-bot](https://img.shields.io/badge/python--telegram--bot-21.x-2CA5E0?style=flat&logo=telegram)
![SQLite](https://img.shields.io/badge/SQLite-3-003B57?style=flat&logo=sqlite)
![License](https://img.shields.io/badge/License-MIT-green)

---

## Features

- 📡 **Signal broadcasting** — post LONG/SHORT signals with entry, stop-loss, and up to 3 take-profit targets
- 📊 **P&L tracking** — automatic PnL calculation per signal (supports leverage)
- 📈 **Performance stats** — win rate, avg return, monthly breakdown
- 🔔 **Real-time updates** — TP1/TP2/TP3 hit, SL hit, cancellation — broadcasted to all subscribers
- 👥 **Subscriber management** — users subscribe/unsubscribe, notification preferences
- 🔑 **Admin panel** — interactive inline keyboard for signal management
- 🧩 **Signal parser** — natural language signal input via structured text
- 🪝 **Webhook support** — polling (dev) or webhook (production) modes
- 🧪 **Test suite** — full pytest coverage for parser, formatters, and DB layer

---

## Architecture

```
telegram-signal-bot/
├── main.py                     # Entry point
├── config.py                   # Env config loader
├── bot/
│   └── handlers.py             # All command & callback handlers
├── database/
│   ├── db.py                   # SQLite init, connection manager
│   ├── signals_repo.py         # Signal CRUD + PnL logic
│   └── subscribers_repo.py     # Subscriber CRUD
├── signals/
│   └── parser.py               # Natural language signal parser
├── utils/
│   └── formatters.py           # Telegram message formatters
└── tests/
    ├── test_parser.py
    ├── test_formatters.py
    └── test_database.py
```

---

## Database Schema

```sql
signals           -- All signals with entry/SL/TP/status/PnL
subscribers       -- Bot subscribers with notification prefs
signal_updates    -- Full audit trail of every signal state change
performance_stats -- Aggregated stats cache
```

---

## Setup

### Prerequisites

- Python 3.11+
- A Telegram bot token from [@BotFather](https://t.me/BotFather)
- Your Telegram user ID (use [@userinfobot](https://t.me/userinfobot))

### Installation

```bash
git clone https://github.com/yourusername/telegram-signal-bot.git
cd telegram-signal-bot

python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

pip install -r requirements.txt
```

### Configuration

```bash
cp .env.example .env
```

Edit `.env`:

```env
BOT_TOKEN=your_bot_token_here
ADMIN_IDS=123456789          # Your Telegram user ID
LOG_LEVEL=INFO
```

### Run

```bash
python main.py
```

---

## Usage

### User Commands

| Command | Description |
|---|---|
| `/start` | Subscribe to signals |
| `/stop` | Unsubscribe |
| `/signals` | View all active signals |
| `/signal <id>` | Detailed view of a specific signal |
| `/stats` | Performance statistics |
| `/help` | Show help |

### Admin Commands

| Command | Description |
|---|---|
| `/new` | Post a new signal (interactive) |
| `/close <id> <price>` | Close signal and record PnL |
| `/update <id>` | Update signal status (inline buttons) |
| `/cancel <id>` | Cancel a signal |
| `/broadcast <msg>` | Send announcement to all subscribers |
| `/subs` | Show subscriber count |

### Signal Format

When using `/new`, send the signal in this format:

```
BTCUSDT LONG
Entry: 42000
SL: 41000
TP1: 43500
TP2: 45000
TP3: 47000
TF: 4H
Leverage: 5x
Exchange: BINANCE
Note: Strong support at 42k, bullish divergence on RSI
```

**Required:** Pair, Direction (LONG/SHORT), Entry, SL, TP1  
**Optional:** TP2, TP3, TF, Leverage, Exchange, Note

---

## Signal Lifecycle

```
CREATED → ACTIVE
              ├── TP1_HIT → TP2_HIT → TP3_HIT (full profit)
              ├── SL_HIT (stop loss)
              ├── CLOSED (manual close with custom price)
              └── CANCELLED (signal invalidated)
```

Each transition is logged to `signal_updates` with timestamp and price.

---

## P&L Calculation

```python
# LONG
pnl% = ((close_price - entry) / entry) * 100 * leverage

# SHORT
pnl% = ((entry - close_price) / entry) * 100 * leverage
```

---

## Webhook Mode (Production)

For VPS deployment, set in `.env`:

```env
WEBHOOK_URL=https://yourdomain.com/webhook
WEBHOOK_PORT=8443
WEBHOOK_SECRET=your_random_secret
```

Nginx config (port 443 → 8443):

```nginx
location /webhook {
    proxy_pass http://127.0.0.1:8443/webhook;
    proxy_http_version 1.1;
}
```

---

## Running Tests

```bash
pytest tests/ -v
```

---

## License

MIT — free to use, modify, and distribute.

---

> ⚠️ **Disclaimer:** This bot is for informational purposes only. Nothing constitutes financial advice. Always do your own research.
