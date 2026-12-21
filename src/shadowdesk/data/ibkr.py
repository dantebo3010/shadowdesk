"""Interactive Brokers market data and account, read-only, through ``ib_async``.

shadowdesk connects to **your own** TWS or IB Gateway (a local gateway you run
and log in to) with ``readonly=True``, and makes read calls only: contract
details, historical bars, market-data snapshots, positions and the account
summary. IB paper accounts (ids starting ``DU``) work the same way.

Tick **Read-Only API** in TWS or IB Gateway (Configure > API > Settings).
``shadowdesk doctor`` cannot read that setting through the API, so it warns
unless ``data.read_only_api_confirmed: true`` says you have checked it.

Symbols map to contracts through ``data.contracts`` (keyword arguments for
``ib_async.Contract``); a bare symbol defaults to a US stock routed SMART::

    data:
      source: ibkr
      port: 7497          # TWS paper; 7496 TWS live, 4002/4001 IB Gateway
      contracts:
        AAPL: {secType: STK, symbol: AAPL, exchange: SMART, currency: USD}
        EURUSD: {secType: CASH, symbol: EUR, exchange: IDEALPRO, currency: USD}
"""

from __future__ import annotations

import math
from datetime import UTC, date, datetime
from typing import Any

from shadowdesk.data.base import register_adapter
from shadowdesk.models import Bar, parse_ts
from shadowdesk.venue_types import VenueCapabilities, VenueContext

_BAR = {"1d": "1 day", "1h": "1 hour", "15m": "15 mins", "5m": "5 mins", "1m": "1 min"}
_SECONDS = {"1d": 86_400, "1h": 3_600, "15m": 900, "5m": 300, "1m": 60}


def duration_for(timeframe: str, limit: int) -> str:
    """An IB ``durationStr`` long enough for ``limit`` bars."""
    secs = _SECONDS[timeframe] * limit
    if timeframe == "1d":
        days = math.ceil(limit * 1.6)
        return f"{math.ceil(days / 365)} Y" if days > 365 else f"{days} D"
    if secs <= 86_400:
        return f"{max(secs * 3, 1800)} S"
    return f"{math.ceil(secs * 3 / 86_400)} D"


@register_adapter("ibkr")
class IbkrMarketData:
    name = "ibkr"
    capabilities = VenueCapabilities(
        "ibkr",
        "Interactive Brokers (TWS / IB Gateway)",
        region=("global",),
        asset_classes=("equity", "etf", "futures", "options", "fx", "bonds"),
        markets=("150+ exchanges via IB",),
        data_kinds=("bars", "quotes", "positions", "account"),
        currency="per contract",
        calendar="per exchange (IB contract details)",
        qty_step=1.0,
        rate_limits={"historical": 0.1, "messages": 40.0},
        needs_local_gateway=True,
        needs_keys=False,
        extra="ibkr",
        docs="https://ib-api-reviewed.github.io/ib_async/",
        notes="Your own TWS or IB Gateway, connected read-only. Paper accounts (DU...) "
        "work the same. Execution: shadowdesk.execution.ibkr (paper accounts only).",
    )

    def __init__(
        self,
        *,
        host: str = "127.0.0.1",
        port: int = 7497,
        client_id: int = 17,
        contracts: dict[str, dict[str, Any]] | None = None,
        account: str = "",
        ib: Any = None,
        contract_factory: Any = None,
    ) -> None:
        self.contracts_cfg = contracts or {}
        self.account = account
        if ib is None:
            try:
                from ib_async import IB, Contract
            except ImportError as exc:  # pragma: no cover - depends on the extra
                raise RuntimeError("IBKR needs the ibkr extra: uv sync --extra ibkr") from exc
            ib = IB()
            ib.connect(host, port, clientId=client_id, readonly=True, timeout=10)
            contract_factory = Contract
        self._ib = ib
        self._contract = contract_factory
        self._qualified: dict[str, Any] = {}

    @classmethod
    def from_config(cls, ctx: VenueContext) -> IbkrMarketData:
        d = ctx.data
        return cls(
            host=str(d.get("host", "127.0.0.1")),
            port=int(d.get("port", 7497)),
            client_id=int(d.get("client_id", 17)),
            contracts=d.get("contracts") or {},
            account=str(d.get("account", "")),
        )

    def _contract_for(self, symbol: str) -> Any:
        if symbol in self._qualified:
            return self._qualified[symbol]
        spec = self.contracts_cfg.get(symbol) or {
            "secType": "STK",
            "symbol": symbol,
            "exchange": "SMART",
            "currency": "USD",
        }
        contract = self._contract(**spec)
        qualified = self._ib.qualifyContracts(contract)
        if not qualified:
            raise KeyError(f"IB could not resolve a contract for {symbol}")
        self._qualified[symbol] = qualified[0]
        return qualified[0]

    def get_bars(self, symbol: str, timeframe: str = "1d", limit: int = 200) -> list[Bar]:
        if timeframe not in _BAR:
            raise ValueError(f"unsupported timeframe {timeframe!r}")
        c = self._contract_for(symbol)
        what = "MIDPOINT" if getattr(c, "secType", "") == "CASH" else "TRADES"
        rows = self._ib.reqHistoricalData(
            c,
            endDateTime="",
            durationStr=duration_for(timeframe, limit),
            barSizeSetting=_BAR[timeframe],
            whatToShow=what,
            useRTH=True,
            formatDate=2,
        )
        bars = []
        for r in rows:
            d = r.date
            ts = (
                datetime(d.year, d.month, d.day, tzinfo=UTC)
                if isinstance(d, date) and not isinstance(d, datetime)
                else parse_ts(d)
            )
            bars.append(
                Bar(
                    ts,
                    symbol,
                    float(r.open),
                    float(r.high),
                    float(r.low),
                    float(r.close),
                    float(getattr(r, "volume", 0) or 0),
                    "ibkr",
                )
            )
        return bars[-limit:]

    def get_last_price(self, symbol: str) -> float:
        c = self._contract_for(symbol)
        (ticker,) = self._ib.reqTickers(c)
        price = ticker.marketPrice()
        if price is None or (isinstance(price, float) and math.isnan(price)):
            price = ticker.close
        if price is None or (isinstance(price, float) and math.isnan(price)):
            raise ValueError(f"IB gave no price for {symbol} (market data subscription?)")
        return float(price)

    def order_data_readable(self) -> bool:
        """True if open-order data comes back. That suggests TWS's Read-Only API
        setting is off; shadowdesk warns at start-up. Never places or changes orders."""
        try:
            self._ib.reqAllOpenOrders()
        except Exception:
            return False
        return True

    def managed_accounts(self) -> list[str]:
        return list(self._ib.managedAccounts())

    def get_holdings(self) -> dict[str, Any] | None:
        positions: dict[str, float] = {}
        by_conid = {getattr(c, "conId", None): s for s, c in self._qualified.items()}
        for p in self._ib.positions(self.account):
            c = p.contract
            sym = (
                by_conid.get(getattr(c, "conId", None))
                or getattr(c, "localSymbol", "")
                or getattr(c, "symbol", "")
            )
            positions[str(sym)] = positions.get(str(sym), 0.0) + float(p.position)
        cash = None
        ccy = None
        for v in self._ib.accountSummary(self.account):
            if v.tag == "TotalCashValue" and v.currency not in ("", "BASE"):
                cash, ccy = float(v.value), v.currency
        return {
            "source": "ibkr",
            "positions": dict(sorted(positions.items())),
            "cash": cash,
            "currency": ccy,
            "accounts": self.managed_accounts(),
        }
