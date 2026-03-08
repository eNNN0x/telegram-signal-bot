from typing import Optional


DIRECTION_EMOJI = {"LONG": "🟢", "SHORT": "🔴"}
STATUS_EMOJI = {
    "ACTIVE": "🔵",
    "TP1_HIT": "✅",
    "TP2_HIT": "✅✅",
    "TP3_HIT": "✅✅✅",
    "SL_HIT": "❌",
    "CLOSED": "⚪",
    "CANCELLED": "🚫",
}


def format_signal(signal: dict, title: str = "📊 NEW SIGNAL") -> str:
    d = signal
    direction = d["direction"]
    emoji = DIRECTION_EMOJI.get(direction, "⚪")
    pair_display = f"{d['pair'][:len(d['pair'])-4]}/{d['pair'][-4:]}" if d['pair'].endswith("USDT") else d['pair']

    tps = []
    if d.get("take_profit_1"):
        tps.append(f"  ├ 🎯 TP1: `{d['take_profit_1']:,.4f}`")
    if d.get("take_profit_2"):
        tps.append(f"  ├ 🎯 TP2: `{d['take_profit_2']:,.4f}`")
    if d.get("take_profit_3"):
        tps.append(f"  └ 🎯 TP3: `{d['take_profit_3']:,.4f}`")

    tp_block = "\n".join(tps) if tps else "  └ N/A"

    leverage_str = f"  • Leverage: `{d['leverage']}x`\n" if d.get("leverage", 1) > 1 else ""
    rr_str = f"  • R/R Ratio: `1:{d['risk_reward']}`\n" if d.get("risk_reward") else ""
    notes_str = f"\n📝 *Note:* {d['notes']}" if d.get("notes") else ""

    lines = [
        f"{title}",
        f"",
        f"{emoji} *{pair_display}* — {direction}",
        f"🏦 {d.get('exchange', 'BINANCE')} | ⏱ {d.get('timeframe', '1H')}",
        f"",
        f"📈 *Entry:* `{d['entry']:,.4f}`",
        f"🛑 *Stop Loss:* `{d['stop_loss']:,.4f}`",
        f"",
        f"Take Profits:",
        tp_block,
        f"",
        leverage_str + rr_str + f"  • Signal ID: `#{d.get('id', '?')}`",
        notes_str,
        f"",
        f"━━━━━━━━━━━━━━━━━━━━",
        f"⚠️ _Not financial advice. DYOR._",
    ]
    return "\n".join(line for line in lines)


def format_signal_update(signal: dict, update_type: str, price: Optional[float] = None, note: Optional[str] = None) -> str:
    pair = signal["pair"]
    pair_display = f"{pair[:len(pair)-4]}/{pair[-4:]}" if pair.endswith("USDT") else pair
    status_e = STATUS_EMOJI.get(update_type, "📢")

    templates = {
        "TP1_HIT": f"✅ *TP1 HIT* — {pair_display}\n\n🎯 First target reached at `{price:,.4f}`\nConsider securing partial profits!\n\n📌 Signal #`{signal['id']}`",
        "TP2_HIT": f"✅✅ *TP2 HIT* — {pair_display}\n\n🎯 Second target reached at `{price:,.4f}`\nMove SL to entry (breakeven)!\n\n📌 Signal #`{signal['id']}`",
        "TP3_HIT": f"✅✅✅ *TP3 HIT* — {pair_display}\n\n🎯 Full target reached at `{price:,.4f}`\nFull position closed!\n\n📌 Signal #`{signal['id']}`",
        "SL_HIT": f"❌ *STOP LOSS HIT* — {pair_display}\n\n🛑 Stopped out at `{price:,.4f}`\nStay disciplined. Next trade!\n\n📌 Signal #`{signal['id']}`",
        "CLOSED": f"⚪ *SIGNAL CLOSED* — {pair_display}\n\n💰 Closed at `{price:,.4f}`\n{note or ''}\n\n📌 Signal #`{signal['id']}`",
        "CANCELLED": f"🚫 *SIGNAL CANCELLED* — {pair_display}\n\n{note or 'Signal invalidated. No trade taken.'}\n\n📌 Signal #`{signal['id']}`",
    }

    if update_type in templates:
        return templates[update_type]

    return f"{status_e} *UPDATE* — {pair_display}\n\n{note or update_type}\n\n📌 Signal #`{signal['id']}`"


def format_pnl_summary(signal: dict) -> str:
    pnl = signal.get("pnl_percent")
    if pnl is None:
        return ""
    emoji = "🟢" if pnl > 0 else "🔴"
    pair = signal["pair"]
    pair_display = f"{pair[:len(pair)-4]}/{pair[-4:]}" if pair.endswith("USDT") else pair
    leverage = signal.get("leverage", 1)
    leverage_str = f" (x{leverage})" if leverage > 1 else ""
    return f"{emoji} *P&L: {pnl:+.2f}%{leverage_str}* — {pair_display}"


def format_stats(stats: dict) -> str:
    overall = stats.get("overall", {})
    monthly = stats.get("monthly", [])

    total = overall.get("total", 0)
    wins = overall.get("wins", 0) or 0
    losses = overall.get("losses", 0) or 0
    win_rate = (wins / total * 100) if total > 0 else 0
    avg_pnl = overall.get("avg_pnl") or 0
    total_pnl = overall.get("total_pnl") or 0
    best = overall.get("best_trade") or 0
    worst = overall.get("worst_trade") or 0

    monthly_lines = []
    for m in monthly:
        month_pnl = m.get("total_pnl", 0) or 0
        emoji = "🟢" if month_pnl >= 0 else "🔴"
        trades = m.get("trades", 0)
        month_wins = m.get("wins", 0) or 0
        wr = int((month_wins / trades * 100)) if trades else 0
        monthly_lines.append(
            f"  {m['month']}: {emoji} `{month_pnl:+.1f}%` | {trades} trades | {wr}% WR"
        )

    monthly_block = "\n".join(monthly_lines) if monthly_lines else "  No data yet"

    return "\n".join([
        "📊 *PERFORMANCE STATS*",
        "",
        f"📈 Total Signals: `{total}`",
        f"✅ Wins: `{wins}` | ❌ Losses: `{losses}`",
        f"🎯 Win Rate: `{win_rate:.1f}%`",
        "",
        f"💰 Avg P&L: `{avg_pnl:+.2f}%`",
        f"📦 Total P&L: `{total_pnl:+.2f}%`",
        f"🚀 Best Trade: `{best:+.2f}%`",
        f"💀 Worst Trade: `{worst:+.2f}%`",
        "",
        "📅 *Monthly Breakdown:*",
        monthly_block,
        "",
        "━━━━━━━━━━━━━━━━━━━━",
        "⚠️ _Past performance ≠ future results._",
    ])


def format_active_signals(signals: list[dict]) -> str:
    if not signals:
        return "🔵 No active signals at the moment."
    lines = ["🔵 *ACTIVE SIGNALS*\n"]
    for s in signals:
        pair = s["pair"]
        pair_display = f"{pair[:len(pair)-4]}/{pair[-4:]}" if pair.endswith("USDT") else pair
        emoji = DIRECTION_EMOJI.get(s["direction"], "⚪")
        status_e = STATUS_EMOJI.get(s["status"], "🔵")
        lines.append(
            f"{status_e} {emoji} *{pair_display}* | `{s['direction']}` | Entry: `{s['entry']:,.4f}` | #`{s['id']}`"
        )
    return "\n".join(lines)
