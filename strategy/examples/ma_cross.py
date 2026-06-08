"""
Moving Average Crossover Strategy — the classic "hello world" of trading.

Generates:
  - LONG signal when fast MA crosses ABOVE slow MA (golden cross)
  - CLOSE signal when fast MA crosses BELOW slow MA (death cross)

Parameters:
  - fast: Fast MA period (default 10)
  - slow: Slow MA period (default 30)
  - min_confidence: Minimum signal confidence (default 0.5)
"""

from typing import Optional

from loguru import logger

from strategy.base import BaseStrategy, CandleData
from strategy.signal import Signal
from strategy.registry import register


@register("ma_cross")
class MACrossStrategy(BaseStrategy):
    """Dual moving average crossover strategy."""

    params = {
        "fast": 10,
        "slow": 30,
        "min_confidence": 0.6,
    }
    name = "ma_cross"

    def __init__(self, symbols: list[str], **kwargs):
        super().__init__(symbols, **kwargs)
        # Track the last MA state for crossover detection
        # True = fast above slow (bullish), False = fast below slow (bearish)
        self._ma_state: dict[str, Optional[bool]] = {
            sym: None for sym in symbols
        }

    def _calc_sma(self, prices: list[float], period: int) -> Optional[float]:
        """Calculate Simple Moving Average."""
        if len(prices) < period:
            return None
        return sum(prices[-period:]) / period

    async def on_init(self) -> None:
        logger.info(f"MA Crossover ready | fast={self.params['fast']} "
                     f"slow={self.params['slow']}")

    async def on_candle(self, candle: CandleData) -> Optional[Signal]:
        fast_period = self.params["fast"]
        slow_period = self.params["slow"]
        min_conf = self.params["min_confidence"]

        history = self.get_history(candle.symbol)
        closes = [c.close for c in history]

        fast_ma = self._calc_sma(closes, fast_period)
        slow_ma = self._calc_sma(closes, slow_period)

        if fast_ma is None or slow_ma is None:
            return None  # Not enough data yet

        fast_above_slow = fast_ma > slow_ma
        prev_state = self._ma_state.get(candle.symbol)

        # Update state
        self._ma_state[candle.symbol] = fast_above_slow

        if prev_state is None:
            return None  # First data point — no signal

        # --- Golden Cross: fast crosses ABOVE slow ---
        if fast_above_slow and not prev_state:
            # Calculate confidence based on MA separation
            separation = abs(fast_ma - slow_ma) / slow_ma
            confidence = min(0.5 + separation * 100, 1.0)

            if confidence < min_conf:
                logger.debug(
                    f"Golden cross on {candle.symbol} but confidence "
                    f"{confidence:.2f} < {min_conf}"
                )
                return None

            logger.info(
                f"GOLDEN CROSS | {candle.symbol} | "
                f"fast({fast_period})={fast_ma:.2f} > "
                f"slow({slow_period})={slow_ma:.2f} | "
                f"price={candle.close:.2f} | confidence={confidence:.2f}"
            )

            return self.create_signal(
                symbol=candle.symbol,
                direction="long",
                confidence=confidence,
                reason=f"Golden cross: MA{fast_period}({fast_ma:.2f}) > MA{slow_period}({slow_ma:.2f})",
                amount_pct=1.0,
            )

        # --- Death Cross: fast crosses BELOW slow ---
        if not fast_above_slow and prev_state:
            separation = abs(slow_ma - fast_ma) / slow_ma
            confidence = min(0.5 + separation * 100, 1.0)

            if confidence < min_conf:
                return None

            logger.info(
                f"DEATH CROSS | {candle.symbol} | "
                f"fast({fast_period})={fast_ma:.2f} < "
                f"slow({slow_period})={slow_ma:.2f} | "
                f"price={candle.close:.2f} | confidence={confidence:.2f}"
            )

            return self.create_signal(
                symbol=candle.symbol,
                direction="close",
                confidence=confidence,
                reason=f"Death cross: MA{fast_period}({fast_ma:.2f}) < MA{slow_period}({slow_ma:.2f})",
            )

        return None
