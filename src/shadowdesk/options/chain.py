"""Option chains: a quote per contract, and a deterministic synthetic generator.

The synthetic chain is for offline use and tests. It is generated, not
observed: a volatility smile (skewed, with curvature), strikes on the
venue's step around the forward, weekly and monthly expiries, bid/ask
spreads that widen away from the money and an open interest that falls
off with distance. Real read-only chains come from the venue adapters
(see docs/options.md for which venues are built).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from shadowdesk.options.contracts import OptionContract
from shadowdesk.options.pricing import Greeks, price_option


@dataclass(frozen=True)
class OptionQuote:
    contract: OptionContract
    bid: float
    ask: float
    iv: float
    open_interest: float | None
    underlying_price: float
    greeks: Greeks

    @property
    def mid(self) -> float:
        return 0.5 * (self.bid + self.ask)

    @property
    def spread_pct(self) -> float:
        """Bid/ask spread as a fraction of mid."""
        return (self.ask - self.bid) / self.mid if self.mid > 0 else math.inf

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.contract.symbol,
            "bid": self.bid,
            "ask": self.ask,
            "mid": self.mid,
            "iv": self.iv,
            "open_interest": self.open_interest,
            "underlying_price": self.underlying_price,
            "greeks": self.greeks.to_dict(),
        }


@dataclass(frozen=True)
class ChainSpec:
    """How to build a synthetic chain for one underlying."""

    underlying: str
    strike_step: float
    multiplier: float = 1.0
    style: str = "european"
    settlement: str = "cash"
    currency: str = "USD"
    model: str = "black_scholes"
    inverse: bool = False
    atm_vol: float = 0.20
    skew: float = -0.15  # vol change per unit of log-moneyness (negative: put skew)
    curvature: float = 0.6
    rate: float = 0.0
    div: float = 0.0
    strikes_each_side: int = 20
    weekly_expiries: int = 4
    monthly_expiries: int = 3
    expiry_weekday: int = 3  # 0 Monday ... 3 Thursday (NSE), 4 Friday (US, Deribit)
    tick: float = 0.05
    base_spread: float = 0.02  # fraction of mid at the money
    base_open_interest: float = 50_000.0

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ChainSpec:
        known = set(cls.__dataclass_fields__)
        bad = set(d) - known
        if bad:
            raise ValueError(f"unknown chain settings: {sorted(bad)}")
        return cls(**d)

    def contract(self, expiry: date, strike: float, right: str) -> OptionContract:
        return OptionContract(
            self.underlying,
            expiry,
            strike,
            right,
            self.style,
            self.multiplier,
            self.settlement,
            self.currency,
            self.model,
            self.inverse,
        )


def smile(spec: ChainSpec, forward: float, strike: float, t: float) -> float:
    m = math.log(strike / forward) / max(math.sqrt(max(t, 1e-6)), 0.1)
    return max(0.03, spec.atm_vol + spec.skew * m + spec.curvature * m * m * 0.1)


def expiries(spec: ChainSpec, today: date) -> list[date]:
    """Weekly expiries on ``expiry_weekday`` plus the last such weekday of the
    next months; an expiry today is included (expiry day)."""
    out: set[date] = set()
    d = today + timedelta(days=(spec.expiry_weekday - today.weekday()) % 7)
    for i in range(spec.weekly_expiries):
        out.add(d + timedelta(weeks=i))
    y, m = today.year, today.month
    for _ in range(spec.monthly_expiries + 1):
        nm_y, nm_m = (y + 1, 1) if m == 12 else (y, m + 1)
        last = date(nm_y, nm_m, 1) - timedelta(days=1)
        last -= timedelta(days=(last.weekday() - spec.expiry_weekday) % 7)
        if last >= today:
            out.add(last)
        y, m = nm_y, nm_m
    return sorted(out)[: spec.weekly_expiries + spec.monthly_expiries]


def _round_tick(x: float, tick: float) -> float:
    return max(tick, round(round(x / tick) * tick, 10))


def quote(
    spec: ChainSpec, c: OptionContract, underlying_price: float, today: date, vol_shift: float = 0.0
) -> OptionQuote:
    t = max(c.days_to_expiry(today), 0) / 365.0
    fwd = underlying_price * math.exp((spec.rate - spec.div) * t)
    iv = max(0.03, smile(spec, fwd, c.strike, t) + vol_shift)
    g = price_option(c.model, c.right[0], underlying_price, c.strike, t, iv, spec.rate, spec.div)
    dist = abs(math.log(c.strike / fwd))
    tick = spec.tick / underlying_price if c.inverse else spec.tick
    half = max(g.price * spec.base_spread * (1 + 8 * dist) / 2, tick / 2)
    bid = max(0.0, _round_tick(g.price - half, tick) if g.price - half > tick else 0.0)
    ask = _round_tick(g.price + half, tick)
    oi = round(spec.base_open_interest * math.exp(-12 * dist) / max(spec.multiplier, 1) ** 0.5)
    return OptionQuote(c, bid, ask, iv, float(oi), underlying_price, g)


def synthetic_chain(
    spec: ChainSpec, underlying_price: float, today: date, vol_shift: float = 0.0
) -> list[OptionQuote]:
    """A full synthetic chain (all expiries, strikes and both rights). Deterministic."""
    atm = round(underlying_price / spec.strike_step) * spec.strike_step
    out = []
    for exp in expiries(spec, today):
        for i in range(-spec.strikes_each_side, spec.strikes_each_side + 1):
            k = atm + i * spec.strike_step
            if k <= 0:
                continue
            for right in ("call", "put"):
                out.append(
                    quote(spec, spec.contract(exp, k, right), underlying_price, today, vol_shift)
                )
    return out
