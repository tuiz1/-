"""
Exchange wrapper — unified interface on top of ccxt.
Handles connection, auth, testnet/sandbox, retry logic.
"""

from typing import Optional

import ccxt
from loguru import logger

from config.settings import settings


class ExchangeError(Exception):
    """Base exception for exchange-related errors."""
    pass


class ExchangeClient:
    """
    Unified exchange client wrapping ccxt.

    Usage::

        client = ExchangeClient()
        await client.connect()
        ticker = await client.fetch_ticker("BTC/USDT")
        order = await client.create_market_buy("BTC/USDT", 0.01)
    """

    def __init__(self, exchange_id: Optional[str] = None, testnet: Optional[bool] = None):
        """
        Args:
            exchange_id: Exchange ID (e.g., "binance", "okx").
            testnet: Use sandbox/testnet. Defaults to settings value.
        """
        self.exchange_id = exchange_id or settings.exchange_id
        self.testnet = testnet if testnet is not None else settings.exchange_testnet
        self._exchange: Optional[ccxt.Exchange] = None

    async def connect(self) -> None:
        """Initialize and connect to the exchange."""
        loop = __import__("asyncio").get_event_loop()

        config = {
            "apiKey": settings.exchange_api_key,
            "secret": settings.exchange_secret_key,
            "password": settings.exchange_password or None,
            "enableRateLimit": True,
            "timeout": 30000,
        }

        # Proxy support
        if settings.http_proxy:
            config["httpProxy"] = settings.http_proxy
        if settings.https_proxy:
            config["httpsProxy"] = settings.https_proxy

        # Testnet configuration
        if self.testnet:
            if self.exchange_id == "binance":
                config["urls"] = {
                    "api": {
                        "public": "https://testnet.binance.vision/api/v3",
                        "private": "https://testnet.binance.vision/api/v3",
                    }
                }
            elif self.exchange_id == "okx":
                config["hostname"] = "okx-demo.com"
            elif self.exchange_id == "bybit":
                config["test"] = True

        exchange_class = getattr(ccxt, self.exchange_id, None)
        if exchange_class is None:
            raise ExchangeError(f"Exchange '{self.exchange_id}' not found in ccxt")

        self._exchange = await loop.run_in_executor(
            None, lambda: exchange_class(config)
        )

        # Load markets
        try:
            await loop.run_in_executor(None, self._exchange.load_markets)
        except Exception as e:
            raise ExchangeError(f"Failed to load markets from {self.exchange_id}: {e}")

        logger.info(
            f"Exchange connected | {self.exchange_id} "
            f"testnet={self.testnet} "
            f"markets={len(self._exchange.markets)}"
        )

    @property
    def is_connected(self) -> bool:
        return self._exchange is not None and self._exchange.markets is not None

    # ================================================================
    # Market Data
    # ================================================================

    async def fetch_ticker(self, symbol: str) -> dict:
        """Fetch current ticker for a symbol."""
        loop = __import__("asyncio").get_event_loop()
        return await loop.run_in_executor(
            None, self._exchange.fetch_ticker, symbol
        )

    async def fetch_balance(self) -> dict:
        """Fetch account balance."""
        loop = __import__("asyncio").get_event_loop()
        return await loop.run_in_executor(
            None, self._exchange.fetch_balance
        )

    # ================================================================
    # Order Execution
    # ================================================================

    async def create_market_order(
        self,
        symbol: str,
        side: str,
        amount: float,
        params: Optional[dict] = None,
    ) -> dict:
        """
        Place a market order.

        Args:
            symbol: Trading pair (e.g., "BTC/USDT").
            side: "buy" or "sell".
            amount: Amount in base currency.
            params: Extra exchange-specific parameters.

        Returns:
            Order dict from exchange.
        """
        self._ensure_connected()
        loop = __import__("asyncio").get_event_loop()

        logger.info(f"MARKET {side.upper()} {symbol} amount={amount}")
        try:
            order = await loop.run_in_executor(
                None,
                lambda: self._exchange.create_order(
                    symbol, "market", side, amount, None, params or {}
                ),
            )
            logger.info(f"Order filled | id={order.get('id')} | {side} {symbol}")
            return order
        except Exception as e:
            logger.error(f"Market order failed: {e}")
            raise ExchangeError(f"Failed to place market {side} on {symbol}: {e}")

    async def create_limit_order(
        self,
        symbol: str,
        side: str,
        amount: float,
        price: float,
        params: Optional[dict] = None,
    ) -> dict:
        """Place a limit order."""
        self._ensure_connected()
        loop = __import__("asyncio").get_event_loop()

        logger.info(f"LIMIT {side.upper()} {symbol} amount={amount} price={price}")
        try:
            order = await loop.run_in_executor(
                None,
                lambda: self._exchange.create_order(
                    symbol, "limit", side, amount, price, params or {}
                ),
            )
            logger.info(f"Limit order placed | id={order.get('id')}")
            return order
        except Exception as e:
            logger.error(f"Limit order failed: {e}")
            raise ExchangeError(f"Failed to place limit {side} on {symbol}: {e}")

    async def cancel_order(self, order_id: str, symbol: str) -> dict:
        """Cancel an open order."""
        self._ensure_connected()
        loop = __import__("asyncio").get_event_loop()

        logger.info(f"Cancel order {order_id} {symbol}")
        try:
            return await loop.run_in_executor(
                None,
                lambda: self._exchange.cancel_order(order_id, symbol),
            )
        except Exception as e:
            logger.error(f"Cancel order failed: {e}")
            raise ExchangeError(f"Failed to cancel order {order_id}: {e}")

    async def fetch_open_orders(self, symbol: Optional[str] = None) -> list[dict]:
        """Fetch all open orders."""
        self._ensure_connected()
        loop = __import__("asyncio").get_event_loop()
        return await loop.run_in_executor(
            None,
            lambda: self._exchange.fetch_open_orders(symbol),
        )

    async def fetch_order(self, order_id: str, symbol: str) -> dict:
        """Fetch a specific order by ID."""
        self._ensure_connected()
        loop = __import__("asyncio").get_event_loop()
        return await loop.run_in_executor(
            None,
            lambda: self._exchange.fetch_order(order_id, symbol),
        )

    # ================================================================
    # Internal
    # ================================================================

    def _ensure_connected(self) -> None:
        if not self.is_connected:
            raise ExchangeError("Not connected. Call connect() first.")

    async def close(self) -> None:
        """Clean up exchange connection."""
        if self._exchange:
            logger.info("Exchange connection closed")
            self._exchange = None


# ================================================================
# Mock Execution (for dry run / paper trading)
# ================================================================

class MockExchangeClient(ExchangeClient):
    """
    Mock exchange that simulates order execution without real API calls.
    Used for dry-run and paper trading modes.
    """

    def __init__(self):
        # Don't call super().__init__() — we want mock behavior
        self.exchange_id = "mock"
        self.testnet = True
        self._exchange = None
        self._order_counter = 0
        self._balances: dict[str, float] = {"USDT": 10000.0}
        self._prices: dict[str, float] = {}
        self._open_orders: list[dict] = []

    async def connect(self) -> None:
        logger.info("Mock exchange ready (no real API calls)")

    @property
    def is_connected(self) -> bool:
        return True

    def set_price(self, symbol: str, price: float) -> None:
        """Set the mock price for a symbol."""
        self._prices[symbol] = price

    async def create_market_order(
        self, symbol: str, side: str, amount: float, params=None
    ) -> dict:
        price = self._prices.get(symbol, 50000.0)
        base, quote = symbol.split("/") if "/" in symbol else ("", "USDT")

        self._order_counter += 1
        order_id = f"mock_{self._order_counter}"

        if side == "buy":
            cost = amount * price
            self._balances[quote] = self._balances.get(quote, 0) - cost
            self._balances[base] = self._balances.get(base, 0) + amount * 0.999  # fee
        else:
            self._balances[quote] = self._balances.get(quote, 0) + amount * price * 0.999
            self._balances[base] = self._balances.get(base, 0) - amount

        fee = amount * price * 0.001
        order = {
            "id": order_id,
            "symbol": symbol,
            "side": side,
            "type": "market",
            "price": price,
            "amount": amount,
            "cost": amount * price,
            "fee": {"cost": fee, "currency": quote},
            "status": "closed",
            "filled": amount,
        }

        logger.info(
            f"MOCK {side.upper()} {symbol} "
            f"amt={amount} @{price:.2f} cost={amount*price:.2f}"
        )
        return order

    async def create_limit_order(
        self, symbol: str, side: str, amount: float, price: float, params=None
    ) -> dict:
        self._order_counter += 1
        order_id = f"mock_{self._order_counter}"
        order = {
            "id": order_id,
            "symbol": symbol,
            "side": side,
            "type": "limit",
            "price": price,
            "amount": amount,
            "status": "open",
            "filled": 0.0,
        }
        self._open_orders.append(order)
        logger.info(f"MOCK LIMIT {side.upper()} {symbol} amt={amount} @{price:.2f}")
        return order

    async def cancel_order(self, order_id: str, symbol: str) -> dict:
        self._open_orders = [o for o in self._open_orders if o["id"] != order_id]
        return {"id": order_id, "status": "canceled"}

    async def fetch_balance(self) -> dict:
        total = {}
        for currency, amount in self._balances.items():
            total[currency] = {"free": amount, "used": 0, "total": amount}
        return {"info": {}, "free": dict(self._balances), "total": dict(self._balances)}

    async def fetch_ticker(self, symbol: str) -> dict:
        price = self._prices.get(symbol, 50000.0)
        return {
            "symbol": symbol,
            "last": price,
            "bid": price * 0.999,
            "ask": price * 1.001,
        }

    async def close(self) -> None:
        logger.info("Mock exchange closed")

    def _ensure_connected(self) -> None:
        pass
