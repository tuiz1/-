"""
Risk Manager — enforces all risk rules before any trade execution.
This layer is MANDATORY and cannot be bypassed, regardless of trading mode.
"""

from typing import Optional
from collections import defaultdict

from loguru import logger

from strategy.signal import Signal
from risk.rules import (
    RiskContext,
    RiskResult,
    DEFAULT_RULES,
)


class RiskManager:
    """
    Central risk enforcement.

    Usage::

        rm = RiskManager(total_capital=10000.0)
        result = rm.check(signal)
        if result.passed:
            # execute signal
        else:
            logger.warning(f"Signal rejected: {result.reason}")
    """

    def __init__(
        self,
        total_capital: float = 10000.0,
        rules: Optional[list] = None,
        **rule_overrides,
    ):
        """
        Args:
            total_capital: Initial capital in quote currency.
            rules: Custom rules list; if None, uses DEFAULT_RULES.
            **rule_overrides: Override rule parameters.
                e.g., max_pct=0.30, min_confidence=0.70
        """
        self._ctx = RiskContext(
            total_capital=total_capital,
            available_cash=total_capital,
        )

        # Build rules from default or custom, applying overrides
        base_rules = rules or DEFAULT_RULES
        self._rules = []
        for rule_fn, params in base_rules:
            merged = {**params, **rule_overrides}
            self._rules.append((rule_fn, merged))

        # Track rejections for debugging
        self.rejection_count: dict[str, int] = defaultdict(int)

        logger.info(
            f"RiskManager initialized | capital={total_capital} | "
            f"rules={[r[0].__name__ for r in self._rules]}"
        )

    @property
    def context(self) -> RiskContext:
        """Access the mutable risk context."""
        return self._ctx

    def check(self, signal: Signal) -> RiskResult:
        """
        Run all risk rules against a signal.
        Returns immediately on first failure.

        Args:
            signal: The signal to validate.

        Returns:
            RiskResult indicating pass/fail.
        """
        for rule_fn, params in self._rules:
            result = rule_fn(signal, self._ctx, **params)
            if not result.passed:
                self.rejection_count[result.rule_name] += 1
                logger.warning(
                    f"[RISK REJECT] {signal.strategy} {signal.symbol} "
                    f"{signal.direction} | {result.reason}"
                )
                return result

        logger.debug(
            f"[RISK PASS] {signal.strategy} {signal.symbol} {signal.direction}"
        )
        return RiskResult(passed=True, rule_name="all", reason="All checks passed")

    def update_position(
        self,
        symbol: str,
        value: float,
        quantity: float = 0,
    ) -> None:
        """Update tracked position for a symbol."""
        self._ctx.positions[symbol] = value
        self._ctx.total_position_value = sum(self._ctx.positions.values())

    def update_daily_pnl(self, delta: float) -> None:
        """Add a trade's PnL to daily total."""
        self._ctx.daily_pnl += delta
        self._ctx.total_trades_today += 1

    def record_trade_result(self, pnl: float) -> None:
        """
        Record a completed trade result.
        Updates daily PnL and consecutive loss counter.
        """
        self._ctx.daily_pnl += pnl
        self._ctx.daily_trades += 1
        self._ctx.total_trades_today += 1

        if pnl <= 0:
            self._ctx.consecutive_losses += 1
        else:
            self._ctx.consecutive_losses = 0

        # Update capital
        self._ctx.total_capital += pnl
        self._ctx.available_cash += pnl

    def set_capital(self, capital: float) -> None:
        """Update total capital (e.g., after funding or withdrawal)."""
        self._ctx.total_capital = capital

    def get_summary(self) -> dict:
        """Return a summary of risk state for monitoring."""
        ctx = self._ctx
        return {
            "total_capital": ctx.total_capital,
            "available_cash": ctx.available_cash,
            "total_exposure_pct": ctx.total_exposure_pct,
            "daily_pnl": ctx.daily_pnl,
            "daily_loss_pct": (
                abs(ctx.daily_pnl) / ctx.total_capital
                if ctx.total_capital > 0 and ctx.daily_pnl < 0
                else 0
            ),
            "consecutive_losses": ctx.consecutive_losses,
            "open_orders": ctx.open_orders,
            "positions": dict(ctx.positions),
            "rejections": dict(self.rejection_count),
        }
