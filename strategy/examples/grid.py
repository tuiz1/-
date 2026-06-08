"""
Grid Trading Strategy — places buy/sell orders at regular price intervals.

Parameters:
  - grid_size: Number of grid levels on each side (default 5)
  - grid_spacing_pct: Price spacing between grid levels in % (default 2.0)
  - base_amount: Amount per grid order in quote currency (default 100.0 USD)
"""

from typing import Optional

from loguru import logger

from strategy.base import BaseStrategy, CandleData
from strategy.signal import Signal
from strategy.registry import register


@register("grid")
class GridStrategy(BaseStrategy):
    """Basic grid trading strategy."""

    params = {
        "grid_size": 5,
        "grid_spacing_pct": 2.0,
        "base_amount": 100.0,        # USDT per grid level
        "min_confidence": 0.8,
    }
    name = "grid"

    def __init__(self, symbols: list[str], **kwargs):
        super().__init__(symbols, **kwargs)
        # Track last trade price as the grid center
        self._grid_center: dict[str, float] = {}
        # Track filled grid levels: set of price levels we have open orders at
        self._filled_levels: dict[str, set[float]] = {
            sym: set() for sym in symbols
        }

    async def on_init(self) -> None:
        logger.info(
            f"Grid strategy ready | "
            f"grid_size={self.params['grid_size']} "
            f"spacing={self.params['grid_spacing_pct']}%"
        )

    async def on_candle(self, candle: CandleData) -> Optional[Signal]:
        sym = candle.symbol
        grid_size = self.params["grid_size"]
        spacing_pct = self.params["grid_spacing_pct"] / 100.0

        # Initialize or update grid center
        if sym not in self._grid_center:
            self._grid_center[sym] = candle.close
            logger.info(f"Grid center for {sym} set to {candle.close:.2f}")
            return None

        center = self._grid_center[sym]
        deviation = (candle.close - center) / center

        # If price deviates too far, recenter the grid
        max_deviation = grid_size * spacing_pct * 2
        if abs(deviation) > max_deviation:
            logger.info(
                f"{sym} price deviated {deviation:.2%} from grid center, "
                f"recentering to {candle.close:.2f}"
            )
            self._grid_center[sym] = candle.close
            self._filled_levels[sym].clear()
            return None

        # Check grid levels
        for i in range(1, grid_size + 1):
            buy_level = round(center * (1 - spacing_pct * i), 2)
            sell_level = round(center * (1 + spacing_pct * i), 2)

            # Buy signal: price touched a buy level
            if candle.low <= buy_level and buy_level not in self._filled_levels[sym]:
                self._filled_levels[sym].add(buy_level)
                logger.info(
                    f"GRID BUY | {sym} touched {buy_level:.2f} "
                    f"(level {i}/{grid_size}) | price={candle.close:.2f}"
                )
                return self.create_signal(
                    symbol=sym,
                    direction="long",
                    price=buy_level,
                    confidence=0.85,
                    reason=f"Grid buy level {i}/{grid_size} at {buy_level:.2f}",
                    amount_pct=1.0 / grid_size,
                )

            # Sell signal: price touched a sell level
            if candle.high >= sell_level and sell_level not in self._filled_levels[sym]:
                self._filled_levels[sym].add(sell_level)
                logger.info(
                    f"GRID SELL | {sym} touched {sell_level:.2f} "
                    f"(level {i}/{grid_size}) | price={candle.close:.2f}"
                )
                return self.create_signal(
                    symbol=sym,
                    direction="short",
                    price=sell_level,
                    confidence=0.85,
                    reason=f"Grid sell level {i}/{grid_size} at {sell_level:.2f}",
                    amount_pct=1.0 / grid_size,
                )

        return None
