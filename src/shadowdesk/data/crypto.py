"""Crypto market data through ccxt (MIT): public OHLCV and tickers, no keys needed.

Read-only by construction. This adapter calls ``fetch_ohlcv``,
``fetch_ticker`` and, only if you supply your own keys, ``fetch_balance``.
It never calls an order function, and it does not expose the ccxt exchange
object. ccxt's ``enableRateLimit`` is always on, and the exchange's default
User-Agent is left alone: shadowdesk never spoofs one or works around a block.

Create **read-only** API keys at your exchange if you want balance sync.

On a rate-limit reply (HTTP 429, ccxt ``RateLimitExceeded`` or
``DDoSProtection``) or an IP ban (HTTP 418), the adapter raises
:class:`~shadowdesk.data.ratelimit.SourceBackoff` and refuses every later
call. The session stops instead of retrying: Binance, for one, bans IPs that
keep going after a 429.
"""

from __future__ import annotations

from typing import Any

from shadowdesk.data.base import register_adapter
from shadowdesk.data.ratelimit import SourceBackoff
from shadowdesk.models import Bar, parse_ts
from shadowdesk.secrets import Secret
from shadowdesk.venue_types import VenueCapabilities, VenueContext

#: Exchanges whose public data path shadowdesk's tests exercise (with fakes and,
#: where reachable, real public endpoints). Others ccxt supports may work but
#: are untested.
TESTED_EXCHANGES = ("binance", "coinbase", "kraken", "okx", "bybit")


def _ms_to_ts(ms: int | float) -> str:
    from datetime import UTC, datetime

    return datetime.fromtimestamp(ms / 1000, tz=UTC).isoformat()


_BACKOFF_ERRORS = {"RateLimitExceeded", "DDoSProtection"}


RATE_FRACTION = 0.8


def venue_stop_reason(exchange_id: str, exc: BaseException) -> str | None:
    """Per-venue rules that end the session (docs/venue-terms.md, section 18)."""
    text = str(exc)
    if exchange_id == "deribit" and "10028" in text:
        return "Deribit error 10028 (too many requests): the session is over; start a new one later"
    if exchange_id == "bybit" and (" 403" in text or text.startswith("403")):
        return "Bybit returned 403: pause at least 10 minutes before running again"
    return None


def _is_backoff(exc: BaseException) -> bool:
    names = {c.__name__ for c in type(exc).__mro__}
    text = str(exc)
    return (
        bool(names & _BACKOFF_ERRORS)
        or " 429" in text
        or " 418" in text
        or text.startswith(("429", "418"))
    )


@register_adapter("ccxt")
class CcxtMarketData:
    name = "ccxt"
    capabilities = VenueCapabilities(
        "ccxt",
        "Crypto exchanges via ccxt",
        region=("global",),
        asset_classes=("crypto",),
        markets=("spot", "perpetual futures"),
        data_kinds=("bars", "quotes", "holdings"),
        currency="quote asset (USDT, USD ...)",
        calendar="24x7",
        qty_step=0.0001,
        rate_limits={"ccxt enableRateLimit": 1.0},
        needs_keys=False,
        extra="crypto",
        docs="https://docs.ccxt.com",
        notes=f"Tested: {', '.join(TESTED_EXCHANGES)}. Others untested. Keys optional "
        "(balance sync only): trade-only or read-only, withdrawals off, IP allowlist.",
    )

    @classmethod
    def from_config(cls, ctx: VenueContext) -> CcxtMarketData:
        ex = str(ctx.data["exchange"])
        prefix = f"SHADOWDESK_CCXT_{ex.upper()}_"
        return cls(
            ex,
            api_key=ctx.secrets.get(prefix + "API_KEY"),
            api_secret=ctx.secrets.get(prefix + "API_SECRET"),
            password=ctx.secrets.get(prefix + "PASSWORD"),
        )

    def __init__(
        self,
        exchange_id: str,
        *,
        api_key: Secret | None = None,
        api_secret: Secret | None = None,
        password: Secret | None = None,
        exchange: Any = None,
    ) -> None:
        self.exchange_id = exchange_id
        self.has_keys = bool(api_key and api_secret)
        self.stopped: str | None = None
        if exchange is not None:  # tests pass a fake
            self._exchange = exchange
            return
        try:
            import ccxt
        except ImportError as exc:  # pragma: no cover - depends on the extra
            raise RuntimeError(
                "crypto data needs the crypto extra: uv sync --extra crypto"
            ) from exc
        params: dict[str, Any] = {"enableRateLimit": True}
        if api_key and api_secret:
            params["apiKey"] = api_key.reveal()
            params["secret"] = api_secret.reveal()
            if password:
                params["password"] = password.reveal()
        cls = getattr(ccxt, exchange_id, None)
        if cls is None:
            raise ValueError(f"ccxt has no exchange called {exchange_id!r}")
        self._exchange = cls(params)
        # Fail closed at 80% of the venue's published limit: ccxt's rateLimit is
        # the minimum gap between calls in ms, so stretch it by 1 / 0.8.
        base = float(getattr(self._exchange, "rateLimit", 0) or 0)
        if base:
            self._exchange.rateLimit = base / RATE_FRACTION

    def _call(self, method: str, *args: Any, **kwargs: Any) -> Any:
        if self.stopped:
            raise SourceBackoff(self.stopped)
        try:
            return getattr(self._exchange, method)(*args, **kwargs)
        except Exception as exc:
            special = venue_stop_reason(self.exchange_id, exc)
            if special:
                self.stopped = special
                raise SourceBackoff(special) from exc
            if _is_backoff(exc):
                self.stopped = (
                    f"{self.exchange_id} asked us to slow down or blocked us "
                    f"({type(exc).__name__}). shadowdesk has stopped calling it; wait before "
                    "you run again, and lower how often you poll."
                )
                raise SourceBackoff(self.stopped) from exc
            raise

    def get_bars(self, symbol: str, timeframe: str = "1d", limit: int = 200) -> list[Bar]:
        rows = self._call("fetch_ohlcv", symbol, timeframe=timeframe, limit=limit)
        bars = [
            Bar(
                ts=parse_ts(_ms_to_ts(r[0])),
                symbol=symbol,
                open=float(r[1]),
                high=float(r[2]),
                low=float(r[3]),
                close=float(r[4]),
                volume=float(r[5] or 0.0),
                source=f"ccxt:{self.exchange_id}",
            )
            for r in rows
        ]
        return bars[-limit:]

    def get_last_price(self, symbol: str) -> float:
        t = self._call("fetch_ticker", symbol)
        price = t.get("last") or t.get("close")
        if not price:
            raise ValueError(f"{self.exchange_id} gave no last price for {symbol}")
        return float(price)

    def get_holdings(self) -> dict[str, Any] | None:
        if not self.has_keys:
            return None
        bal = self._call("fetch_balance")
        total = bal.get("total") or {}
        return {
            "source": f"ccxt:{self.exchange_id}",
            "balances": {k: float(v) for k, v in sorted(total.items()) if v},
        }
