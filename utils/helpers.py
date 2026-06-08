"""
Utility helper functions.
"""

from datetime import datetime, timezone
from decimal import Decimal, ROUND_DOWN
from typing import Any


def utc_now() -> datetime:
    """Return current UTC datetime."""
    return datetime.now(timezone.utc)


def ts_to_dt(ts: float | int) -> datetime:
    """Convert Unix timestamp (ms or s) to UTC datetime."""
    if ts > 1e12:  # milliseconds
        ts = ts / 1000.0
    return datetime.fromtimestamp(ts, tz=timezone.utc)


def dt_to_ts(dt: datetime) -> int:
    """Convert datetime to Unix timestamp in milliseconds."""
    return int(dt.timestamp() * 1000)


def round_down(value: float, decimals: int) -> float:
    """Round down a float to given decimal places."""
    d = Decimal(str(value))
    return float(d.quantize(Decimal(10) ** -decimals, rounding=ROUND_DOWN))


def format_price(price: float, decimals: int = 4) -> str:
    """Format a price with given decimal precision."""
    return f"{price:.{decimals}f}"


def format_pnl(pnl: float) -> str:
    """Format PnL with color-friendly sign."""
    sign = "+" if pnl >= 0 else ""
    return f"{sign}{pnl:.2f}"


def safe_div(a: float, b: float, default: float = 0.0) -> float:
    """Safe division, return default if b is zero."""
    return a / b if b != 0 else default
