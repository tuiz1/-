"""
Strategy registry — maps strategy names to classes for
CLI-driven instantiation.
"""

from typing import Type, Optional

from strategy.base import BaseStrategy


_registry: dict[str, Type[BaseStrategy]] = {}


def register(name: str):
    """Decorator to register a strategy class.

    Usage::

        @register("ma_cross")
        class MACrossStrategy(BaseStrategy):
            ...
    """
    def decorator(cls: Type[BaseStrategy]):
        _registry[name] = cls
        cls.name = name
        return cls
    return decorator


def get_strategy(name: str) -> Optional[Type[BaseStrategy]]:
    """Look up a strategy class by name."""
    return _registry.get(name)


def list_strategies() -> list[str]:
    """Return names of all registered strategies."""
    return list(_registry.keys())


def create_strategy(name: str, symbols: list[str], **params) -> BaseStrategy:
    """
    Create a strategy instance by name.

    Args:
        name: Strategy name (e.g., "ma_cross").
        symbols: List of trading pairs.
        **params: Override default strategy params.

    Returns:
        A BaseStrategy instance.

    Raises:
        ValueError: If strategy name is not found.
    """
    cls = get_strategy(name)
    if cls is None:
        available = ", ".join(list_strategies()) or "(none registered)"
        raise ValueError(
            f"Strategy '{name}' not found. Available: {available}"
        )
    return cls(symbols=symbols, **params)
