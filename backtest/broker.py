"""
Simulated broker for backtesting.
Models slippage, fees, and partial fills.
"""

from dataclasses import dataclass, field
from typing import Optional
from loguru import logger


@dataclass
class SimFill:
    """A simulated trade fill."""
    symbol: str
    side: str           # "buy" | "sell"
    amount: float       # Filled amount in base currency
    price: float        # Execution price (after slippage)
    fee: float          # Fee in quote currency
    cost: float         # Total cost (amount * price + fee)
    slippage_pct: float # How much slippage was applied
    timestamp: object   # Candle timestamp


@dataclass
class SimOrder:
    """A simulated order (market or limit)."""
    symbol: str
    side: str
    order_type: str     # "market" | "limit"
    amount: float
    price: Optional[float] = None  # Limit price (None for market)
    filled: float = 0.0
    status: str = "open"           # open | filled | canceled
    fill: Optional[SimFill] = None


class SimBroker:
    """
    Simulated broker with configurable slippage and fees.

    Usage::

        broker = SimBroker(fee_pct=0.001, slippage_pct=0.0005)
        fill = broker.execute_market("BTC/USDT", "buy", 0.1, candle)
    """

    def __init__(
        self,
        fee_pct: float = 0.001,         # 0.1% default
        slippage_pct: float = 0.0005,   # 0.05% default
    ):
        self.fee_pct = fee_pct
        self.slippage_pct = slippage_pct
        self.total_fees = 0.0
        self.total_slippage_cost = 0.0
        self.trade_count = 0

    def execute_market(
        self,
        symbol: str,
        side: str,
        amount: float,
        candle,  # CandleData — the current candle
    ) -> Optional[SimFill]:
        """
        Execute a market order at the current candle price with slippage.

        Buy: fills at ask (close * (1 + slippage))
        Sell: fills at bid (close * (1 - slippage))
        """
        if amount <= 0:
            return None

        if side == "buy":
            exec_price = candle.close * (1 + self.slippage_pct)
        else:
            exec_price = candle.close * (1 - self.slippage_pct)

        cost = amount * exec_price
        fee = cost * self.fee_pct
        slippage_cost = amount * abs(exec_price - candle.close)

        fill = SimFill(
            symbol=symbol,
            side=side,
            amount=amount,
            price=exec_price,
            fee=fee,
            cost=cost + fee,
            slippage_pct=self.slippage_pct,
            timestamp=candle.open_time,
        )

        self.total_fees += fee
        self.total_slippage_cost += slippage_cost
        self.trade_count += 1

        return fill

    def check_limit_fill(
        self,
        order: SimOrder,
        candle,  # CandleData
    ) -> Optional[SimFill]:
        """
        Check if a limit order would fill during this candle.
        A buy limit fills if low <= limit_price.
        A sell limit fills if high >= limit_price.
        """
        if order.order_type != "limit" or order.price is None:
            return None

        if order.side == "buy" and candle.low <= order.price:
            exec_price = order.price
        elif order.side == "sell" and candle.high >= order.price:
            exec_price = order.price
        else:
            return None

        cost = order.amount * exec_price
        fee = cost * self.fee_pct

        fill = SimFill(
            symbol=order.symbol,
            side=order.side,
            amount=order.amount,
            price=exec_price,
            fee=fee,
            cost=cost + fee,
            slippage_pct=0.0,  # Limit orders have no slippage
            timestamp=candle.open_time,
        )

        order.filled = order.amount
        order.status = "filled"
        order.fill = fill

        self.total_fees += fee
        self.trade_count += 1

        return fill

    def get_stats(self) -> dict:
        return {
            "total_fees": self.total_fees,
            "total_slippage_cost": self.total_slippage_cost,
            "trade_count": self.trade_count,
        }
