"""
Database operations — async SQLAlchemy wrapper.
Handles session management and CRUD for all models.
"""

from contextlib import asynccontextmanager
from typing import AsyncGenerator, Optional, Sequence

from loguru import logger
from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from config.settings import settings
from data.models import Base, Candle, Order, Trade, Position, EquitySnapshot, SignalLog


# Global engine and session factory
_engine = None
_session_factory: Optional[async_sessionmaker[AsyncSession]] = None


async def init_db() -> None:
    """Initialize database engine and create all tables."""
    global _engine, _session_factory

    _engine = create_async_engine(settings.database_url, echo=False)
    _session_factory = async_sessionmaker(_engine, expire_on_commit=False)

    async with _engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    logger.info(f"Database initialized | url={settings.database_url}")


async def close_db() -> None:
    """Close database connection."""
    global _engine
    if _engine:
        await _engine.dispose()
        logger.info("Database connection closed")


@asynccontextmanager
async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """Context manager for async database sessions."""
    if _session_factory is None:
        raise RuntimeError("Database not initialized. Call init_db() first.")
    async with _session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


# ============================================================
# Candle operations
# ============================================================

async def save_candles(candles: list[dict]) -> int:
    """Bulk insert or update candles. Returns count of new rows."""
    async with get_session() as session:
        count = 0
        for c in candles:
            # Check if exists
            stmt = select(Candle).where(
                and_(
                    Candle.symbol == c["symbol"],
                    Candle.timeframe == c["timeframe"],
                    Candle.open_time == c["open_time"],
                )
            )
            result = await session.execute(stmt)
            existing = result.scalar_one_or_none()

            if existing:
                # Update
                existing.open = c["open"]
                existing.high = c["high"]
                existing.low = c["low"]
                existing.close = c["close"]
                existing.volume = c["volume"]
                existing.close_time = c["close_time"]
            else:
                session.add(Candle(**c))
                count += 1

        await session.flush()
        return count


async def get_candles(
    symbol: str,
    timeframe: str,
    since: Optional[str] = None,
    until: Optional[str] = None,
    limit: int = 500,
) -> list[Candle]:
    """Query candles from the database."""
    async with get_session() as session:
        stmt = select(Candle).where(
            Candle.symbol == symbol,
            Candle.timeframe == timeframe,
        )
        if since:
            stmt = stmt.where(Candle.open_time >= since)
        if until:
            stmt = stmt.where(Candle.open_time <= until)

        stmt = stmt.order_by(Candle.open_time.asc()).limit(limit)
        result = await session.execute(stmt)
        return list(result.scalars().all())


async def get_candle_count(symbol: str, timeframe: str) -> int:
    """Count candles for a symbol/timeframe."""
    async with get_session() as session:
        stmt = select(func.count()).where(
            Candle.symbol == symbol,
            Candle.timeframe == timeframe,
        )
        result = await session.execute(stmt)
        return result.scalar() or 0


# ============================================================
# Order operations
# ============================================================

async def save_order(order_data: dict) -> Order:
    """Insert a new order record."""
    async with get_session() as session:
        order = Order(**order_data)
        session.add(order)
        await session.flush()
        return order


async def update_order(order_id: int, updates: dict) -> Optional[Order]:
    """Update an existing order."""
    async with get_session() as session:
        stmt = select(Order).where(Order.id == order_id)
        result = await session.execute(stmt)
        order = result.scalar_one_or_none()
        if order:
            for key, value in updates.items():
                setattr(order, key, value)
            await session.flush()
        return order


async def get_open_orders(symbol: Optional[str] = None) -> list[Order]:
    """Get all open orders, optionally filtered by symbol."""
    async with get_session() as session:
        stmt = select(Order).where(Order.status == "open")
        if symbol:
            stmt = stmt.where(Order.symbol == symbol)
        result = await session.execute(stmt)
        return list(result.scalars().all())


# ============================================================
# Trade operations
# ============================================================

async def save_trade(trade_data: dict) -> Trade:
    """Insert a trade record."""
    async with get_session() as session:
        trade = Trade(**trade_data)
        session.add(trade)
        await session.flush()
        return trade


# ============================================================
# Position operations
# ============================================================

async def upsert_position(symbol: str, updates: dict) -> Position:
    """Insert or update a position record."""
    async with get_session() as session:
        stmt = select(Position).where(Position.symbol == symbol)
        result = await session.execute(stmt)
        pos = result.scalar_one_or_none()

        if pos:
            for key, value in updates.items():
                setattr(pos, key, value)
        else:
            pos = Position(symbol=symbol, **updates)
            session.add(pos)

        await session.flush()
        return pos


async def get_positions() -> list[Position]:
    """Get all positions with non-zero quantity."""
    async with get_session() as session:
        stmt = select(Position).where(Position.quantity != 0)
        result = await session.execute(stmt)
        return list(result.scalars().all())


# ============================================================
# Signal operations
# ============================================================

async def log_signal(signal_data: dict) -> SignalLog:
    """Record a signal to the log."""
    async with get_session() as session:
        log_entry = SignalLog(**signal_data)
        session.add(log_entry)
        await session.flush()
        return log_entry


async def get_recent_signals(limit: int = 50) -> list[SignalLog]:
    """Get most recent signals."""
    async with get_session() as session:
        stmt = (
            select(SignalLog)
            .order_by(SignalLog.created_at.desc())
            .limit(limit)
        )
        result = await session.execute(stmt)
        return list(result.scalars().all())


# ============================================================
# Equity operations
# ============================================================

async def save_equity_snapshot(data: dict) -> EquitySnapshot:
    """Save a daily equity snapshot."""
    async with get_session() as session:
        snap = EquitySnapshot(**data)
        session.add(snap)
        await session.flush()
        return snap


async def get_equity_curve(limit: int = 365) -> list[EquitySnapshot]:
    """Get equity curve data."""
    async with get_session() as session:
        stmt = (
            select(EquitySnapshot)
            .order_by(EquitySnapshot.timestamp.desc())
            .limit(limit)
        )
        result = await session.execute(stmt)
        return list(result.scalars().all())
