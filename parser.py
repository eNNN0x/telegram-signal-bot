import re
import logging
from typing import Optional
from database.signals_repo import Signal

logger = logging.getLogger(__name__)

PAIR_PATTERN = re.compile(r'\b([A-Z]{2,10})/?(USDT|BTC|ETH|BNB|BUSD)\b', re.IGNORECASE)
PRICE_PATTERN = re.compile(r'[\d,]+\.?\d*')


def parse_signal_from_text(text: str) -> Optional[Signal]:
    """
    Parse a signal from free-form text.

    Supported formats:
    ---
    BTCUSDT LONG
    Entry: 42000
    SL: 41000
    TP1: 43000
    TP2: 44000
    TP3: 45500
    TF: 4H
    Leverage: 5x
    ---
    Or inline: BTC LONG 42000 SL:41000 TP:43000
    """
    text = text.strip().upper()
    lines = [l.strip() for l in text.split('\n') if l.strip()]

    pair = None
    direction = None
    entry = None
    stop_loss = None
    tp1 = tp2 = tp3 = None
    timeframe = "1H"
    leverage = 1
    exchange = "BINANCE"
    notes = None

    def extract_price(s: str) -> Optional[float]:
        s = s.replace(",", "")
        match = PRICE_PATTERN.search(s)
        return float(match.group()) if match else None

    for line in lines:
        if any(kw in line for kw in ["ENTRY", "ENTER", "BUY AT", "SELL AT", "PRICE:"]):
            val = extract_price(line.split(":", 1)[-1] if ":" in line else line)
            if val:
                entry = val
        elif any(kw in line for kw in ["SL", "STOP LOSS", "STOPLOSS", "STOP:"]):
            val = extract_price(line.split(":", 1)[-1] if ":" in line else line)
            if val:
                stop_loss = val
        elif "TP3" in line or "TAKE PROFIT 3" in line or "TARGET 3" in line:
            val = extract_price(line.split(":", 1)[-1] if ":" in line else line)
            if val:
                tp3 = val
        elif "TP2" in line or "TAKE PROFIT 2" in line or "TARGET 2" in line:
            val = extract_price(line.split(":", 1)[-1] if ":" in line else line)
            if val:
                tp2 = val
        elif "TP1" in line or "TP" in line or "TAKE PROFIT" in line or "TARGET" in line:
            val = extract_price(line.split(":", 1)[-1] if ":" in line else line)
            if val and not tp1:
                tp1 = val
        elif "LONG" in line:
            direction = "LONG"
            pair_match = PAIR_PATTERN.search(line)
            if pair_match:
                pair = (pair_match.group(1) + pair_match.group(2)).upper()
        elif "SHORT" in line:
            direction = "SHORT"
            pair_match = PAIR_PATTERN.search(line)
            if pair_match:
                pair = (pair_match.group(1) + pair_match.group(2)).upper()
        elif "TF" in line or "TIMEFRAME" in line or "TIME FRAME" in line:
            val = line.split(":", 1)[-1].strip() if ":" in line else ""
            if val:
                timeframe = val
        elif "LEVERAGE" in line or "LEV:" in line:
            match = re.search(r'(\d+)', line)
            if match:
                leverage = int(match.group(1))
        elif "BINANCE" in line or "BYBIT" in line or "OKX" in line or "KUCOIN" in line:
            for ex in ["BINANCE", "BYBIT", "OKX", "KUCOIN", "BITMEX", "DERIBIT"]:
                if ex in line:
                    exchange = ex
                    break
        elif "NOTE" in line or "REASON" in line or "ANALYSIS" in line:
            notes = line.split(":", 1)[-1].strip() if ":" in line else None

    if not pair:
        pair_match = PAIR_PATTERN.search(text)
        if pair_match:
            pair = (pair_match.group(1) + pair_match.group(2)).upper()

    if not all([pair, direction, entry, stop_loss, tp1]):
        logger.warning("Failed to parse signal from text. Missing required fields.")
        return None

    try:
        return Signal(
            pair=pair,
            direction=direction,
            entry=entry,
            stop_loss=stop_loss,
            take_profit_1=tp1,
            take_profit_2=tp2,
            take_profit_3=tp3,
            timeframe=timeframe,
            leverage=leverage,
            exchange=exchange,
            notes=notes,
        )
    except Exception as e:
        logger.error("Signal creation failed: %s", e)
        return None


SIGNAL_FORMAT_HELP = """
*Signal Format:*

```
BTCUSDT LONG
Entry: 42000
SL: 41000
TP1: 43000
TP2: 44500
TP3: 46000
TF: 4H
Leverage: 5x
Exchange: BINANCE
Note: Strong support at 42k
```

*Required fields:* Pair, Direction, Entry, SL, TP1
*Optional:* TP2, TP3, TF, Leverage, Exchange, Note
"""
