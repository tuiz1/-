"""
Abstract base class for all trading strategies.

To create a new strategy:
1. Subclass BaseStrategy
2. Override on_candle() (required)
3. Optionally override on_init(), on_orderbook(), on_trade()
4. Return Signal objects from your handlers
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional

from loguru import logger

from strategy.signal import Signal


@dataclass
class CandleData:
    """Simplified candle data passed to strategies (decoupled from DB model)."""
    symbol: str
    timeframe: str
    open_time: object            # datetime
    open: float
    high: float
    low: float
    close: float
    volume: float


class BaseStrategy(ABC):
    """
    Strategy base class.

    Usage::

        class MyStrategy(BaseStrategy):
            params = {"fast": 10, "slow": 30}

            async def on_candle(self, candle: CandleData) -> Signal | None:
                # Your logic here
                return Signal(...)
    """

    # Override these in subclasses
    params: dict = {}
    name: str = "base"

    def __init__(self, symbols: list[str], **kwargs):
        """
        Args:
            symbols: List of trading pairs this strategy watches.
            **kwargs: Override default params.
        """
        self.symbols = symbols
        # Merge default params with overrides
        self.params = {**self.params, **kwargs}
        self._candle_history: dict[str, list[CandleData]] = {}
        self._signal_count: int = 0

        logger.info(
            f"Strategy '{self.name}' initialized | "
            f"symbols={symbols} | params={self.params}"
        )

    # ================================================================
    # Lifecycle hooks — override these
    # ================================================================

    async def on_init(self) -> None:
        """
        Called once when the strategy starts.
        Use this to set up indicators, load state, etc.
        """
        ...

    async def on_candle(self, candle: CandleData) -> Optional[Signal]:
        """
        Called when a new candle is received.
        **Must be overridden by subclasses.**

        Args:
            candle: The new (or updated) candle data.

        Returns:
            A Signal if a trade action is desired, or None.
        """
        ...

    async def on_orderbook(self, symbol: str, bids: list, asks: list) -> Optional[Signal]:
        """
        Called when order book updates (optional to override).

        Args:
            symbol: Trading pair.
            bids: List of [price, amount] pairs (sorted best to worst).
            asks: List of [price, amount] pairs (sorted best to worst).

        Returns:
            A Signal or None.
        """
        ...

    async def on_trade(self, symbol: str, price: float, amount: float) -> Optional[Signal]:
        """
        Called on each public trade/tick (optional to override).
        """
        ...

    async def on_position_update(self, symbol: str, quantity: float, avg_price: float) -> None:
        """
        Called when the system's position for a symbol changes.
        Override to adjust strategy state based on filled orders.
        """
        ...

    # ================================================================
    # Helpers for subclasses
    # ================================================================

    def get_history(self, symbol: str) -> list[CandleData]:
        """Get candle history for a symbol (in-memory buffer)."""
        return self._candle_history.get(symbol, [])

    def _record_candle(self, candle: CandleData) -> None:
        """Append candle to in-memory history buffer."""
        if candle.symbol not in self._candle_history:
            self._candle_history[candle.symbol] = []
        history = self._candle_history[candle.symbol]
        history.append(candle)
        # Keep limited history to avoid memory bloat
        max_len = 500
        if len(history) > max_len:
            self._candle_history[candle.symbol] = history[-max_len:]

    async def push_candle(self, candle: CandleData) -> Optional[Signal]:
        """Called by the engine when a new candle arrives.
        Records history and delegates to on_candle."""
        self._record_candle(candle)
        signal = await self.on_candle(candle)
        if signal:
            signal.strategy = self.name
            self._signal_count += 1
        return signal

    def create_signal(
        self,
        symbol: str,
        direction: str,
        price: Optional[float] = None,
        confidence: float = 0.5,
        reason: str = "",
        amount_pct: float = 1.0,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None,
        expires_in: int = 60,
    ) -> Signal:
        """Factory method to create a Signal with strategy name pre-filled."""
        return Signal(
            symbol=symbol,
            direction=direction,  # type: ignore
            price=price,
            confidence=confidence,
            reason=reason,
            strategy=self.name,
            amount_pct=amount_pct,
            stop_loss=stop_loss,
            take_profit=take_profit,
            expires_in=expires_in,
        )

    def get_param(self, key: str, default=None):
        """Get a strategy parameter value."""
        return self.params.get(key, default)

    def __repr__(self):
        return f"<{self.name} symbols={self.symbols}>"
