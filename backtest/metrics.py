"""
Performance metrics calculator for backtest results.
"""

import math
from typing import Optional


def calculate_metrics(
    equity_curve: list[float],
    trades: list[dict],
    initial_capital: float,
    risk_free_rate: float = 0.0,
) -> dict:
    """
    Calculate comprehensive performance metrics.

    Args:
        equity_curve: Portfolio value at each time step.
        trades: List of trade dicts with 'pnl', 'pnl_pct', 'symbol', etc.
        initial_capital: Starting capital.
        risk_free_rate: Annual risk-free rate for Sharpe ratio.

    Returns:
        Dict of metrics.
    """
    if not equity_curve or len(equity_curve) < 2:
        return _empty_metrics()

    total_return = (equity_curve[-1] - initial_capital) / initial_capital

    # Daily returns from equity curve
    returns = []
    for i in range(1, len(equity_curve)):
        if equity_curve[i - 1] > 0:
            ret = (equity_curve[i] - equity_curve[i - 1]) / equity_curve[i - 1]
            returns.append(ret)

    # --- Basic metrics ---
    final_equity = equity_curve[-1]
    total_pnl = final_equity - initial_capital
    total_return_pct = total_return * 100

    # --- Max drawdown ---
    max_dd, max_dd_pct = _calc_max_drawdown(equity_curve)

    # --- Sharpe ratio (annualized) ---
    sharpe = _calc_sharpe(returns, risk_free_rate)

    # --- Sortino ratio ---
    sortino = _calc_sortino(returns, risk_free_rate)

    # --- Calmar ratio ---
    calmar = abs(total_return / max_dd_pct) if max_dd_pct > 0 else 0

    # --- Trade metrics ---
    winning_trades = [t for t in trades if t.get("pnl", 0) > 0]
    losing_trades = [t for t in trades if t.get("pnl", 0) <= 0]

    win_rate = len(winning_trades) / len(trades) if trades else 0
    avg_win = (
        sum(t["pnl"] for t in winning_trades) / len(winning_trades)
        if winning_trades
        else 0
    )
    avg_loss = (
        sum(t["pnl"] for t in losing_trades) / len(losing_trades)
        if losing_trades
        else 0
    )
    profit_factor = (
        abs(sum(t["pnl"] for t in winning_trades) / sum(t["pnl"] for t in losing_trades))
        if losing_trades and sum(t["pnl"] for t in losing_trades) != 0
        else float("inf") if winning_trades else 0
    )

    # --- Consecutive streaks ---
    max_consecutive_wins = _max_streak(trades, "win")
    max_consecutive_losses = _max_streak(trades, "loss")

    # --- Annualized return ---
    # Assume each step is 1 day for simplicity; can be parameterized
    n_periods = len(equity_curve)
    annualized_return = (1 + total_return) ** (365 / max(n_periods, 1)) - 1

    return {
        "initial_capital": initial_capital,
        "final_equity": round(final_equity, 2),
        "total_pnl": round(total_pnl, 2),
        "total_return_pct": round(total_return_pct, 2),
        "annualized_return_pct": round(annualized_return * 100, 2),
        "max_drawdown_pct": round(max_dd_pct * 100, 2),
        "max_drawdown_amount": round(max_dd, 2),
        "sharpe_ratio": round(sharpe, 3),
        "sortino_ratio": round(sortino, 3),
        "calmar_ratio": round(calmar, 3),
        "total_trades": len(trades),
        "winning_trades": len(winning_trades),
        "losing_trades": len(losing_trades),
        "win_rate_pct": round(win_rate * 100, 1),
        "avg_win": round(avg_win, 2),
        "avg_loss": round(avg_loss, 2),
        "profit_factor": round(profit_factor, 2) if profit_factor != float("inf") else "inf",
        "max_consecutive_wins": max_consecutive_wins,
        "max_consecutive_losses": max_consecutive_losses,
        "expectancy": round(win_rate * avg_win + (1 - win_rate) * avg_loss, 2),
        "total_fees": round(sum(t.get("fee", 0) for t in trades), 2),
    }


def _calc_max_drawdown(equity: list[float]) -> tuple[float, float]:
    """Calculate max drawdown in absolute and percentage terms."""
    peak = equity[0]
    max_dd = 0.0
    max_dd_pct = 0.0

    for value in equity:
        if value > peak:
            peak = value
        dd = peak - value
        dd_pct = dd / peak if peak > 0 else 0
        if dd > max_dd:
            max_dd = dd
        if dd_pct > max_dd_pct:
            max_dd_pct = dd_pct

    return max_dd, max_dd_pct


def _calc_sharpe(returns: list[float], risk_free: float = 0.0) -> float:
    """Annualized Sharpe ratio."""
    if not returns:
        return 0.0
    avg_ret = sum(returns) / len(returns)
    excess = avg_ret - risk_free / 365  # Daily risk-free
    std = _stddev(returns)
    if std == 0:
        return 0.0
    return (excess / std) * math.sqrt(365)


def _calc_sortino(returns: list[float], risk_free: float = 0.0) -> float:
    """Annualized Sortino ratio (only penalizes downside volatility)."""
    if not returns:
        return 0.0
    avg_ret = sum(returns) / len(returns)
    excess = avg_ret - risk_free / 365
    downside = [r for r in returns if r < 0]
    if not downside:
        return float("inf") if excess > 0 else 0.0
    down_std = _stddev(downside)
    if down_std == 0:
        return 0.0
    return (excess / down_std) * math.sqrt(365)


def _stddev(values: list[float]) -> float:
    """Sample standard deviation."""
    if len(values) < 2:
        return 0.0
    mean = sum(values) / len(values)
    variance = sum((v - mean) ** 2 for v in values) / (len(values) - 1)
    return math.sqrt(variance)


def _max_streak(trades: list[dict], streak_type: str) -> int:
    """Calculate max consecutive wins or losses."""
    max_streak = 0
    current = 0
    for t in trades:
        is_win = t.get("pnl", 0) > 0
        if (streak_type == "win" and is_win) or (streak_type == "loss" and not is_win):
            current += 1
            max_streak = max(max_streak, current)
        else:
            current = 0
    return max_streak


def _empty_metrics() -> dict:
    return {
        "initial_capital": 0,
        "final_equity": 0,
        "total_pnl": 0,
        "total_return_pct": 0,
        "annualized_return_pct": 0,
        "max_drawdown_pct": 0,
        "max_drawdown_amount": 0,
        "sharpe_ratio": 0,
        "sortino_ratio": 0,
        "calmar_ratio": 0,
        "total_trades": 0,
        "winning_trades": 0,
        "losing_trades": 0,
        "win_rate_pct": 0,
        "avg_win": 0,
        "avg_loss": 0,
        "profit_factor": 0,
        "max_consecutive_wins": 0,
        "max_consecutive_losses": 0,
        "expectancy": 0,
        "total_fees": 0,
    }
