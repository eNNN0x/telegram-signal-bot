import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ContextTypes, CommandHandler, MessageHandler,
    CallbackQueryHandler, ConversationHandler, filters
)
from telegram.constants import ParseMode

from database import db, signals_repo, subscribers_repo
from signals.parser import parse_signal_from_text, SIGNAL_FORMAT_HELP
from utils.formatters import (
    format_signal, format_signal_update, format_stats,
    format_active_signals, format_pnl_summary
)
from config import ADMIN_IDS, CHANNEL_ID

logger = logging.getLogger(__name__)

AWAITING_SIGNAL_TEXT = 1
AWAITING_CLOSE_PRICE = 2
AWAITING_UPDATE_TYPE = 3


def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    added = subscribers_repo.add_subscriber(user.id, user.username, user.first_name)
    if added:
        msg = (
            f"👋 Welcome *{user.first_name}*!\n\n"
            "You're now subscribed to crypto trading signals.\n\n"
            "You'll receive:\n"
            "  🟢 New trade signals with entry/SL/TP\n"
            "  📢 Real-time updates (TP/SL hits)\n"
            "  📊 Performance statistics\n\n"
            "Use /help to see all commands."
        )
    else:
        msg = f"✅ Already subscribed, *{user.first_name}*!\nUse /help for commands."
    await update.message.reply_text(msg, parse_mode=ParseMode.MARKDOWN)


async def cmd_stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    subscribers_repo.remove_subscriber(update.effective_user.id)
    await update.message.reply_text("⛔ Unsubscribed. Use /start to re-subscribe anytime.")


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    is_adm = is_admin(update.effective_user.id)
    user_cmds = (
        "👤 *User Commands:*\n"
        "/start — Subscribe to signals\n"
        "/stop — Unsubscribe\n"
        "/signals — View active signals\n"
        "/stats — Performance statistics\n"
        "/signal \\<id\\> — Signal details\n"
        "/help — Show this help\n"
    )
    admin_cmds = (
        "\n🔑 *Admin Commands:*\n"
        "/new — Post new signal \\(interactive\\)\n"
        "/close \\<id\\> \\<price\\> — Close signal with PnL\n"
        "/update \\<id\\> — Update signal status\n"
        "/cancel \\<id\\> — Cancel a signal\n"
        "/broadcast \\<msg\\> — Broadcast message\n"
        "/subs — Subscriber count\n"
    ) if is_adm else ""
    await update.message.reply_text(user_cmds + admin_cmds, parse_mode=ParseMode.MARKDOWN_V2)


async def cmd_signals(update: Update, context: ContextTypes.DEFAULT_TYPE):
    active = signals_repo.get_active_signals()
    msg = format_active_signals(active)
    await update.message.reply_text(msg, parse_mode=ParseMode.MARKDOWN)


async def cmd_signal_detail(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Usage: /signal <id>")
        return
    try:
        signal_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ Invalid signal ID.")
        return
    signal = signals_repo.get_signal(signal_id)
    if not signal:
        await update.message.reply_text(f"❌ Signal #{signal_id} not found.")
        return
    history = signals_repo.get_signal_history(signal_id)
    msg = format_signal(signal, title=f"📌 SIGNAL #{signal_id}")
    if signal.get("pnl_percent") is not None:
        msg += f"\n\n{format_pnl_summary(signal)}"
    await update.message.reply_text(msg, parse_mode=ParseMode.MARKDOWN)


async def cmd_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    stats = signals_repo.get_performance_stats()
    msg = format_stats(stats)
    await update.message.reply_text(msg, parse_mode=ParseMode.MARKDOWN)


# --- Admin: New Signal Flow ---

async def cmd_new_signal(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ Admin only.")
        return ConversationHandler.END
    await update.message.reply_text(
        f"📝 *Post New Signal*\n\nSend the signal details:\n{SIGNAL_FORMAT_HELP}",
        parse_mode=ParseMode.MARKDOWN
    )
    return AWAITING_SIGNAL_TEXT


async def receive_signal_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    signal = parse_signal_from_text(text)
    if not signal:
        await update.message.reply_text(
            "❌ Could not parse signal. Check the format and try again.\n\n"
            f"{SIGNAL_FORMAT_HELP}",
            parse_mode=ParseMode.MARKDOWN
        )
        return AWAITING_SIGNAL_TEXT

    context.user_data["pending_signal"] = signal
    preview = format_signal(
        {
            "pair": signal.pair,
            "direction": signal.direction,
            "entry": signal.entry,
            "stop_loss": signal.stop_loss,
            "take_profit_1": signal.take_profit_1,
            "take_profit_2": signal.take_profit_2,
            "take_profit_3": signal.take_profit_3,
            "timeframe": signal.timeframe,
            "exchange": signal.exchange,
            "leverage": signal.leverage,
            "risk_reward": signal.risk_reward,
            "notes": signal.notes,
            "id": "PREVIEW",
        },
        title="📊 SIGNAL PREVIEW"
    )
    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✅ Confirm & Broadcast", callback_data="signal_confirm"),
            InlineKeyboardButton("❌ Cancel", callback_data="signal_cancel"),
        ]
    ])
    await update.message.reply_text(preview, parse_mode=ParseMode.MARKDOWN, reply_markup=keyboard)
    return ConversationHandler.END


async def callback_signal_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    signal = context.user_data.get("pending_signal")
    if not signal:
        await query.edit_message_text("❌ Signal data lost. Start over with /new")
        return
    signal_id = signals_repo.create_signal(signal)
    signal_dict = signals_repo.get_signal(signal_id)
    msg = format_signal(signal_dict, title="📊 NEW SIGNAL")
    await query.edit_message_text(f"✅ Signal #{signal_id} created & broadcasting...", parse_mode=ParseMode.MARKDOWN)
    await broadcast_to_subscribers(context, msg, notify_type="notify_new")
    context.user_data.pop("pending_signal", None)


async def callback_signal_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    context.user_data.pop("pending_signal", None)
    await query.edit_message_text("🚫 Signal cancelled.")


# --- Admin: Close Signal ---

async def cmd_close_signal(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ Admin only.")
        return
    if len(context.args) < 2:
        await update.message.reply_text("Usage: /close <signal_id> <close_price>")
        return
    try:
        signal_id = int(context.args[0])
        close_price = float(context.args[1])
    except ValueError:
        await update.message.reply_text("❌ Invalid arguments.")
        return
    signal = signals_repo.get_signal(signal_id)
    if not signal:
        await update.message.reply_text(f"❌ Signal #{signal_id} not found.")
        return
    pnl = signals_repo.close_signal_with_pnl(signal_id, close_price)
    signal_updated = signals_repo.get_signal(signal_id)
    update_msg = format_signal_update(signal_updated, "CLOSED", close_price, f"PnL: {pnl:+.2f}%")
    pnl_line = format_pnl_summary(signal_updated)
    full_msg = f"{update_msg}\n\n{pnl_line}"
    await update.message.reply_text(f"✅ Signal #{signal_id} closed. PnL: {pnl:+.2f}%")
    await broadcast_to_subscribers(context, full_msg, notify_type="notify_closed")


# --- Admin: Update Signal Status ---

async def cmd_update_signal(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ Admin only.")
        return
    if not context.args:
        await update.message.reply_text("Usage: /update <signal_id>")
        return
    try:
        signal_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ Invalid signal ID.")
        return
    signal = signals_repo.get_signal(signal_id)
    if not signal:
        await update.message.reply_text(f"❌ Signal #{signal_id} not found.")
        return
    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✅ TP1 Hit", callback_data=f"update_{signal_id}_TP1_HIT"),
            InlineKeyboardButton("✅✅ TP2 Hit", callback_data=f"update_{signal_id}_TP2_HIT"),
        ],
        [
            InlineKeyboardButton("✅✅✅ TP3 Hit", callback_data=f"update_{signal_id}_TP3_HIT"),
            InlineKeyboardButton("❌ SL Hit", callback_data=f"update_{signal_id}_SL_HIT"),
        ],
        [
            InlineKeyboardButton("🚫 Cancel", callback_data=f"update_{signal_id}_CANCELLED"),
        ]
    ])
    pair = signal["pair"]
    pair_display = f"{pair[:len(pair)-4]}/{pair[-4:]}" if pair.endswith("USDT") else pair
    await update.message.reply_text(
        f"📢 Update Signal #{signal_id} — {pair_display} {signal['direction']}\nSelect new status:",
        reply_markup=keyboard
    )


async def callback_update_signal(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    _, signal_id_str, status = query.data.split("_", 2)
    signal_id = int(signal_id_str)
    signal = signals_repo.get_signal(signal_id)
    if not signal:
        await query.edit_message_text("❌ Signal not found.")
        return
    price_map = {
        "TP1_HIT": signal.get("take_profit_1"),
        "TP2_HIT": signal.get("take_profit_2"),
        "TP3_HIT": signal.get("take_profit_3"),
        "SL_HIT": signal.get("stop_loss"),
    }
    price = price_map.get(status)
    if status in ("SL_HIT", "TP1_HIT", "TP2_HIT", "TP3_HIT"):
        signals_repo.close_signal_with_pnl(signal_id, price, status) if price else signals_repo.update_signal_status(signal_id, status, price)
    else:
        signals_repo.update_signal_status(signal_id, status, price)
    signal_updated = signals_repo.get_signal(signal_id)
    update_msg = format_signal_update(signal_updated, status, price)
    if signal_updated.get("pnl_percent") is not None:
        update_msg += f"\n\n{format_pnl_summary(signal_updated)}"
    await query.edit_message_text(f"✅ Signal #{signal_id} updated to {status}")
    await broadcast_to_subscribers(context, update_msg, notify_type="notify_updates")


# --- Admin: Cancel Signal ---

async def cmd_cancel_signal(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ Admin only.")
        return
    if not context.args:
        await update.message.reply_text("Usage: /cancel <signal_id>")
        return
    try:
        signal_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ Invalid signal ID.")
        return
    signals_repo.update_signal_status(signal_id, "CANCELLED", note="Cancelled by admin")
    signal = signals_repo.get_signal(signal_id)
    msg = format_signal_update(signal, "CANCELLED")
    await update.message.reply_text(f"✅ Signal #{signal_id} cancelled.")
    await broadcast_to_subscribers(context, msg, notify_type="notify_updates")


# --- Admin: Broadcast ---

async def cmd_broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ Admin only.")
        return
    if not context.args:
        await update.message.reply_text("Usage: /broadcast <message>")
        return
    msg = " ".join(context.args)
    await broadcast_to_subscribers(context, f"📢 *ANNOUNCEMENT*\n\n{msg}")
    await update.message.reply_text("✅ Broadcast sent.")


async def cmd_subs(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("⛔ Admin only.")
        return
    counts = subscribers_repo.get_subscriber_count()
    await update.message.reply_text(
        f"👥 *Subscribers*\n\nTotal: `{counts['total']}`\nActive: `{counts['active']}`",
        parse_mode=ParseMode.MARKDOWN
    )


# --- Broadcast utility ---

async def broadcast_to_subscribers(context: ContextTypes.DEFAULT_TYPE, message: str, notify_type: str = "notify_new"):
    subs = subscribers_repo.get_active_subscribers()
    sent = 0
    failed = 0
    for sub in subs:
        if not sub.get(notify_type, 1):
            continue
        try:
            await context.bot.send_message(
                chat_id=sub["user_id"],
                text=message,
                parse_mode=ParseMode.MARKDOWN,
                disable_web_page_preview=True,
            )
            subscribers_repo.increment_signals_received(sub["user_id"])
            sent += 1
        except Exception as e:
            logger.warning("Failed to send to %d: %s", sub["user_id"], e)
            failed += 1
    logger.info("Broadcast: sent=%d failed=%d", sent, failed)


def get_handlers():
    new_signal_conv = ConversationHandler(
        entry_points=[CommandHandler("new", cmd_new_signal)],
        states={
            AWAITING_SIGNAL_TEXT: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_signal_text)],
        },
        fallbacks=[CommandHandler("cancel", lambda u, c: ConversationHandler.END)],
    )

    return [
        CommandHandler("start", cmd_start),
        CommandHandler("stop", cmd_stop),
        CommandHandler("help", cmd_help),
        CommandHandler("signals", cmd_signals),
        CommandHandler("signal", cmd_signal_detail),
        CommandHandler("stats", cmd_stats),
        CommandHandler("close", cmd_close_signal),
        CommandHandler("update", cmd_update_signal),
        CommandHandler("cancel", cmd_cancel_signal),
        CommandHandler("broadcast", cmd_broadcast),
        CommandHandler("subs", cmd_subs),
        new_signal_conv,
        CallbackQueryHandler(callback_signal_confirm, pattern="^signal_confirm$"),
        CallbackQueryHandler(callback_signal_cancel, pattern="^signal_cancel$"),
        CallbackQueryHandler(callback_update_signal, pattern=r"^update_\d+_\w+$"),
    ]
