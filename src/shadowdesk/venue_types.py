"""Types every venue adapter uses: capability flags and the config context."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from shadowdesk.secrets import SecretStore

DATA_KINDS = ("bars", "quotes", "depth", "holdings", "positions", "account")


@dataclass(frozen=True)
class VenueCapabilities:
    """What a venue adapter can do, and what it needs from you."""

    id: str
    name: str
    status: str = "built"  # built | planned
    region: tuple[str, ...] = ("global",)
    asset_classes: tuple[str, ...] = ()  # equity, crypto, fx, futures, options, etf
    markets: tuple[str, ...] = ()  # e.g. NSE, BSE, NYSE, NASDAQ, "spot"
    data_kinds: tuple[str, ...] = ("bars",)
    # Order types the *simulation* supports for this venue (nothing is ever sent).
    order_types: tuple[str, ...] = ("market", "limit")
    currency: str = "USD"
    trading_hours: Any = "always"  # "always" or a trading_hours mapping (see risk.py)
    calendar: str = "24x7"
    qty_step: float = 1.0
    tick_size: float = 0.01
    rate_limits: dict[str, float] = field(default_factory=dict)  # requests per second
    needs_local_gateway: bool = False
    requires_user_terms_ack: bool = False
    needs_keys: bool = False
    extra: str | None = None  # the optional dependency group, if any
    # At most this many symbols per desk: no market-wide sweeps.
    max_symbols: int = 50
    # The venue's terms tie its data to orders on the same venue.
    data_execution_same_venue: bool = False
    docs: str = ""
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        for k, v in d.items():
            if isinstance(v, tuple):
                d[k] = list(v)
        return d


@dataclass
class VenueContext:
    """What ``from_config`` gets: the ``data`` section, a path resolver, secrets, acks."""

    data: dict[str, Any]
    resolve: Callable[[str], Path]
    secrets: SecretStore
    terms_acknowledged: bool = False
    options: dict[str, Any] = field(default_factory=dict)
