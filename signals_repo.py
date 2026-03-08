import logging
from datetime import datetime
from typing import Optional
from dataclasses import dataclass, field

from database.db import get_connection

logger = logging.getLogger(__name__)


@dataclass
class Signal:
    pair: str
    direction: str
    entry: float
    stop_loss: float
    take_profit_1: float
    take_profit_2: Optional[float] = None
    take_profit_3: Optional[float] = None
    status: str = "ACTIVE"
    timeframe: str = "1H"
    exchange: str = "BINANCE"
    leverage: int = 1
    risk_reward: Optional[float] = None
    notes: Optional[str] = None
    id: Optional[int] = None
    created_at: Optional[str] = None
    closed_at: Optional[str] = None
    close_price: Optional[float] = None
    pnl_percent: Optional[float] = None
    pnl_usd: Optional[float] = None
    message_id: Optional[int] = None
    channel_id: Optional[str] = None

    def __post_init__(self):
        self.pair = self.pair.upper().replace("/", "").replace("-", "")
        self.direction = self.direction.upper()
        if self.risk_reward is None:
            self.risk_reward = self._calc_rr()

    def _calc_rr(self) -> Optional[float]:
        try:
            risk = abs(self.entry - self.stop_loss)
            reward = abs(self.take_profit_1 - self.entry)
            return round(reward / risk, 2) if risk > 0 else None
        except Exception:
            return None

    def current_pnl(self, current_price: float) -> float:
        if self.direction == "LONG":
            return ((current_price - self.entry) / self.entry) * 100 * self.leverage
        else:
            return ((self.entry - current_price) / self.entry) * 100 * self.leverage


def create_signal(signal: Signal) -> int:
    with get_connection() as conn:
        cursor = conn.execute("""
            INSERT INTO signals (
                pair, direction, entry, stop_loss,
                take_profit_1, take_profit_2, take_profit_3,
                status, timeframe, exchange, leverage,
                risk_reward, notes, message_id, channel_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            signal.pair, signal.direction, signal.entry, signal.stop_loss,
            signal.take_profit_1, signal.take_profit_2, signal.take_profit_3,
            signal.status, signal.timeframe, signal.exchange, signal.leverage,
            signal.risk_reward, signal.notes, signal.message_id, signal.channel_id
        ))
        signal_id = cursor.lastrowid
        conn.execute("""
            INSERT INTO signal_updates (signal_id, update_type, price, note)
            VALUES (?, 'CREATED', ?, 'Signal created')
        """, (signal_id, signal.entry))
        logger.info("Created signal #%d: %s %s @ %s", signal_id, signal.direction, signal.pair, signal.entry)
        return signal_id


def get_signal(signal_id: int) -> Optional[dict]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM signals WHERE id = ?", (signal_id,)).fetchone()
        return dict(row) if row else None


def get_active_signals() -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT * FROM signals
            WHERE status IN ('ACTIVE', 'TP1_HIT', 'TP2_HIT')
            ORDER BY created_at DESC
        """).fetchall()
        return [dict(r) for r in rows]


def get_all_signals(limit: int = 50, offset: int = 0) -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT * FROM signals
            ORDER BY created_at DESC
            LIMIT ? OFFSET ?
        """, (limit, offset)).fetchall()
        return [dict(r) for r in rows]


def get_signals_by_pair(pair: str) -> list[dict]:
    pair = pair.upper().replace("/", "").replace("-", "")
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT * FROM signals WHERE pair = ?
            ORDER BY created_at DESC
        """, (pair,)).fetchall()
        return [dict(r) for r in rows]


def update_signal_status(signal_id: int, status: str, price: Optional[float] = None, note: Optional[str] = None):
    with get_connection() as conn:
        conn.execute("UPDATE signals SET status = ? WHERE id = ?", (status, signal_id))
        if status in ("SL_HIT", "TP1_HIT", "TP2_HIT", "TP3_HIT", "CLOSED", "CANCELLED"):
            conn.execute("""
                UPDATE signals SET closed_at = CURRENT_TIMESTAMP, close_price = ?
                WHERE id = ? AND closed_at IS NULL
            """, (price, signal_id))
        conn.execute("""
            INSERT INTO signal_updates (signal_id, update_type, price, note)
            VALUES (?, ?, ?, ?)
        """, (signal_id, status, price, note or status))
        logger.info("Updated signal #%d status to %s @ %s", signal_id, status, price)


def close_signal_with_pnl(signal_id: int, close_price: float, status: str = "CLOSED"):
    signal = get_signal(signal_id)
    if not signal:
        return
    entry = signal["entry"]
    direction = signal["direction"]
    leverage = signal["leverage"] or 1
    if direction == "LONG":
        pnl = ((close_price - entry) / entry) * 100 * leverage
    else:
        pnl = ((entry - close_price) / entry) * 100 * leverage
    with get_connection() as conn:
        conn.execute("""
            UPDATE signals
            SET status = ?, close_price = ?, pnl_percent = ?,
                closed_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """, (status, close_price, round(pnl, 2), signal_id))
        conn.execute("""
            INSERT INTO signal_updates (signal_id, update_type, price, note)
            VALUES (?, ?, ?, ?)
        """, (signal_id, status, close_price, f"PnL: {pnl:+.2f}%"))
    logger.info("Closed signal #%d with PnL: %+.2f%%", signal_id, pnl)
    return round(pnl, 2)


def get_performance_stats() -> dict:
    with get_connection() as conn:
        stats = conn.execute("""
            SELECT
                COUNT(*) as total,
                SUM(CASE WHEN pnl_percent > 0 THEN 1 ELSE 0 END) as wins,
                SUM(CASE WHEN pnl_percent <= 0 THEN 1 ELSE 0 END) as losses,
                AVG(pnl_percent) as avg_pnl,
                SUM(pnl_percent) as total_pnl,
                MAX(pnl_percent) as best_trade,
                MIN(pnl_percent) as worst_trade
            FROM signals
            WHERE status IN ('CLOSED', 'SL_HIT', 'TP1_HIT', 'TP2_HIT', 'TP3_HIT')
            AND pnl_percent IS NOT NULL
        """).fetchone()

        monthly = conn.execute("""
            SELECT
                strftime('%Y-%m', closed_at) as month,
                COUNT(*) as trades,
                SUM(CASE WHEN pnl_percent > 0 THEN 1 ELSE 0 END) as wins,
                ROUND(AVG(pnl_percent), 2) as avg_pnl,
                ROUND(SUM(pnl_percent), 2) as total_pnl
            FROM signals
            WHERE pnl_percent IS NOT NULL
            GROUP BY month
            ORDER BY month DESC
            LIMIT 6
        """).fetchall()

        return {
            "overall": dict(stats) if stats else {},
            "monthly": [dict(r) for r in monthly]
        }


def get_signal_history(signal_id: int) -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT * FROM signal_updates
            WHERE signal_id = ?
            ORDER BY created_at ASC
        """, (signal_id,)).fetchall()
        return [dict(r) for r in rows]
