"""The venue registry: read-only market-data adapters, discovered as plug-ins.

A *venue adapter* is a class that

* implements :class:`shadowdesk.data.base.MarketData` (bars, last price,
  holdings): read calls only;
* has a ``capabilities`` class attribute, a :class:`VenueCapabilities`;
* has a ``from_config(ctx: VenueContext)`` class method that builds it from the
  desk config's ``data`` section and the user's secrets.

Adapters are found through the ``shadowdesk.venues`` entry-point group, so a
third party can ship one as a separate package::

    [project.entry-points."shadowdesk.venues"]
    mybroker = "shadowdesk_mybroker:MyBrokerMarketData"

Every adapter, built-in or third-party, passes the read-only guard when it is
loaded: a class with an order-like method (``place_order``, ``submit``,
``cancel``, ``modify`` ...) is refused. ``shadowdesk venues`` lists what is
installed. See docs/venues.md and templates/venue/.
"""

from __future__ import annotations

import logging
from importlib.metadata import entry_points

from shadowdesk.data.base import ReadOnlyViolation, assert_read_only
from shadowdesk.venue_types import DATA_KINDS, VenueCapabilities, VenueContext

ENTRY_POINT_GROUP = "shadowdesk.venues"
__all__ = [
    "DATA_KINDS",
    "ENTRY_POINT_GROUP",
    "VenueCapabilities",
    "VenueContext",
    "check_adapter",
    "load_venues",
    "planned_venues",
]
log = logging.getLogger("shadowdesk.venues")


def _builtin() -> dict[str, type]:
    from shadowdesk.data.alpaca import AlpacaMarketData
    from shadowdesk.data.crypto import CcxtMarketData
    from shadowdesk.data.ibkr import IbkrMarketData
    from shadowdesk.data.kite import KiteMarketData
    from shadowdesk.data.local import LocalBars, ParquetBars

    classes = [
        LocalBars,
        ParquetBars,
        CcxtMarketData,
        KiteMarketData,
        IbkrMarketData,
        AlpacaMarketData,
    ]
    return {c.capabilities.id: c for c in classes}  # type: ignore[attr-defined]


def check_adapter(cls: type) -> VenueCapabilities:
    """Refuse an adapter that could place orders or does not describe itself."""
    assert_read_only(cls)
    caps = getattr(cls, "capabilities", None)
    if not isinstance(caps, VenueCapabilities):
        raise TypeError(f"{cls.__name__} has no VenueCapabilities 'capabilities' attribute")
    if not callable(getattr(cls, "from_config", None)):
        raise TypeError(f"{cls.__name__} has no from_config(ctx) class method")
    for method in ("get_bars", "get_last_price", "get_holdings"):
        if not callable(getattr(cls, method, None)):
            raise TypeError(f"{cls.__name__} is missing {method}()")
    return caps


def load_venues(*, include_entry_points: bool = True) -> dict[str, type]:
    """All usable adapters: built-ins plus any installed through entry points."""
    venues = dict(_builtin())
    for cls in venues.values():
        check_adapter(cls)
    if include_entry_points:
        for ep in entry_points(group=ENTRY_POINT_GROUP):
            if ep.name in venues and ep.value.startswith("shadowdesk."):
                continue  # our own built-ins, declared for dogfooding
            try:
                cls = ep.load()
                caps = check_adapter(cls)
            except ReadOnlyViolation as exc:
                log.error("refused venue adapter %s: %s", ep.name, exc)
                continue
            except Exception as exc:
                log.warning("could not load venue adapter %s: %s", ep.name, exc)
                continue
            if caps.id in venues:
                log.warning("venue id %s from %s is already taken; skipped", caps.id, ep.value)
                continue
            venues[caps.id] = cls
    return venues


def planned_venues() -> list[VenueCapabilities]:
    """Venues we want adapters for. Contributions welcome: see docs/venues.md."""

    def p(
        id_: str,
        name: str,
        region: tuple[str, ...],
        assets: tuple[str, ...],
        ccy: str,
        docs: str,
        notes: str,
    ) -> VenueCapabilities:
        return VenueCapabilities(
            id_,
            name,
            status="planned",
            region=region,
            asset_classes=assets,
            currency=ccy,
            docs=docs,
            notes=notes,
            needs_keys=True,
        )

    return [
        p(
            "schwab",
            "Charles Schwab",
            ("us",),
            ("equity", "etf", "options"),
            "USD",
            "https://developer.schwab.com",
            "Trader API; schwab-py",
        ),
        p(
            "tradier",
            "Tradier",
            ("us",),
            ("equity", "options"),
            "USD",
            "https://documentation.tradier.com",
            "REST; plain HTTP",
        ),
        p(
            "oanda",
            "OANDA",
            ("global",),
            ("fx", "cfd"),
            "USD",
            "https://developer.oanda.com",
            "v20 REST; v20 or oandapyV20",
        ),
        p(
            "saxo",
            "Saxo Bank",
            ("global",),
            ("equity", "fx", "futures", "options"),
            "USD",
            "https://www.developer.saxo",
            "OpenAPI REST",
        ),
        p(
            "ig",
            "IG",
            ("global",),
            ("cfd", "fx"),
            "GBP",
            "https://labs.ig.com",
            "REST and Lightstreamer; trading-ig",
        ),
        p(
            "tastytrade",
            "Tastytrade",
            ("us",),
            ("equity", "options", "futures"),
            "USD",
            "https://developer.tastytrade.com",
            "REST; tastytrade SDK",
        ),
        p(
            "futu",
            "Futu / moomoo",
            ("hk", "us", "sg"),
            ("equity", "options"),
            "HKD",
            "https://openapi.futunn.com",
            "OpenD local gateway; futu-api",
        ),
        p(
            "tiger",
            "Tiger Brokers",
            ("sg", "us", "hk"),
            ("equity", "options", "futures"),
            "USD",
            "https://quant.itigerup.com/openapi",
            "tigeropen",
        ),
        p(
            "deribit",
            "Deribit",
            ("global",),
            ("crypto", "options", "futures"),
            "BTC",
            "https://docs.deribit.com",
            "JSON-RPC; also in ccxt",
        ),
        p(
            "bitstamp",
            "Bitstamp",
            ("global",),
            ("crypto",),
            "USD",
            "https://www.bitstamp.net/api/",
            "REST; also in ccxt",
        ),
        p(
            "upstox",
            "Upstox",
            ("in",),
            ("equity", "futures", "options"),
            "INR",
            "https://upstox.com/developer/api-documentation",
            "upstox-python-sdk",
        ),
        p(
            "dhan",
            "Dhan",
            ("in",),
            ("equity", "futures", "options"),
            "INR",
            "https://dhanhq.co/docs",
            "dhanhq",
        ),
        p(
            "angelone",
            "Angel One SmartAPI",
            ("in",),
            ("equity", "futures", "options"),
            "INR",
            "https://smartapi.angelbroking.com/docs",
            "smartapi-python",
        ),
        p(
            "fyers",
            "Fyers",
            ("in",),
            ("equity", "futures", "options"),
            "INR",
            "https://myapi.fyers.in/docsv3",
            "fyers-apiv3",
        ),
        p(
            "icici-breeze",
            "ICICI Direct Breeze",
            ("in",),
            ("equity", "futures", "options"),
            "INR",
            "https://api.icicidirect.com/breezeapi/documents/index.html",
            "breeze-connect",
        ),
        p(
            "kabu",
            "kabu STATION (au Kabucom)",
            ("jp",),
            ("equity", "futures", "options"),
            "JPY",
            "https://kabucom.github.io/kabusapi/ptal/",
            "local kabu STATION gateway; REST",
        ),
        p(
            "polygon",
            "Polygon.io (data only)",
            ("us",),
            ("equity", "options", "fx", "crypto"),
            "USD",
            "https://polygon.io/docs",
            "polygon-api-client",
        ),
        p(
            "databento",
            "Databento (data only)",
            ("us", "global"),
            ("equity", "futures", "options"),
            "USD",
            "https://databento.com/docs",
            "databento",
        ),
    ]
