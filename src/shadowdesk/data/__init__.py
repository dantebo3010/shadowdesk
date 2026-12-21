"""Read-only market data adapters."""

from shadowdesk.data.base import (
    ADAPTERS,
    FORBIDDEN_METHOD,
    MarketData,
    ReadOnlyViolation,
    assert_read_only,
    forbidden_methods,
    register_adapter,
)
from shadowdesk.data.crypto import CcxtMarketData
from shadowdesk.data.kite import KiteMarketData
from shadowdesk.data.local import LocalBars, load_bars

__all__ = [
    "ADAPTERS",
    "FORBIDDEN_METHOD",
    "CcxtMarketData",
    "KiteMarketData",
    "LocalBars",
    "MarketData",
    "ReadOnlyViolation",
    "assert_read_only",
    "forbidden_methods",
    "load_bars",
    "register_adapter",
]
