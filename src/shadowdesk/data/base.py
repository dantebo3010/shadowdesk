"""Read-only interfaces: ``MarketData`` and ``Account``, and the guard that keeps them so.

shadowdesk has two kinds of venue adapter, kept apart on purpose:

* **Data and account adapters** (this module, ``shadowdesk.data``): bars,
  prices, holdings and positions. Read-only by construction. There is no
  order method in either protocol, and :func:`assert_read_only` refuses any
  class that grows one (``place_order``, ``create_order``, ``submit``,
  ``cancel``, ``modify``, ``replace`` ...). The venue registry runs this guard
  on every data adapter it loads, built-in or third-party.
* **Execution adapters** (``shadowdesk.execution``): a separate interface
  with ``submit``, ``cancel`` and ``replace``, which a venue opts into. In v0.1
  they may reach broker paper accounts and exchange testnets only.
"""

from __future__ import annotations

import re
from typing import Any, Protocol, TypeVar, runtime_checkable

from shadowdesk.models import Bar

#: Method names a data or account adapter must never have.
FORBIDDEN_METHOD = re.compile(
    r"place_?order|create_?order|submit|cancel|modify|amend|edit_?order|send_?order"
    r"|replace|close_?position|withdraw|transfer",
    re.IGNORECASE,
)


class ReadOnlyViolation(TypeError):
    pass


@runtime_checkable
class MarketData(Protocol):
    """Read-only market access."""

    name: str

    def get_bars(self, symbol: str, timeframe: str = "1d", limit: int = 200) -> list[Bar]:
        """The most recent ``limit`` closed bars, oldest first."""
        ...

    def get_last_price(self, symbol: str) -> float:
        """The latest traded (or last close) price, in the symbol's own currency."""
        ...

    def get_holdings(self) -> dict[str, Any] | None:
        """Your holdings, if read-only keys were given; otherwise ``None``.

        Shape: ``{"source": str, "positions": {symbol: qty}, "cash": float | None,
        "currency": str | None}`` (adapters may add keys).
        """
        ...


@runtime_checkable
class Account(Protocol):
    """Read-only account access (holdings, positions, balances)."""

    def get_holdings(self) -> dict[str, Any] | None: ...


def forbidden_methods(cls: type) -> list[str]:
    """Names on ``cls`` (including inherited ones) that look like order methods."""
    return sorted(
        name for name in dir(cls) if not name.startswith("__") and FORBIDDEN_METHOD.search(name)
    )


def assert_read_only(cls: type) -> None:
    bad = forbidden_methods(cls)
    if bad:
        raise ReadOnlyViolation(
            f"{cls.__name__} has order-like methods {bad}; data and account adapters are "
            "read-only (execution belongs in shadowdesk.execution)"
        )


ADAPTERS: dict[str, type] = {}

T = TypeVar("T", bound=type)


def register_adapter(name: str) -> Any:
    """Class decorator for built-in data adapters: check read-only, then register."""

    def wrap(cls: T) -> T:
        assert_read_only(cls)
        ADAPTERS[name] = cls
        return cls

    return wrap
