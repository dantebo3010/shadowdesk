"""Currencies: report a multi-venue book in one base currency, with recorded rates.

Every price is in its symbol's own currency (INR for NSE, USD for US stocks,
USDT for most crypto pairs). The desk converts to its base currency with an
:class:`FxSource`; the rates used are recorded on every ``mark`` and ``fill``
journal record, so a report can be checked later.

Sources are pluggable. v0.1 ships :class:`StaticFx`: fixed rates, optionally
dated (the latest rate on or before a date is used), from YAML. The bundled
fixture is illustrative, not real rates. Write your own source by
implementing ``rate(base, quote, at)``.
"""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import Any, Protocol

import yaml

from shadowdesk.models import parse_ts

#: Treated as the same unit, unless a source gives an explicit rate.
PEGGED = {("USDT", "USD"): 1.0, ("USDC", "USD"): 1.0}


class FxError(LookupError):
    pass


class FxSource(Protocol):
    def rate(self, ccy: str, base: str, at: datetime) -> float:
        """How many ``base`` units one ``ccy`` unit is worth at ``at``."""
        ...


class StaticFx:
    """Rates from a mapping like ``{"USDINR": 83.2}`` (one USD = 83.2 INR).

    ``series`` gives dated rates: ``{"USDINR": {"2024-01-01": 83.2, ...}}``.
    """

    def __init__(
        self,
        rates: dict[str, float] | None = None,
        series: dict[str, dict[str, float]] | None = None,
        source: str = "static",
    ) -> None:
        self.rates = {k.upper(): float(v) for k, v in (rates or {}).items()}
        self.series = {
            k.upper(): sorted((date.fromisoformat(str(d)), float(v)) for d, v in s.items())
            for k, s in (series or {}).items()
        }
        self.source = source

    @classmethod
    def load(cls, path: str | Path) -> StaticFx:
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        return cls(raw.get("rates"), raw.get("series"), str(raw.get("source", Path(path).name)))

    def _pair(self, pair: str, at: datetime) -> float | None:
        if pair in self.series:
            day = at.date()
            best = None
            for d, v in self.series[pair]:
                if d <= day:
                    best = v
            if best is not None:
                return best
        return self.rates.get(pair)

    def rate(self, ccy: str, base: str, at: datetime) -> float:
        ccy, base = ccy.upper(), base.upper()
        if ccy == base:
            return 1.0
        direct = self._pair(ccy + base, at)
        if direct:
            return direct
        inverse = self._pair(base + ccy, at)
        if inverse:
            return 1.0 / inverse
        for (a, b), v in PEGGED.items():
            if ccy == a and base == b:
                return v
            if ccy == b and base == a:
                return 1.0 / v
            if ccy == a:
                try:
                    return v * self.rate(b, base, at)
                except FxError:
                    pass
            if base == a:
                try:
                    return self.rate(ccy, b, at) / v
                except FxError:
                    pass
        # Cross through USD.
        if "USD" not in (ccy, base):
            inv1 = self._pair("USD" + ccy, at)
            to_usd = self._pair(ccy + "USD", at) or (1.0 / inv1 if inv1 else None)
            inv2 = self._pair(base + "USD", at)
            usd_to = self._pair("USD" + base, at) or (1.0 / inv2 if inv2 else None)
            if to_usd and usd_to:
                return to_usd * usd_to
        raise FxError(f"no FX rate for {ccy}->{base} on {at.date()}")


class Converter:
    """Converts symbol prices to the desk's base currency, remembering the rates used."""

    def __init__(self, base: str, source: FxSource, currency_of: dict[str, str]) -> None:
        self.base = base.upper()
        self.source = source
        self.currency_of = {s: c.upper() for s, c in currency_of.items()}

    def rate_for(self, symbol: str, at: datetime) -> float:
        return self.source.rate(self.currency_of.get(symbol, self.base), self.base, at)

    def rates(self, symbols: list[str], at: datetime) -> dict[str, float]:
        return {s: self.rate_for(s, at) for s in symbols}

    def to_base(
        self, prices: dict[str, float], at: datetime
    ) -> tuple[dict[str, float], dict[str, float]]:
        rates = self.rates(sorted(prices), at)
        return {s: p * rates[s] for s, p in prices.items()}, rates


def build_fx(raw: dict[str, Any] | None, resolve: Any) -> FxSource:
    raw = raw or {}
    if raw.get("path"):
        return StaticFx.load(resolve(raw["path"]))
    return StaticFx(raw.get("rates"), raw.get("series"))


def at_ts(ts: str | datetime) -> datetime:
    return parse_ts(ts)
