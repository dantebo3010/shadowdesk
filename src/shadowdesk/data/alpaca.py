"""Alpaca market data and account (US stocks and crypto), read-only.

Uses Alpaca's documented REST API directly (no SDK needed): bars and latest
trades from ``data.alpaca.markets``, positions and the account from the
trading API (``paper-api.alpaca.markets`` for paper keys, ``api.alpaca.markets``
for live keys; this adapter only reads from it). Crypto data needs no keys;
stock data and positions need your keys (``SHADOWDESK_ALPACA_API_KEY``,
``SHADOWDESK_ALPACA_API_SECRET``).

Symbols: stocks as ``AAPL``; crypto with a slash, ``BTC/USD``.
Requests are paced to stay under Alpaca's 200 requests per minute.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from shadowdesk.data.base import register_adapter
from shadowdesk.data.ratelimit import MinInterval
from shadowdesk.http import JsonClient, Transport
from shadowdesk.models import Bar, parse_ts
from shadowdesk.secrets import Secret
from shadowdesk.venue_types import VenueCapabilities, VenueContext

DATA_URL = "https://data.alpaca.markets"
PAPER_TRADING_URL = "https://paper-api.alpaca.markets"
LIVE_TRADING_URL = "https://api.alpaca.markets"
_TF = {"1d": "1Day", "1h": "1Hour", "15m": "15Min", "5m": "5Min", "1m": "1Min"}
_SPAN = {
    "1d": timedelta(days=1.6),
    "1h": timedelta(hours=3),
    "15m": timedelta(minutes=45),
    "5m": timedelta(minutes=15),
    "1m": timedelta(minutes=3),
}


@register_adapter("alpaca")
class AlpacaMarketData:
    name = "alpaca"
    capabilities = VenueCapabilities(
        "alpaca",
        "Alpaca (US stocks and crypto)",
        region=("us",),
        asset_classes=("equity", "etf", "crypto"),
        markets=("NYSE", "NASDAQ", "crypto"),
        data_kinds=("bars", "quotes", "positions", "account"),
        currency="USD",
        calendar="NYSE",
        trading_hours={
            "timezone": "America/New_York",
            "days": ["mon", "tue", "wed", "thu", "fri"],
            "windows": [["09:30", "16:00"]],
        },
        qty_step=1.0,
        rate_limits={"rest": 3.0},
        needs_keys=True,
        docs="https://docs.alpaca.markets",
        notes="Stdlib HTTP, no SDK. Paper or live keys; this adapter only reads. "
        "Execution: shadowdesk.execution.alpaca (paper only in v0.1).",
    )

    def __init__(
        self,
        api_key: Secret | None = None,
        api_secret: Secret | None = None,
        *,
        paper: bool = True,
        feed: str = "iex",
        transport: Transport | None = None,
        now: Any = None,
        sleep: Any = None,
    ) -> None:
        headers = {}
        if api_key and api_secret:
            headers = {
                "APCA-API-KEY-ID": api_key.reveal(),
                "APCA-API-SECRET-KEY": api_secret.reveal(),
            }
        self.has_keys = bool(headers)
        self.feed = feed
        self._data = JsonClient(DATA_URL, headers, transport)
        self._trading = JsonClient(
            PAPER_TRADING_URL if paper else LIVE_TRADING_URL, headers, transport
        )
        self._now = now or (lambda: datetime.now(UTC))
        self._pace = MinInterval(3.0, **({"sleep": sleep} if sleep else {}))

    @classmethod
    def from_config(cls, ctx: VenueContext) -> AlpacaMarketData:
        return cls(
            ctx.secrets.get("SHADOWDESK_ALPACA_API_KEY"),
            ctx.secrets.get("SHADOWDESK_ALPACA_API_SECRET"),
            paper=bool(ctx.data.get("paper", True)),
            feed=str(ctx.data.get("feed", "iex")),
        )

    @staticmethod
    def _crypto(symbol: str) -> bool:
        return "/" in symbol

    def get_bars(self, symbol: str, timeframe: str = "1d", limit: int = 200) -> list[Bar]:
        tf = _TF.get(timeframe)
        if tf is None:
            raise ValueError(f"unsupported timeframe {timeframe!r}")
        start = (self._now() - _SPAN[timeframe] * limit).strftime("%Y-%m-%dT%H:%M:%SZ")
        self._pace.wait()
        if self._crypto(symbol):
            out = self._data.get(
                "/v1beta3/crypto/us/bars", symbols=symbol, timeframe=tf, start=start, limit=10000
            )
            rows = (out.get("bars") or {}).get(symbol, [])
        else:
            out = self._data.get(
                f"/v2/stocks/{symbol}/bars",
                timeframe=tf,
                start=start,
                limit=10000,
                adjustment="raw",
                feed=self.feed,
            )
            rows = out.get("bars") or []
        bars = [
            Bar(
                parse_ts(r["t"]),
                symbol,
                float(r["o"]),
                float(r["h"]),
                float(r["l"]),
                float(r["c"]),
                float(r.get("v") or 0.0),
                "alpaca",
            )
            for r in rows
        ]
        return bars[-limit:]

    def get_last_price(self, symbol: str) -> float:
        self._pace.wait()
        if self._crypto(symbol):
            out = self._data.get("/v1beta3/crypto/us/latest/trades", symbols=symbol)
            return float(out["trades"][symbol]["p"])
        out = self._data.get(f"/v2/stocks/{symbol}/trades/latest", feed=self.feed)
        return float(out["trade"]["p"])

    def get_holdings(self) -> dict[str, Any] | None:
        if not self.has_keys:
            return None
        self._pace.wait()
        positions = self._trading.get("/v2/positions")
        account = self._trading.get("/v2/account")
        out = {}
        for p in positions:
            sym = str(p["symbol"])
            if p.get("asset_class") == "crypto" and "/" not in sym and sym.endswith("USD"):
                sym = sym[:-3] + "/USD"
            out[sym] = float(p["qty"])
        return {
            "source": "alpaca",
            "positions": dict(sorted(out.items())),
            "cash": float(account.get("cash", 0.0)),
            "currency": account.get("currency"),
        }
