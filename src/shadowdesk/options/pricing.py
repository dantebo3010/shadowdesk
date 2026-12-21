"""Option pricing and greeks in pure Python.

* :func:`black_scholes` prices European options on a spot underlying with a
  continuous dividend (or carry) yield ``q``: equity and index options.
* :func:`black76` prices European options on a forward or future: futures
  options and crypto options quoted against a futures/forward price.
* :func:`inverse_black76` handles inverse (coin-settled) options such as
  Deribit's BTC and ETH options: the payoff is paid in the coin, so the price
  in coin is the Black-76 USD price divided by the forward.
* :func:`implied_vol` solves for volatility by bracketed bisection with a
  Newton step where it is safe.

Greeks are per one unit of underlying (multiply by the contract multiplier
and quantity for a position). Theta is per calendar day, vega per one
volatility point (0.01), both as traders usually quote them.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

SQRT_2PI = math.sqrt(2 * math.pi)


def norm_pdf(x: float) -> float:
    return math.exp(-0.5 * x * x) / SQRT_2PI


def norm_cdf(x: float) -> float:
    return 0.5 * math.erfc(-x / math.sqrt(2))


@dataclass(frozen=True)
class Greeks:
    price: float
    delta: float
    gamma: float
    vega: float  # per 1 vol point (0.01)
    theta: float  # per calendar day
    rho: float = 0.0

    def scaled(self, k: float) -> Greeks:
        return Greeks(
            *(v * k for v in (self.price, self.delta, self.gamma, self.vega, self.theta, self.rho))
        )

    def to_dict(self) -> dict[str, float]:
        return asdict(self)


def _check(right: str, s: float, k: float) -> str:
    r = right.lower()[:1]
    if r not in ("c", "p"):
        raise ValueError(f"right must be call or put, not {right!r}")
    if s <= 0 or k <= 0:
        raise ValueError("prices and strikes must be positive")
    return r


def _intrinsic(r: str, s: float, k: float) -> float:
    return max(s - k, 0.0) if r == "c" else max(k - s, 0.0)


def black_scholes(
    right: str, s: float, k: float, t: float, vol: float, rate: float = 0.0, div: float = 0.0
) -> Greeks:
    """Black-Scholes-Merton price and greeks. ``t`` in years."""
    r = _check(right, s, k)
    if t <= 0 or vol <= 0:
        fwd_disc = s * math.exp(-div * max(t, 0)) - k * math.exp(-rate * max(t, 0))
        price = max(fwd_disc, 0.0) if r == "c" else max(-fwd_disc, 0.0)
        itm = (s > k) if r == "c" else (s < k)
        delta = (1.0 if r == "c" else -1.0) if itm else 0.0
        return Greeks(price, delta, 0.0, 0.0, 0.0)
    sq = vol * math.sqrt(t)
    d1 = (math.log(s / k) + (rate - div + 0.5 * vol * vol) * t) / sq
    d2 = d1 - sq
    dq, dr = math.exp(-div * t), math.exp(-rate * t)
    pdf = norm_pdf(d1)
    gamma = dq * pdf / (s * sq)
    vega = s * dq * pdf * math.sqrt(t) / 100
    if r == "c":
        price = s * dq * norm_cdf(d1) - k * dr * norm_cdf(d2)
        delta = dq * norm_cdf(d1)
        theta = (
            -s * dq * pdf * vol / (2 * math.sqrt(t))
            - rate * k * dr * norm_cdf(d2)
            + div * s * dq * norm_cdf(d1)
        )
        rho = k * t * dr * norm_cdf(d2) / 100
    else:
        price = k * dr * norm_cdf(-d2) - s * dq * norm_cdf(-d1)
        delta = -dq * norm_cdf(-d1)
        theta = (
            -s * dq * pdf * vol / (2 * math.sqrt(t))
            + rate * k * dr * norm_cdf(-d2)
            - div * s * dq * norm_cdf(-d1)
        )
        rho = -k * t * dr * norm_cdf(-d2) / 100
    return Greeks(price, delta, gamma, vega, theta / 365, rho)


def black76(right: str, f: float, k: float, t: float, vol: float, rate: float = 0.0) -> Greeks:
    """Black-76 price and greeks on a forward ``f``. Delta is with respect to ``f``."""
    r = _check(right, f, k)
    dr = math.exp(-rate * max(t, 0.0))
    if t <= 0 or vol <= 0:
        price = dr * _intrinsic(r, f, k)
        itm = (f > k) if r == "c" else (f < k)
        return Greeks(price, ((1.0 if r == "c" else -1.0) * dr) if itm else 0.0, 0.0, 0.0, 0.0)
    sq = vol * math.sqrt(t)
    d1 = (math.log(f / k) + 0.5 * vol * vol * t) / sq
    d2 = d1 - sq
    pdf = norm_pdf(d1)
    gamma = dr * pdf / (f * sq)
    vega = f * dr * pdf * math.sqrt(t) / 100
    if r == "c":
        price = dr * (f * norm_cdf(d1) - k * norm_cdf(d2))
        delta = dr * norm_cdf(d1)
    else:
        price = dr * (k * norm_cdf(-d2) - f * norm_cdf(-d1))
        delta = -dr * norm_cdf(-d1)
    theta = -f * dr * pdf * vol / (2 * math.sqrt(t)) + rate * price
    return Greeks(price, delta, gamma, vega, theta / 365, -t * price / 100)


def inverse_black76(
    right: str, f: float, k: float, t: float, vol: float, rate: float = 0.0
) -> Greeks:
    """Inverse (coin-settled) option, as on Deribit: premium and payoff in the coin.

    ``price`` is in coin per one coin of notional. ``delta`` is the
    premium-adjusted delta in coin: the Black-76 delta minus the coin price,
    because the premium itself is held in the coin. Gamma, vega and theta are
    the Black-76 values converted to coin at ``f``.
    """
    g = black76(right, f, k, t, vol, rate)
    price_coin = g.price / f
    return Greeks(price_coin, g.delta - price_coin, g.gamma, g.vega / f, g.theta / f, g.rho / f)


def price_option(
    model: str,
    right: str,
    underlying: float,
    k: float,
    t: float,
    vol: float,
    rate: float = 0.0,
    div: float = 0.0,
) -> Greeks:
    if model == "black_scholes":
        return black_scholes(right, underlying, k, t, vol, rate, div)
    if model == "black76":
        return black76(right, underlying, k, t, vol, rate)
    if model == "inverse_black76":
        return inverse_black76(right, underlying, k, t, vol, rate)
    raise ValueError(f"unknown pricing model {model!r}")


class ImpliedVolError(ValueError):
    pass


def implied_vol(
    price: float,
    model: str,
    right: str,
    underlying: float,
    k: float,
    t: float,
    rate: float = 0.0,
    div: float = 0.0,
    *,
    lo: float = 1e-4,
    hi: float = 5.0,
    tol: float = 1e-8,
    max_iter: int = 200,
) -> float:
    """Volatility that reproduces ``price`` (same units as the model's price)."""
    if t <= 0:
        raise ImpliedVolError("no implied volatility at or after expiry")

    def f(v: float) -> float:
        return price_option(model, right, underlying, k, t, v, rate, div).price - price

    flo, fhi = f(lo), f(hi)
    if flo > 0 or fhi < 0:
        raise ImpliedVolError(f"price {price:g} is outside the no-arbitrage range for this option")
    v = 0.5 * (lo + hi)
    for _ in range(max_iter):
        fv = f(v)
        if abs(fv) < tol:
            return v
        if fv > 0:
            hi = v
        else:
            lo = v
        vega = price_option(model, right, underlying, k, t, v, rate, div).vega * 100
        step = v - fv / vega if vega > 1e-12 else None
        v = step if step is not None and lo < step < hi else 0.5 * (lo + hi)
    return v
