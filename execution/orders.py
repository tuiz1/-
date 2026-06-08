"""
Order Manager — tracks orders, handles fills, bridges strategy->exchange.
"""

from typing import Optional

from loguru import logger

from config.settings import settings
from execution.exchange import ExchangeClient, MockExchangeClient
from strategy.signal import Signal
from data import store


class OrderManager:
    """
    Manages the order lifecycle: signal → order → fill → record.

    Usage::

        om = OrderManager(exchange_client)
        order = await om.execute_signal(signal)
    """

    def __init__(self, exchange: ExchangeClient):
        self._exchange = exchange
        self._simulate = isinstance(exchange, MockExchangeClient)

    async def execute_signal(self, signal: Signal) -> Optional[dict]:
        """
        Execute a trading signal as an order.

        Args:
            signal: The trading signal to execute.

        Returns:
            Order dict from exchange, or None if execution failed.
        """
        if signal.is_expired:
            logger.warning(f"Signal expired, not executing: {signal}")
            return None

        # Determine order type and side
        order_type = "market" if signal.is_market_order else "limit"
        side = _direction_to_side(signal.direction)

        if side is None:
            logger.warning(f"Unknown direction: {signal.direction}")
            return None

        try:
            # Place order
            if signal.is_market_order:
                order = await self._exchange.create_market_order(
                    symbol=signal.symbol,
                    side=side,
                    amount=self._calculate_amount(signal),
                )
            else:
                order = await self._exchange.create_limit_order(
                    symbol=signal.symbol,
                    side=side,
                    amount=self._calculate_amount(signal),
                    price=signal.price,
                )

            # Record in database
            await store.save_order({
                "exchange_id": str(order.get("id", "")),
                "symbol": signal.symbol,
                "side": side,
                "order_type": order_type,
                "price": signal.price,
                "amount": signal.amount_pct,
                "filled": order.get("filled", 0),
                "cost": order.get("cost", 0),
                "fee": order.get("fee", {}).get("cost", 0) if isinstance(order.get("fee"), dict) else 0,
                "status": "filled" if order.get("status") == "closed" else "open",
                "strategy": signal.strategy,
                "mode": "auto",
            })

            logger.info(
                f"Order executed | {signal.strategy} {side} {signal.symbol} "
                f"id={order.get('id')}"
            )

            return order

        except Exception as e:
            logger.error(f"Order execution failed: {e}")

            # Log failed order
            await store.save_order({
                "symbol": signal.symbol,
                "side": side,
                "order_type": order_type,
                "price": signal.price,
                "amount": signal.amount_pct,
                "status": "rejected",
                "strategy": signal.strategy,
            })

            return None

    def _calculate_amount(self, signal: Signal) -> float:
        """Calculate order amount from signal's amount_pct."""
        return max(signal.amount_pct, 0.001)  # Minimum amount


def _direction_to_side(direction: str) -> Optional[str]:
    """Convert signal direction to exchange side."""
    mapping = {
        "long": "buy",
        "short": "sell",
        "close": "sell",  # Close long = sell
    }
    return mapping.get(direction)
