"""
Market data collector — fetches historical candles via REST
and subscribes to real-time data via WebSocket (when available).
Supports proxy for users in regions where exchanges are blocked.
"""

import asyncio
import random
import math
from datetime import datetime, timezone, timedelta
from typing import Optional, Callable, Awaitable

import ccxt
from loguru import logger

from config.settings import settings
from data.store import save_candles
from utils.helpers import ts_to_dt


# ============================================================
# Exchange factory — builds ccxt instance with proxy if configured
# ============================================================

def _build_exchange(exchange_id: str):
    """Create a ccxt exchange instance with proxy and other options."""

    config: dict = {
        "enableRateLimit": True,
    }

    # Proxy support (http://127.0.0.1:7890 for Clash/V2Ray, etc.)
    if settings.http_proxy:
        config["httpProxy"] = settings.http_proxy
    if settings.https_proxy:
        config["httpsProxy"] = settings.https_proxy

    # Testnet / sandbox support
    if settings.exchange_testnet:
        config["options"] = {
            "defaultType": "spot",
            "sandbox": True,
        }

    exchange_class = getattr(ccxt, exchange_id, None)
    if exchange_class is None:
        raise ValueError(
            f"Exchange '{exchange_id}' not found in ccxt. "
            f"Available: binance, okx, bybit, coinbase, kraken, etc."
        )

    return exchange_class(config)


# ============================================================
# Historical data (REST)
# ============================================================

async def fetch_historical_candles(
    symbol: str = "BTC/USDT",
    timeframe: str = "1h",
    since_days: int = 7,
    exchange_id: Optional[str] = None,
) -> list[dict]:
    """
    Fetch historical OHLCV candles using ccxt REST API.

    Args:
        symbol: Trading pair (e.g., "BTC/USDT").
        timeframe: Candle timeframe ("1m", "5m", "15m", "1h", "4h", "1d").
        since_days: How many days of history to fetch.
        exchange_id: Exchange ID override.

    Returns:
        List of candle dicts ready for database insertion.
    """
    ex_id = exchange_id or settings.exchange_id
    logger.info(
        f"Connecting to {ex_id}..."
        + (f" (proxy: {settings.http_proxy})" if settings.http_proxy else "")
    )

    exchange = _build_exchange(ex_id)

    # Load markets first (required by ccxt)
    try:
        await asyncio.to_thread(exchange.load_markets)
    except Exception as e:
        logger.error(f"Failed to connect to {ex_id}: {e}")
        if not settings.http_proxy:
            logger.info(
                "TIP: If you're in a region where this exchange is blocked, "
                "set HTTP_PROXY in .env (e.g., http://127.0.0.1:7890)"
            )
        raise ConnectionError(
            f"Cannot reach {ex_id}. If behind a firewall, configure proxy in .env"
        ) from e

    since_ms = exchange.milliseconds() - since_days * 24 * 60 * 60 * 1000
    all_candles = []

    logger.info(
        f"Fetching {symbol} {timeframe} candles since {since_days} days ago..."
    )

    while True:
        try:
            ohlcv = await asyncio.to_thread(
                exchange.fetch_ohlcv, symbol, timeframe, since_ms, 1000
            )
        except Exception as e:
            logger.error(f"Fetch error: {e}")
            break

        if not ohlcv:
            break

        all_candles.extend(ohlcv)
        since_ms = ohlcv[-1][0] + 1

        if len(ohlcv) < 1000:
            break

        await asyncio.sleep(exchange.rateLimit / 1000)

    logger.info(f"Fetched {len(all_candles)} candles from {ex_id}")

    candles = [_parse_ccxt_candle(row, symbol, timeframe) for row in all_candles]
    return candles


def _parse_ccxt_candle(row: list, symbol: str, timeframe: str) -> dict:
    """Convert ccxt OHLCV row to our dict format."""
    return {
        "symbol": symbol,
        "timeframe": timeframe,
        "open_time": ts_to_dt(row[0]),
        "close_time": ts_to_dt(row[0] + _timeframe_ms(timeframe) - 1),
        "open": row[1],
        "high": row[2],
        "low": row[3],
        "close": row[4],
        "volume": row[5],
    }


# ============================================================
# Mock data generator — for development without exchange access
# ============================================================

def generate_mock_candles(
    symbol: str = "BTC/USDT",
    timeframe: str = "1h",
    since_days: int = 7,
    base_price: float = 50000.0,
    volatility: float = 0.02,
) -> list[dict]:
    """
    Generate realistic mock OHLCV data for development and testing.
    Uses geometric Brownian motion with trend and mean reversion.

    Args:
        symbol: Trading pair label.
        timeframe: Candle timeframe string.
        since_days: Number of days to generate.
        base_price: Starting price.
        volatility: Per-candle volatility (daily vol ≈ volatility * sqrt(n_candles)).

    Returns:
        List of candle dicts.
    """
    tf_minutes = _timeframe_minutes(timeframe)
    num_candles = int((since_days * 24 * 60) / tf_minutes)

    logger.info(
        f"Generating {num_candles} mock candles for {symbol} {timeframe} "
        f"(base={base_price}, vol={volatility})"
    )

    candles = []
    price = base_price
    now = datetime.now(timezone.utc)
    start_time = now - timedelta(days=since_days)

    for i in range(num_candles):
        open_time = start_time + timedelta(minutes=i * tf_minutes)
        close_time = open_time + timedelta(minutes=tf_minutes, seconds=-1)

        # Geometric Brownian motion with slight mean reversion
        drift = 0.0001 * (base_price - price) / base_price  # weak mean reversion
        shock = random.gauss(drift, volatility)

        open_price = price
        close_price = price * math.exp(shock)

        # Generate realistic OHLC
        wick_factor = volatility * 0.5
        high_price = max(open_price, close_price) * (1 + abs(random.gauss(0, wick_factor)))
        low_price = min(open_price, close_price) * (1 - abs(random.gauss(0, wick_factor)))

        volume = abs(random.gauss(100, 30))  # Simplified volume

        candles.append({
            "symbol": symbol,
            "timeframe": timeframe,
            "open_time": open_time,
            "close_time": close_time,
            "open": round(open_price, 2),
            "high": round(high_price, 2),
            "low": round(low_price, 2),
            "close": round(close_price, 2),
            "volume": round(volume, 4),
        })

        price = close_price

    logger.info(f"Generated {len(candles)} mock candles")
    return candles


# ============================================================
# Real-time data (WebSocket via ccxt.pro)
# ============================================================

class RealTimeCollector:
    """
    Real-time market data collector.
    Falls back to mock data generation if exchange is unreachable.
    """

    def __init__(self, exchange_id: Optional[str] = None):
        self.exchange_id = exchange_id or settings.exchange_id
        self._exchange = None
        self._callbacks: dict[str, list[Callable]] = {}
        self._running = False

    def on_candle(self, callback: Callable[[dict], Awaitable[None]]) -> None:
        """Register a callback for incoming candle data."""
        if "candle" not in self._callbacks:
            self._callbacks["candle"] = []
        self._callbacks["candle"].append(callback)

    async def _emit(self, event_type: str, data: dict) -> None:
        """Emit data to all registered callbacks."""
        for cb in self._callbacks.get(event_type, []):
            try:
                await cb(data)
            except Exception:
                logger.exception(f"Callback error for {event_type}")

    async def start(
        self,
        symbols: list[str],
        timeframe: str = "1m",
        use_mock: bool = False,
    ) -> None:
        """
        Start real-time data streaming.

        Args:
            symbols: List of symbols to watch.
            timeframe: Candle timeframe.
            use_mock: If True, generate mock data instead of connecting to exchange.
        """
        self._running = True

        if use_mock:
            logger.info("Starting MOCK real-time data generator")
            await self._run_mock(symbols, timeframe)
        else:
            await self._run_live(symbols, timeframe)

    async def _run_live(self, symbols: list[str], timeframe: str) -> None:
        """Stream real data from exchange via WebSocket."""
        try:
            import ccxt.pro as ccxtpro
        except ImportError:
            logger.warning("ccxt.pro not available, falling back to mock mode")
            await self._run_mock(symbols, timeframe)
            return

        exchange_class = getattr(ccxtpro, self.exchange_id, None)
        if exchange_class is None:
            logger.error(f"Exchange {self.exchange_id} not available in ccxt.pro")
            return

        config: dict = {"enableRateLimit": True}
        if settings.http_proxy:
            config["httpProxy"] = settings.http_proxy
        if settings.https_proxy:
            config["httpsProxy"] = settings.https_proxy

        self._exchange = exchange_class(config)

        logger.info(
            f"Real-time collector LIVE | {self.exchange_id} "
            f"symbols={symbols} tf={timeframe}"
        )

        while self._running:
            try:
                for symbol in symbols:
                    candles = await self._exchange.watch_ohlcv(symbol, timeframe)
                    if candles:
                        latest = candles[-1]
                        candle_data = {
                            "symbol": symbol,
                            "timeframe": timeframe,
                            "open_time": ts_to_dt(latest[0]),
                            "open": latest[1],
                            "high": latest[2],
                            "low": latest[3],
                            "close": latest[4],
                            "volume": latest[5],
                        }
                        await self._emit("candle", candle_data)
                        await save_candles([{
                            **candle_data,
                            "close_time": ts_to_dt(
                                latest[0] + _timeframe_ms(timeframe) - 1
                            ),
                        }])

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"WebSocket error: {e}, reconnecting in 5s...")
                await asyncio.sleep(5)

        if self._exchange:
            await self._exchange.close()
        logger.info("Live collector stopped")

    async def _run_mock(self, symbols: list[str], timeframe: str) -> None:
        """Generate mock real-time data at each candle interval."""

        tf_seconds = max(_timeframe_minutes(timeframe) * 60 // 60, 1)

        logger.info(
            f"Real-time collector MOCK | symbols={symbols} tf={timeframe}"
        )

        # Start prices for mock symbols
        prices = {
            "BTC/USDT": 50000.0,
            "ETH/USDT": 3000.0,
            "SOL/USDT": 150.0,
            "BNB/USDT": 500.0,
        }

        while self._running:
            now = datetime.now(timezone.utc)
            for symbol in symbols:
                base = prices.get(symbol, 100.0)
                change_pct = random.gauss(0, 0.005)
                new_price = base * (1 + change_pct)
                prices[symbol] = new_price

                candle_data = {
                    "symbol": symbol,
                    "timeframe": timeframe,
                    "open_time": now,
                    "open": round(base, 2),
                    "high": round(max(base, new_price) * 1.002, 2),
                    "low": round(min(base, new_price) * 0.998, 2),
                    "close": round(new_price, 2),
                    "volume": round(abs(random.gauss(50, 20)), 4),
                }
                await self._emit("candle", candle_data)

            await asyncio.sleep(tf_seconds)

        logger.info("Mock collector stopped")

    async def stop(self) -> None:
        """Stop the real-time collector."""
        self._running = False


# ============================================================
# Helpers
# ============================================================

def _timeframe_ms(timeframe: str) -> int:
    """Convert timeframe string to milliseconds."""
    return _timeframe_minutes(timeframe) * 60 * 1000


def _timeframe_minutes(timeframe: str) -> int:
    """Convert timeframe string to minutes."""
    unit = timeframe[-1].lower()
    value = int(timeframe[:-1])
    multipliers = {"m": 1, "h": 60, "d": 1440, "w": 10080}
    return value * multipliers.get(unit, 1)
