import logging
import sys
from telegram.ext import ApplicationBuilder

from config import BOT_TOKEN, LOG_LEVEL, WEBHOOK_URL, WEBHOOK_PORT, WEBHOOK_SECRET
from database.db import init_db
from bot.handlers import get_handlers


def setup_logging():
    level = getattr(logging, LOG_LEVEL.upper(), logging.INFO)
    logging.basicConfig(
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        level=level,
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler("logs/bot.log", encoding="utf-8"),
        ]
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("telegram").setLevel(logging.WARNING)


def main():
    import os
    os.makedirs("logs", exist_ok=True)
    os.makedirs("data", exist_ok=True)

    setup_logging()
    logger = logging.getLogger(__name__)

    logger.info("Initializing database...")
    init_db()

    logger.info("Building application...")
    app = ApplicationBuilder().token(BOT_TOKEN).build()

    for handler in get_handlers():
        app.add_handler(handler)

    if WEBHOOK_URL:
        logger.info("Starting in webhook mode: %s", WEBHOOK_URL)
        app.run_webhook(
            listen="0.0.0.0",
            port=WEBHOOK_PORT,
            secret_token=WEBHOOK_SECRET,
            webhook_url=WEBHOOK_URL,
        )
    else:
        logger.info("Starting in polling mode...")
        app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
