"""
Position Tracker — tracks current positions and PnL.
"""

from typing import Optional
from dataclasses import dataclass, field

from loguru import logger

from data import store


@dataclass
class PositionInfo:
    """In-memory position data."""
    symbol: str
    quantity: float = 0.0
    avg_entry_price: float = 0.0
    current_price: float = 0.0

    @property
    def market_value(self) -> float:
        return abs(self.quantity) * self.current_price

    @property
    def cost_basis(self) -> float:
        return abs(self.quantity) * self.avg_entry_price

    @property
    def unrealized_pnl(self) -> float:
        if self.quantity > 0:  # Long
            return self.quantity * (self.current_price - self.avg_entry_price)
        elif self.quantity < 0:  # Short
            return abs(self.quantity) * (self.avg_entry_price - self.current_price)
        return 0.0

    @property
    def unrealized_pnl_pct(self) -> float:
        if self.cost_basis == 0:
            return 0.0
        return self.unrealized_pnl / self.cost_basis


class PositionTracker:
    """
    Tracks current positions across symbols.

    Usage::

        tracker = PositionTracker()
        await tracker.update_from_fill(symbol="BTC/USDT", side="buy",
                                        amount=0.1, price=50000.0)
        pnl = tracker.get_unrealized_pnl("BTC/USDT")
    """

    def __init__(self):
        self._positions: dict[str, PositionInfo] = {}
        self._realized_pnl: float = 0.0
        self._total_fees: float = 0.0

    def update_price(self, symbol: str, price: float) -> None:
        """Update the mark price for a symbol."""
        if symbol in self._positions:
            self._positions[symbol].current_price = price

    async def update_from_fill(
        self,
        symbol: str,
        side: str,
        amount: float,
        price: float,
        fee: float = 0.0,
    ) -> None:
        """
        Update position after a trade fill.

        Args:
            symbol: Trading pair.
            side: "buy" or "sell".
            amount: Filled amount in base currency.
            price: Fill price.
            fee: Trading fee paid.
        """
        pos = self._positions.setdefault(symbol, PositionInfo(symbol=symbol))
        pos.current_price = price
        self._total_fees += fee

        if side == "buy":
            # Calculate new average entry price
            old_cost = abs(pos.quantity) * pos.avg_entry_price
            new_cost = amount * price
            total_qty = pos.quantity + amount + fee  # fee in base currency

            if total_qty > 0:
                pos.avg_entry_price = (old_cost + new_cost) / total_qty
            pos.quantity = total_qty

        elif side == "sell":
            if pos.quantity > 0:
                # Closing or reducing a long position
                close_amount = min(amount, pos.quantity)
                realized = close_amount * (price - pos.avg_entry_price)
                self._realized_pnl += realized - fee

                pos.quantity -= amount

                if pos.quantity <= 0:
                    pos.quantity = 0
                    pos.avg_entry_price = 0
                    logger.info(
                        f"Position {symbol} closed | realized PnL: ${realized:.2f}"
                    )
                else:
                    logger.info(
                        f"Position {symbol} reduced | qty={pos.quantity:.6f} "
                        f"realized PnL: ${realized:.2f}"
                    )
            else:
                # Opening a short
                logger.warning(f"Short selling not fully supported yet: {symbol}")

        # Sync to database
        await store.upsert_position(symbol, {
            "quantity": pos.quantity,
            "avg_price": pos.avg_entry_price,
            "current_price": pos.current_price,
            "unrealized_pnl": pos.unrealized_pnl,
            "realized_pnl": self._realized_pnl,
        })

    def get_position(self, symbol: str) -> Optional[PositionInfo]:
        """Get position for a symbol, or None."""
        return self._positions.get(symbol)

    def get_all_positions(self) -> dict[str, PositionInfo]:
        """Get all non-zero positions."""
        return {
            sym: pos for sym, pos in self._positions.items()
            if abs(pos.quantity) > 1e-10
        }

    def get_total_unrealized_pnl(self) -> float:
        """Sum of unrealized PnL across all positions."""
        return sum(p.unrealized_pnl for p in self._positions.values())

    @property
    def realized_pnl(self) -> float:
        return self._realized_pnl

    @property
    def total_pnl(self) -> float:
        """Total PnL = realized + unrealized."""
        return self._realized_pnl + self.get_total_unrealized_pnl()

    @property
    def total_fees(self) -> float:
        return self._total_fees

    def get_total_position_value(self) -> float:
        """Total market value of all positions."""
        return sum(p.market_value for p in self._positions.values())

    def get_summary(self) -> dict:
        """Return a summary of all positions for display."""
        positions = {}
        for sym, pos in self._positions.items():
            if abs(pos.quantity) > 1e-10:
                positions[sym] = {
                    "quantity": pos.quantity,
                    "avg_price": pos.avg_entry_price,
                    "current_price": pos.current_price,
                    "market_value": pos.market_value,
                    "unrealized_pnl": pos.unrealized_pnl,
                    "unrealized_pnl_pct": pos.unrealized_pnl_pct,
                }

        return {
            "positions": positions,
            "realized_pnl": self._realized_pnl,
            "unrealized_pnl": self.get_total_unrealized_pnl(),
            "total_pnl": self.total_pnl,
            "total_fees": self._total_fees,
        }
