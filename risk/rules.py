"""
Risk rules — individual checks applied to every signal before execution.

Each rule is a function that takes (signal, context) and returns
(RiskResult) indicating pass/fail and a reason.
"""

from dataclasses import dataclass, field
from typing import Optional
from datetime import datetime, timezone, timedelta
from collections import defaultdict

from strategy.signal import Signal


@dataclass
class RiskResult:
    """Result of a risk check."""
    passed: bool
    rule_name: str
    reason: str = ""
    severity: str = "error"  # "warn" | "error"


@dataclass
class RiskContext:
    """
    Mutable context passed to risk rules.
    Contains current state needed for risk evaluation.
    """
    # Capital
    total_capital: float = 10000.0
    available_cash: float = 10000.0

    # Positions
    total_position_value: float = 0.0
    positions: dict[str, float] = field(default_factory=dict)  # symbol -> value

    # Performance tracking
    daily_pnl: float = 0.0
    daily_trades: int = 0
    consecutive_losses: int = 0
    total_trades_today: int = 0

    # Open orders count
    open_orders: int = 0

    @property
    def total_exposure_pct(self) -> float:
        """Total position value as fraction of capital."""
        if self.total_capital <= 0:
            return 1.0
        return self.total_position_value / self.total_capital

    @property
    def position_pct(self) -> dict[str, float]:
        """Per-symbol position as fraction of capital."""
        if self.total_capital <= 0:
            return {}
        return {sym: val / self.total_capital for sym, val in self.positions.items()}


# ============================================================
# Rule Definitions
# ============================================================

def check_max_position_size(
    signal: Signal,
    ctx: RiskContext,
    max_pct: float = 0.20,
) -> RiskResult:
    """
    Ensure a single order doesn't exceed max position size.
    For a new long, checks: (current + new) / capital <= max_pct.
    """
    new_value = ctx.total_capital * signal.amount_pct
    current_value = ctx.positions.get(signal.symbol, 0)

    if signal.direction == "close":
        # Allow close only if there's an existing position
        if current_value <= 0:
            return RiskResult(
                passed=False,
                rule_name="max_position_size",
                reason=f"No open position in {signal.symbol} to close",
            )
        return RiskResult(passed=True, rule_name="max_position_size")

    total_after = current_value + new_value
    pct_after = total_after / ctx.total_capital if ctx.total_capital > 0 else 1.0

    if pct_after > max_pct:
        return RiskResult(
            passed=False,
            rule_name="max_position_size",
            reason=(
                f"Position {signal.symbol} would be {pct_after:.1%} "
                f"(max {max_pct:.0%})"
            ),
        )

    return RiskResult(passed=True, rule_name="max_position_size")


def check_daily_loss_limit(
    signal: Signal,
    ctx: RiskContext,
    max_loss_pct: float = 0.05,
) -> RiskResult:
    """
    Stop trading if daily loss exceeds limit.
    """
    if ctx.total_capital <= 0:
        return RiskResult(passed=False, rule_name="daily_loss_limit", reason="No capital")

    loss_pct = abs(ctx.daily_pnl) / ctx.total_capital

    if ctx.daily_pnl < 0 and loss_pct > max_loss_pct:
        return RiskResult(
            passed=False,
            rule_name="daily_loss_limit",
            reason=(
                f"Daily loss {loss_pct:.1%} exceeds limit {max_loss_pct:.0%} "
                f"(${abs(ctx.daily_pnl):.2f})"
            ),
        )

    return RiskResult(passed=True, rule_name="daily_loss_limit")


def check_consecutive_losses(
    signal: Signal,
    ctx: RiskContext,
    max_losses: int = 5,
) -> RiskResult:
    """
    Circuit breaker: pause trading after N consecutive losses.
    """
    if ctx.consecutive_losses >= max_losses:
        return RiskResult(
            passed=False,
            rule_name="consecutive_losses",
            reason=f"{ctx.consecutive_losses} consecutive losses (limit: {max_losses})",
        )
    return RiskResult(passed=True, rule_name="consecutive_losses")


def check_min_confidence(
    signal: Signal,
    ctx: RiskContext,
    min_confidence: float = 0.60,
) -> RiskResult:
    """Reject signals with low confidence."""
    if signal.confidence < min_confidence:
        return RiskResult(
            passed=False,
            rule_name="min_confidence",
            reason=f"Confidence {signal.confidence:.0%} < min {min_confidence:.0%}",
        )
    return RiskResult(passed=True, rule_name="min_confidence")


def check_concentration(
    signal: Signal,
    ctx: RiskContext,
    max_concentration: float = 0.50,
) -> RiskResult:
    """
    Prevent too much capital concentrated in one symbol.
    """
    if signal.direction == "close":
        return RiskResult(passed=True, rule_name="concentration")

    pcts = ctx.position_pct
    current_pct = pcts.get(signal.symbol, 0)

    # After this trade, what % would be in this symbol?
    after_pct = current_pct + signal.amount_pct

    if after_pct > max_concentration:
        return RiskResult(
            passed=False,
            rule_name="concentration",
            reason=(
                f"{signal.symbol} concentration would be {after_pct:.1%} "
                f"(max {max_concentration:.0%})"
            ),
        )

    return RiskResult(passed=True, rule_name="concentration")


def check_max_open_orders(
    signal: Signal,
    ctx: RiskContext,
    max_orders: int = 10,
) -> RiskResult:
    """Limit concurrent open orders."""
    if ctx.open_orders >= max_orders:
        return RiskResult(
            passed=False,
            rule_name="max_open_orders",
            reason=f"{ctx.open_orders} open orders (max {max_orders})",
        )
    return RiskResult(passed=True, rule_name="max_open_orders")


def check_signal_expiry(
    signal: Signal,
    ctx: RiskContext,
) -> RiskResult:
    """Reject expired signals."""
    if signal.is_expired:
        return RiskResult(
            passed=False,
            rule_name="signal_expiry",
            reason=f"Signal expired (created {signal.created_at.isoformat()})",
        )
    return RiskResult(passed=True, rule_name="signal_expiry")


# ============================================================
# Rule registry — all rules that should be checked
# ============================================================

DEFAULT_RULES = [
    (check_signal_expiry, {}),
    (check_min_confidence, {"min_confidence": 0.60}),
    (check_max_position_size, {"max_pct": 0.20}),
    (check_concentration, {"max_concentration": 0.50}),
    (check_daily_loss_limit, {"max_loss_pct": 0.05}),
    (check_consecutive_losses, {"max_losses": 5}),
    (check_max_open_orders, {"max_orders": 10}),
]
