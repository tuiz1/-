"""
SQLAlchemy ORM models for the trading system.
"""

from datetime import datetime

from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    DateTime,
    Boolean,
    UniqueConstraint,
    Index,
    create_engine,
)
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


# ============================================================
# Market Data
# ============================================================

class Candle(Base):
    """OHLCV candle data for a symbol and timeframe."""

    __tablename__ = "candles"
    __table_args__ = (
        UniqueConstraint("symbol", "timeframe", "open_time", name="uq_candle"),
        Index("idx_candle_symbol_tf_time", "symbol", "timeframe", "open_time"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    symbol = Column(String(20), nullable=False)
    timeframe = Column(String(10), nullable=False)  # "1m", "5m", "1h", "1d", etc.
    open_time = Column(DateTime, nullable=False)     # UTC
    close_time = Column(DateTime, nullable=False)

    open = Column(Float, nullable=False)
    high = Column(Float, nullable=False)
    low = Column(Float, nullable=False)
    close = Column(Float, nullable=False)
    volume = Column(Float, nullable=False)

    created_at = Column(DateTime, default=datetime.utcnow)

    def __repr__(self):
        return (
            f"<Candle {self.symbol} {self.timeframe} "
            f"{self.open_time} O={self.open} C={self.close}>"
        )


# ============================================================
# Orders & Trades
# ============================================================

class Order(Base):
    """Tracked order (placed or simulated)."""

    __tablename__ = "orders"
    __table_args__ = (
        Index("idx_order_symbol_status", "symbol", "status"),
        Index("idx_order_strategy", "strategy"),
        Index("idx_order_created", "created_at"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    exchange_id = Column(String(50))           # Exchange-assigned order ID
    symbol = Column(String(20), nullable=False)
    side = Column(String(10), nullable=False)   # "buy" | "sell"
    order_type = Column(String(20), default="market")  # "market" | "limit" | "stop"
    price = Column(Float, nullable=True)        # None for market orders
    amount = Column(Float, nullable=False)
    filled = Column(Float, default=0.0)
    cost = Column(Float, default=0.0)           # Total cost in quote currency
    fee = Column(Float, default=0.0)
    status = Column(String(20), default="open")  # open | filled | canceled | rejected
    strategy = Column(String(50))               # Which strategy created this order
    mode = Column(String(20), default="auto")    # auto | semi | manual
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)

    def __repr__(self):
        return (
            f"<Order {self.side} {self.symbol} "
            f"amt={self.amount} filled={self.filled} status={self.status}>"
        )


class Trade(Base):
    """Individual trade / fill record."""

    __tablename__ = "trades"

    id = Column(Integer, primary_key=True, autoincrement=True)
    order_id = Column(Integer, nullable=False)   # FK to orders.id
    symbol = Column(String(20), nullable=False)
    side = Column(String(10), nullable=False)
    price = Column(Float, nullable=False)
    amount = Column(Float, nullable=False)
    cost = Column(Float, nullable=False)
    fee = Column(Float, default=0.0)
    fee_currency = Column(String(10))
    timestamp = Column(DateTime, default=datetime.utcnow)

    def __repr__(self):
        return (
            f"<Trade {self.side} {self.symbol} "
            f"price={self.price} amt={self.amount}>"
        )


# ============================================================
# Position & Portfolio
# ============================================================

class Position(Base):
    """Current position snapshot for a symbol."""

    __tablename__ = "positions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    symbol = Column(String(20), nullable=False, unique=True)
    quantity = Column(Float, default=0.0)
    avg_price = Column(Float, default=0.0)         # Average entry price
    current_price = Column(Float, default=0.0)     # Latest mark price
    unrealized_pnl = Column(Float, default=0.0)
    realized_pnl = Column(Float, default=0.0)
    updated_at = Column(DateTime, default=datetime.utcnow)

    def __repr__(self):
        return (
            f"<Position {self.symbol} qty={self.quantity} "
            f"avg={self.avg_price} uPNL={self.unrealized_pnl:.2f}>"
        )


class EquitySnapshot(Base):
    """Daily (or periodic) equity snapshot for performance tracking."""

    __tablename__ = "equity_snapshots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False)
    total_equity = Column(Float, default=0.0)
    cash = Column(Float, default=0.0)
    position_value = Column(Float, default=0.0)
    daily_pnl = Column(Float, default=0.0)

    def __repr__(self):
        return f"<Equity {self.timestamp.date()} total={self.total_equity:.2f}>"


# ============================================================
# Signal Log
# ============================================================

class SignalLog(Base):
    """Immutable log of every signal generated and its outcome."""

    __tablename__ = "signal_logs"
    __table_args__ = (
        Index("idx_signal_strategy", "strategy"),
        Index("idx_signal_created", "created_at"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    strategy = Column(String(50), nullable=False)
    symbol = Column(String(20), nullable=False)
    direction = Column(String(10), nullable=False)   # long | short | close
    price = Column(Float, nullable=True)
    confidence = Column(Float, default=1.0)
    reason = Column(String(200))
    action = Column(String(20), default="generated")  # generated|approved|rejected|executed|expired
    reject_reason = Column(String(200))               # Why rejected, if applicable
    created_at = Column(DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f"<Signal {self.strategy} {self.symbol} {self.direction} action={self.action}>"
