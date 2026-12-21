"""Zerodha Kite Connect market data: quotes, history, holdings and positions.

You supply your own API key and access token. Kite Connect is a paid
subscription with its own terms; read them before you use it. This adapter
makes read calls only (``ltp``, ``historical_data``, ``holdings``,
``positions``, ``margins``). It never calls an order function, and it does
not expose the KiteConnect client. Kite keys are not read-only at Zerodha's
end, so keep them in the secrets file or environment, never in a config file
you share.

Symbols use Kite's ``EXCHANGE:TRADINGSYMBOL`` form, for example ``NSE:INFY``.

**Off by default.** Kite Connect's terms say the APIs and live market data
may not be used "for virtual/mock trading apps", and Zerodha has not said
whether a private simulation or shadow run counts. So this adapter refuses to
start unless you set ``kite.acknowledge_terms: true`` in the desk config (or
pass ``--i-have-checked-kite-terms``) after reading docs/regulatory.md and
the current terms yourself.

Requests are paced to Kite's published data limits: quotes 1 per second,
historical candles 3 per second.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from shadowdesk.data.base import register_adapter
from shadowdesk.data.ratelimit import MinInterval
from shadowdesk.models import Bar, parse_ts
from shadowdesk.secrets import Secret
from shadowdesk.venue_types import VenueCapabilities, VenueContext

KITE_TERMS_NOTICE = (
    "The Kite adapter is off by default. Kite Connect's terms bar using the APIs or live "
    "market data 'for virtual/mock trading apps', and Zerodha has not said whether a private "
    "simulation or shadow run counts. Read docs/regulatory.md (section 7) and the current "
    "terms at https://kite.trade/terms/; if you are satisfied, set kite.acknowledge_terms: "
    "true in the desk config or pass --i-have-checked-kite-terms."
)

#: Kite Connect's published data limits (requests per second).
QUOTE_PER_SECOND = 1.0
HISTORICAL_PER_SECOND = 3.0


class KiteTermsNotAcknowledged(RuntimeError):
    pass


_INTERVALS = {"1d": "day", "1h": "60minute", "15m": "15minute", "5m": "5minute", "1m": "minute"}
_SPAN = {
    "1d": timedelta(days=1.6),
    "1h": timedelta(hours=3),
    "15m": timedelta(minutes=45),
    "5m": timedelta(minutes=15),
    "1m": timedelta(minutes=3),
}


@register_adapter("kite")
class KiteMarketData:
    name = "kite"
    capabilities = VenueCapabilities(
        "kite",
        "Zerodha Kite Connect",
        region=("in",),
        asset_classes=("equity", "futures", "options", "etf"),
        markets=("NSE", "BSE", "NFO", "MCX"),
        data_kinds=("bars", "quotes", "holdings", "positions"),
        order_types=("limit",),
        currency="INR",
        calendar="NSE",
        trading_hours={
            "timezone": "Asia/Kolkata",
            "days": ["mon", "tue", "wed", "thu", "fri"],
            "windows": [["09:15", "15:30"]],
        },
        qty_step=1.0,
        tick_size=0.05,
        rate_limits={"quote": QUOTE_PER_SECOND, "historical": HISTORICAL_PER_SECOND},
        requires_user_terms_ack=True,
        needs_keys=True,
        extra="kite",
        docs="https://kite.trade/docs/connect/v3/",
        notes="Paid Connect subscription. Off by default (terms); see docs/regulatory.md. "
        "Daily manual login; no execution adapter.",
    )

    @classmethod
    def from_config(cls, ctx: VenueContext) -> KiteMarketData:
        if not ctx.terms_acknowledged:
            raise KiteTermsNotAcknowledged(KITE_TERMS_NOTICE)
        return cls(
            ctx.secrets.get("SHADOWDESK_KITE_API_KEY"),
            ctx.secrets.get("SHADOWDESK_KITE_ACCESS_TOKEN"),
            acknowledge_terms=True,
        )

    def __init__(
        self,
        api_key: Secret | None = None,
        access_token: Secret | None = None,
        *,
        acknowledge_terms: bool = False,
        client: Any = None,
        now: Any = None,
        sleep: Any = None,
    ) -> None:
        if not acknowledge_terms:
            raise KiteTermsNotAcknowledged(KITE_TERMS_NOTICE)
        self._now = now or (lambda: datetime.now(UTC))
        kw = {"sleep": sleep} if sleep is not None else {}
        self._quote_pace = MinInterval(QUOTE_PER_SECOND, **kw)
        self._hist_pace = MinInterval(HISTORICAL_PER_SECOND, **kw)
        if client is not None:  # tests pass a fake
            self._kite = client
            return
        if not (api_key and access_token):
            raise RuntimeError(
                "Kite needs SHADOWDESK_KITE_API_KEY and SHADOWDESK_KITE_ACCESS_TOKEN "
                "(environment or the secrets file)"
            )
        try:
            from kiteconnect import KiteConnect
        except ImportError as exc:  # pragma: no cover - depends on the extra
            raise RuntimeError("Kite data needs the kite extra: uv sync --extra kite") from exc
        kite = KiteConnect(api_key=api_key.reveal())
        kite.set_access_token(access_token.reveal())
        self._kite = kite

    def _ltp(self, symbol: str) -> dict[str, Any]:
        self._quote_pace.wait()
        data = self._kite.ltp([symbol])
        if symbol not in data:
            raise KeyError(f"Kite returned no quote for {symbol}")
        quote: dict[str, Any] = data[symbol]
        return quote

    def get_last_price(self, symbol: str) -> float:
        return float(self._ltp(symbol)["last_price"])

    def get_bars(self, symbol: str, timeframe: str = "1d", limit: int = 200) -> list[Bar]:
        interval = _INTERVALS.get(timeframe)
        if interval is None:
            raise ValueError(f"unsupported timeframe {timeframe!r}; use one of {list(_INTERVALS)}")
        instrument = int(self._ltp(symbol)["instrument_token"])
        end = self._now()
        start = end - _SPAN[timeframe] * limit
        self._hist_pace.wait()
        rows = self._kite.historical_data(instrument, start, end, interval)
        bars = [
            Bar(
                ts=parse_ts(r["date"]),
                symbol=symbol,
                open=float(r["open"]),
                high=float(r["high"]),
                low=float(r["low"]),
                close=float(r["close"]),
                volume=float(r.get("volume") or 0.0),
                source="kite",
            )
            for r in rows
        ]
        return bars[-limit:]

    def get_holdings(self) -> dict[str, Any] | None:
        holdings = self._kite.holdings()
        positions = self._kite.positions()
        cash: float | None = None
        try:
            margins = self._kite.margins("equity")
            cash = float(margins.get("available", {}).get("cash", 0.0))
        except Exception:  # margins are optional for a holdings view
            cash = None
        out: dict[str, float] = {}
        for h in holdings:
            qty = float(h.get("quantity", 0)) + float(h.get("t1_quantity", 0))
            if qty:
                out[f"{h['exchange']}:{h['tradingsymbol']}"] = qty
        for p in positions.get("net", []):
            qty = float(p.get("quantity", 0))
            if qty:
                key = f"{p['exchange']}:{p['tradingsymbol']}"
                out[key] = out.get(key, 0.0) + qty
        return {"source": "kite", "positions": dict(sorted(out.items())), "cash": cash}
