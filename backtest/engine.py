"""
Event-driven backtest engine.

Walks through historical candles chronologically, feeds them to
the strategy, simulates fills through the broker, tracks portfolio
state, and computes metrics.
"""

from typing import Optional

from loguru import logger

from strategy.base import BaseStrategy, CandleData
from strategy.signal import Signal
from risk.manager import RiskManager
from backtest.broker import SimBroker, SimFill


class BacktestPortfolio:
    """Tracks portfolio state during backtest."""

    def __init__(self, initial_capital: float):
        self.initial_capital = initial_capital
        self.cash = initial_capital
        self.position_qty: dict[str, float] = {}       # symbol → quantity
        self.position_avg_price: dict[str, float] = {}  # symbol → avg entry
        self.equity_curve: list[float] = [initial_capital]
        self.trades: list[dict] = []
        self._timestamps: list = []

    @property
    def total_equity(self) -> float:
        """Cash + current position values."""
        total = self.cash
        for sym, qty in self.position_qty.items():
            # Use latest equity curve value to estimate position value
            # This is approximate; for precise value need latest price
            pass
        return self.cash  # Simplified — updated via record_step

    def get_position_value(self, symbol: str, current_price: float) -> float:
        """Get current market value of position in a symbol."""
        qty = self.position_qty.get(symbol, 0)
        return abs(qty) * current_price

    def record_step(self, timestamp, prices: dict[str, float]) -> None:
        """Record equity at this point in time."""
        total = self.cash
        for sym, qty in self.position_qty.items():
            price = prices.get(sym, 0)
            total += qty * price
        self.equity_curve.append(total)
        self._timestamps.append(timestamp)

    def apply_fill(self, fill: SimFill) -> None:
        """
        Apply a trade fill to the portfolio.

        - Buy: increase position, decrease cash
        - Sell: decrease position, increase cash
        """
        sym = fill.symbol

        if fill.side == "buy":
            # Increase position
            old_qty = self.position_qty.get(sym, 0)
            old_avg = self.position_avg_price.get(sym, 0)
            new_qty = old_qty + fill.amount

            if new_qty > 0:
                new_avg = (
                    (old_qty * old_avg + fill.amount * fill.price) / new_qty
                )
                self.position_avg_price[sym] = new_avg
            self.position_qty[sym] = new_qty
            self.cash -= fill.cost

        elif fill.side == "sell":
            old_qty = self.position_qty.get(sym, 0)
            old_avg = self.position_avg_price.get(sym, 0)

            # If no position, treat as initiating a short (simplified)
            if old_qty <= 0:
                # Open short: track negative position
                new_qty = old_qty - fill.amount
                self.position_qty[sym] = new_qty
                self.position_avg_price[sym] = fill.price
                self.cash += fill.amount * fill.price - fill.fee
                return  # No realized PnL yet

            # Closing/reducing long position
            close_qty = min(fill.amount, old_qty)
            realized_pnl = close_qty * (fill.price - old_avg) - fill.fee

            new_qty = old_qty - fill.amount
            self.position_qty[sym] = new_qty
            if new_qty <= 0:
                self.position_avg_price.pop(sym, None)
                self.position_qty.pop(sym, None)

            self.cash += fill.amount * fill.price - fill.fee

            # Record trade
            self.trades.append({
                "symbol": sym,
                "side": fill.side,
                "amount": fill.amount,
                "entry_price": old_avg,
                "exit_price": fill.price,
                "pnl": realized_pnl,
                "pnl_pct": (realized_pnl / (old_avg * fill.amount)) if old_avg > 0 else 0,
                "fee": fill.fee,
                "timestamp": fill.timestamp,
            })


class BacktestEngine:
    """
    Event-driven backtest engine.

    Usage::

        engine = BacktestEngine(strategy, initial_capital=10000)
        result = await engine.run(candles)
        print(result.metrics)
    """

    def __init__(
        self,
        strategy: BaseStrategy,
        initial_capital: float = 10000.0,
        fee_pct: float = 0.001,
        slippage_pct: float = 0.0005,
        use_risk_manager: bool = True,
    ):
        self.strategy = strategy
        self.initial_capital = initial_capital
        self.portfolio = BacktestPortfolio(initial_capital)
        self.broker = SimBroker(fee_pct=fee_pct, slippage_pct=slippage_pct)

        self.risk_manager = None
        if use_risk_manager:
            self.risk_manager = RiskManager(total_capital=initial_capital)

        # Pending limit orders
        self._pending_orders: list = []

    async def run(self, candles: list[CandleData]) -> dict:
        """
        Run backtest over a list of candles.

        Args:
            candles: Chronologically ordered candle data.

        Returns:
            Dict with 'metrics', 'trades', 'equity_curve', 'signals'.
        """
        await self.strategy.on_init()

        all_signals = []

        for i, candle in enumerate(candles):
            # Check pending limit orders for fills
            self._check_pending_orders(candle)

            # Feed candle to strategy
            signal = await self.strategy.push_candle(candle)

            if signal:
                all_signals.append(signal)

                # Risk check
                if self.risk_manager:
                    result = self.risk_manager.check(signal)
                    if not result.passed:
                        logger.debug(
                            f"Backtest signal rejected: {result.reason}"
                        )
                        continue

                # Execute
                self._execute_signal(signal, candle)

            # Record equity at this candle's close
            prices = {candle.symbol: candle.close}
            # Include other symbols if multi-symbol
            for sym in self.portfolio.position_qty:
                if sym not in prices:
                    prices[sym] = candle.close  # approximation

            self.portfolio.record_step(candle.open_time, prices)

            # Update risk manager
            if self.risk_manager:
                self.risk_manager.update_position(
                    symbol=candle.symbol,
                    value=self.portfolio.get_position_value(
                        candle.symbol, candle.close
                    ),
                )

            if i % 100 == 0 and i > 0:
                logger.debug(f"Backtest progress: {i}/{len(candles)} candles")

        logger.info(
            f"Backtest complete | {len(candles)} candles | "
            f"{len(self.portfolio.trades)} trades | "
            f"final equity: ${self.portfolio.equity_curve[-1]:.2f}"
        )

        # Calculate metrics
        from backtest.metrics import calculate_metrics

        metrics = calculate_metrics(
            equity_curve=self.portfolio.equity_curve,
            trades=self.portfolio.trades,
            initial_capital=self.initial_capital,
        )

        return {
            "metrics": metrics,
            "trades": self.portfolio.trades,
            "equity_curve": self.portfolio.equity_curve,
            "signals_count": len(all_signals),
            "broker_stats": self.broker.get_stats(),
        }

    def _execute_signal(self, signal: Signal, candle) -> None:
        """Execute a signal using the simulated broker."""
        if signal.is_market_order:
            side = "buy" if signal.direction == "long" else "sell"
            # Calculate amount based on position sizing
            amount = self._calc_amount(signal)
            if amount <= 0:
                return

            fill = self.broker.execute_market(
                symbol=signal.symbol,
                side=side,
                amount=amount,
                candle=candle,
            )
            if fill:
                self.portfolio.apply_fill(fill)
                if self.risk_manager:
                    pnl = 0  # Will be realized on close
                    self.risk_manager.record_trade_result(pnl)
        else:
            # Limit order — queue for later
            order = type("SimOrder", (), {
                "symbol": signal.symbol,
                "side": "buy" if signal.direction == "long" else "sell",
                "order_type": "limit",
                "amount": self._calc_amount(signal),
                "price": signal.price,
                "filled": 0.0,
                "status": "open",
                "fill": None,
            })()
            self._pending_orders.append(order)

    def _check_pending_orders(self, candle) -> None:
        """Check if any pending limit orders would fill at this candle."""
        filled = []
        for order in self._pending_orders:
            fill = self.broker.check_limit_fill(order, candle)
            if fill:
                self.portfolio.apply_fill(fill)
                filled.append(order)
        for order in filled:
            self._pending_orders.remove(order)

    def _calc_amount(self, signal: Signal) -> float:
        """Calculate trade amount from signal's position sizing."""
        # amount_pct is fraction of capital to use
        capital_to_use = self.initial_capital * signal.amount_pct
        price = signal.price or 50000  # fallback

        amount = capital_to_use / price
        return max(amount, 0.0001)  # minimum dust amount
