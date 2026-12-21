"""Strategy templates: build a multi-leg :class:`Structure` from a chain.

Strikes are picked by target delta (absolute value) on one expiry, the first
expiry at least ``min_dte`` days out. Every template returns a structure for
one unit (``contracts`` contracts per leg); the gate sizes and checks it.

Templates: covered call, cash-secured put, vertical spreads (bull put, bear
call, bull call, bear put), iron condor and protective put. Only the
defined-risk ones pass the default gate; covered calls and cash-secured puts
are defined-risk because the stock or the cash covers the short leg.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Any

from shadowdesk.options.chain import OptionQuote
from shadowdesk.options.contracts import Leg, Structure


class TemplateError(ValueError):
    pass


def pick_expiry(chain: list[OptionQuote], today: date, min_dte: int, max_dte: int) -> date:
    exps = sorted(
        {q.contract.expiry for q in chain if min_dte <= q.contract.days_to_expiry(today) <= max_dte}
    )
    if not exps:
        raise TemplateError(f"no expiry between {min_dte} and {max_dte} days")
    return exps[0]


def by_delta(chain: list[OptionQuote], expiry: date, right: str, target: float) -> OptionQuote:
    cands = [
        q for q in chain if q.contract.expiry == expiry and q.contract.right == right and q.mid > 0
    ]
    if not cands:
        raise TemplateError(f"no {right}s quoted for {expiry}")
    return min(cands, key=lambda q: (abs(abs(q.greeks.delta) - target), q.contract.strike))


def by_strike(chain: list[OptionQuote], expiry: date, right: str, strike: float) -> OptionQuote:
    for q in chain:
        c = q.contract
        if c.expiry == expiry and c.right == right and abs(c.strike - strike) < 1e-9:
            return q
    raise TemplateError(f"no {right} at strike {strike:g} for {expiry}")


def _width_strike(short: OptionQuote, width: float, right: str) -> float:
    k = short.contract.strike
    return k - width if right == "put" else k + width


def vertical(
    chain: list[OptionQuote],
    today: date,
    *,
    kind: str,
    short_delta: float = 0.25,
    long_delta: float = 0.40,
    width: float | None = None,
    contracts: float = 1,
    min_dte: int = 7,
    max_dte: int = 60,
) -> Structure:
    """``bull_put`` and ``bear_call`` are credit spreads (sell ``short_delta``,
    buy ``width`` further out); ``bull_call`` and ``bear_put`` are debit
    spreads (buy ``long_delta``, sell ``width`` further out)."""
    exp = pick_expiry(chain, today, min_dte, max_dte)
    right = {"bull_put": "put", "bear_call": "call", "bull_call": "call", "bear_put": "put"}.get(
        kind
    )
    if right is None:
        raise TemplateError(f"unknown vertical {kind!r}")
    credit = kind in ("bull_put", "bear_call")
    first = by_delta(chain, exp, right, short_delta if credit else long_delta)
    if width is None:
        raise TemplateError("vertical spreads need a width (strike distance)")
    away = width if credit else -width
    far_strike = _width_strike(first, away, right)
    second = by_strike(chain, exp, right, far_strike)
    legs = (
        (Leg(first.contract, -contracts), Leg(second.contract, contracts))
        if credit
        else (Leg(first.contract, contracts), Leg(second.contract, -contracts))
    )
    return Structure(kind, legs, meta={"template": kind, "width": width})


def iron_condor(
    chain: list[OptionQuote],
    today: date,
    *,
    short_delta: float = 0.20,
    width: float | None = None,
    contracts: float = 1,
    min_dte: int = 7,
    max_dte: int = 60,
) -> Structure:
    if width is None:
        raise TemplateError("an iron condor needs a width (strike distance of each wing)")
    put = vertical(
        chain,
        today,
        kind="bull_put",
        short_delta=short_delta,
        width=width,
        contracts=contracts,
        min_dte=min_dte,
        max_dte=max_dte,
    )
    call = vertical(
        chain,
        today,
        kind="bear_call",
        short_delta=short_delta,
        width=width,
        contracts=contracts,
        min_dte=min_dte,
        max_dte=max_dte,
    )
    return Structure(
        "iron_condor", put.legs + call.legs, meta={"template": "iron_condor", "width": width}
    )


def covered_call(
    chain: list[OptionQuote],
    today: date,
    *,
    short_delta: float = 0.25,
    contracts: float = 1,
    min_dte: int = 7,
    max_dte: int = 60,
    buy_stock: bool = True,
) -> Structure:
    exp = pick_expiry(chain, today, min_dte, max_dte)
    q = by_delta(chain, exp, "call", short_delta)
    stock = contracts * q.contract.multiplier if buy_stock else 0.0
    return Structure(
        "covered_call",
        (Leg(q.contract, -contracts),),
        stock_quantity=stock,
        meta={"template": "covered_call", "covered_by_held_stock": not buy_stock},
    )


def cash_secured_put(
    chain: list[OptionQuote],
    today: date,
    *,
    short_delta: float = 0.25,
    contracts: float = 1,
    min_dte: int = 7,
    max_dte: int = 60,
) -> Structure:
    exp = pick_expiry(chain, today, min_dte, max_dte)
    q = by_delta(chain, exp, "put", short_delta)
    return Structure(
        "cash_secured_put",
        (Leg(q.contract, -contracts),),
        cash_secured=True,
        meta={"template": "cash_secured_put"},
    )


def protective_put(
    chain: list[OptionQuote],
    today: date,
    *,
    long_delta: float = 0.30,
    contracts: float = 1,
    min_dte: int = 7,
    max_dte: int = 60,
    buy_stock: bool = True,
) -> Structure:
    exp = pick_expiry(chain, today, min_dte, max_dte)
    q = by_delta(chain, exp, "put", long_delta)
    stock = contracts * q.contract.multiplier if buy_stock else 0.0
    return Structure(
        "protective_put",
        (Leg(q.contract, contracts),),
        stock_quantity=stock,
        meta={"template": "protective_put"},
    )


TEMPLATES: dict[str, Callable[..., Structure]] = {
    "iron_condor": iron_condor,
    "covered_call": covered_call,
    "cash_secured_put": cash_secured_put,
    "protective_put": protective_put,
    "bull_put": lambda ch, d, **kw: vertical(ch, d, kind="bull_put", **kw),
    "bear_call": lambda ch, d, **kw: vertical(ch, d, kind="bear_call", **kw),
    "bull_call": lambda ch, d, **kw: vertical(ch, d, kind="bull_call", **kw),
    "bear_put": lambda ch, d, **kw: vertical(ch, d, kind="bear_put", **kw),
}


def build(name: str, chain: list[OptionQuote], today: date, params: dict[str, Any]) -> Structure:
    fn = TEMPLATES.get(name)
    if fn is None:
        raise TemplateError(f"unknown template {name!r}; one of {sorted(TEMPLATES)}")
    return fn(chain, today, **params)
