"""The options part of the risk gate. Fixed rules, a reason code on every rejection.

Checks, in order (the first failing check decides):

1. ``SYMBOL_NOT_ALLOWED``: the underlying is not on the allowlist.
2. ``NO_QUOTE``: a leg has no two-sided quote.
   ``OPTIONS_LEVEL``: the structure needs a higher level than
   ``broker_options_level`` (1 covered calls and cash-secured puts; 2 adds
   long calls and puts; 3 adds spreads; 4 uncovered shorts). Set it to the
   level your broker approved; shadowdesk never exceeds it.
   ``CONTRACT_VALUE_LIMIT``: the underlying value of the largest leg
   (strike x multiplier x contracts, base currency) is over
   ``max_contract_value``. Sizing uses contract value, not lot count.
3. ``EXPIRY_DAY``: a leg expires today (new positions are off on expiry day by default).
4. ``MIN_DAYS_TO_EXPIRY``: a leg expires sooner than ``min_days_to_expiry``.
5. ``ILLIQUID_OPTION``: a leg's bid/ask spread is wider than ``max_spread_pct`` of
   mid, or its open interest (when known) is under ``min_open_interest``.
6. ``NAKED_SHORT_OPTION``: with ``defined_risk_only`` (the default), every short
   call must be covered by a long call of the same expiry or by stock, and every
   short put by a long put of the same expiry or by cash reserved at the strike.
7. ``UNDEFINED_RISK``: the loss at expiry is not bounded (a backstop to 6).
8. ``MAX_LOSS_PER_STRUCTURE``: worst-case loss at expiry, including the premium
   and costs, is over the limit.
9. ``PREMIUM_AT_RISK_LIMIT``: premium paid for long options (open plus this
   trade) is over the limit.
10. ``PORTFOLIO_DELTA_LIMIT`` / ``PORTFOLIO_VEGA_LIMIT``: the book's delta (in
    base-currency notional) or vega (per vol point) after the trade is over the
    limit. A trade that reduces the absolute figure is always allowed.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from datetime import date
from typing import Any

from shadowdesk.options.chain import OptionQuote
from shadowdesk.options.contracts import Structure
from shadowdesk.risk import ConfigError, Reason


@dataclass(frozen=True)
class OptionsRiskConfig:
    defined_risk_only: bool = True
    max_loss_per_structure: float = 500.0
    max_premium_at_risk: float = 1_000.0
    max_portfolio_delta: float = 5_000.0  # base-currency notional
    max_portfolio_vega: float = 100.0  # base currency per vol point
    min_days_to_expiry: int = 7
    no_new_positions_on_expiry_day: bool = True
    max_spread_pct: float = 0.25
    min_open_interest: float = 100.0
    broker_options_level: int = 3
    max_contract_value: float = 25_000.0

    @classmethod
    def from_dict(cls, raw: dict[str, Any] | None) -> OptionsRiskConfig:
        raw = dict(raw or {})
        bad = set(raw) - set(cls.__dataclass_fields__)
        if bad:
            raise ConfigError(f"unknown options risk settings: {sorted(bad)}")
        cfg = cls(**raw)
        if cfg.max_loss_per_structure <= 0 or cfg.max_premium_at_risk < 0:
            raise ConfigError("options loss and premium limits must be positive")
        if cfg.min_days_to_expiry < 0:
            raise ConfigError("min_days_to_expiry cannot be negative")
        return cfg

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class BookGreeks:
    delta: float = 0.0  # base-currency notional
    vega: float = 0.0  # base currency per vol point
    premium_at_risk: float = 0.0


@dataclass(frozen=True)
class OptionsDecision:
    ok: bool
    reason: Reason
    detail: str
    metrics: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "reason": str(self.reason),
            "detail": self.detail,
            "metrics": self.metrics,
        }


def leg_value(q: OptionQuote, price: float) -> float:
    """Value of one unit of underlying's worth of option, in the quote currency."""
    return price * q.underlying_price if q.contract.inverse else price


def structure_metrics(
    s: Structure, quotes: dict[str, OptionQuote], *, fx: float = 1.0, fee_per_contract: float = 0.0
) -> dict[str, Any]:
    """Entry cost, worst-case loss at expiry, premium paid and greeks (base currency)."""
    s0 = next(iter(quotes.values())).underlying_price
    cost = s.stock_quantity * s0
    premium_paid = 0.0
    delta = s.stock_quantity * s0
    vega = 0.0
    fees = 0.0
    for lg in s.legs:
        q = quotes[lg.contract.symbol]
        m = lg.contract.multiplier
        v = leg_value(q, q.mid) * m * lg.quantity
        cost += v
        premium_paid += v
        g = q.greeks
        d = g.delta * s0
        delta += lg.quantity * m * d
        vega += lg.quantity * m * (g.vega * (s0 if lg.contract.inverse else 1.0))
        fees += abs(lg.quantity) * fee_per_contract
    strikes = sorted({lg.contract.strike for lg in s.legs})
    grid = [1e-9, *strikes, strikes[-1] * 1.0001, s0, strikes[-1] * 10]
    pnl = [s.payoff(x) - cost - fees for x in grid]
    worst = -min(pnl)
    call_slope = s.stock_quantity + sum(
        lg.quantity * lg.contract.multiplier for lg in s.legs if lg.contract.right == "call"
    )
    bounded = call_slope >= -1e-9
    reserved = (
        sum(
            -lg.quantity * lg.contract.multiplier * lg.contract.strike
            for lg in s.legs
            if lg.contract.right == "put" and lg.quantity < 0
        )
        if s.cash_secured
        else 0.0
    )
    return {
        "entry_cost": cost * fx,
        "fees": fees * fx,
        "max_loss": worst * fx if bounded else math.inf,
        "bounded": bounded,
        # Net premium paid for the options (0 for a credit structure).
        "premium_paid": max(premium_paid, 0.0) * fx,
        "delta": delta * fx,
        "vega": vega * fx,
        "cash_reserved": reserved * fx,
        "underlying_price": s0,
    }


def naked_shorts(s: Structure) -> list[str]:
    """Short legs not covered within the structure."""
    out = []
    by_exp: dict[tuple[date, str], float] = {}
    for lg in s.legs:
        key = (lg.contract.expiry, lg.contract.right)
        by_exp[key] = by_exp.get(key, 0.0) + lg.quantity * lg.contract.multiplier
    for (exp, right), net in sorted(by_exp.items()):
        if net >= -1e-9:
            continue
        if right == "call" and s.stock_quantity + net >= -1e-9:
            continue
        if right == "put" and s.cash_secured:
            continue
        out.append(f"{-net:g} units of short {right}s expiring {exp} uncovered")
    return out


def options_level(s: Structure) -> int:
    """Approval level a structure needs (FINRA-style levels as brokers use them)."""
    longs = any(lg.quantity > 0 for lg in s.legs)
    shorts = any(lg.quantity < 0 for lg in s.legs)
    if shorts and naked_shorts(s):
        return 4
    if longs and shorts:
        return 3
    if longs:
        return 2
    return 1


def check_structure(
    cfg: OptionsRiskConfig,
    s: Structure,
    quotes: dict[str, OptionQuote],
    today: date,
    book: BookGreeks,
    allowlist: tuple[str, ...],
    *,
    fx: float = 1.0,
    fee_per_contract: float = 0.0,
) -> OptionsDecision:
    def no(reason: Reason, detail: str, m: dict[str, Any] | None = None) -> OptionsDecision:
        return OptionsDecision(False, reason, detail, m or {})

    if s.underlying not in allowlist:
        return no(Reason.SYMBOL_NOT_ALLOWED, f"{s.underlying} is not on the allowlist")
    for lg in s.legs:
        q = quotes.get(lg.contract.symbol)
        if q is None or q.ask <= 0 or q.bid < 0:
            return no(Reason.NO_QUOTE, f"no quote for {lg.contract.symbol}")
    level = options_level(s)
    # Uncovered shorts get their own code below (NAKED_SHORT_OPTION).
    if level > cfg.broker_options_level and not (level == 4 and cfg.defined_risk_only):
        return no(
            Reason.OPTIONS_LEVEL,
            f"{s.name} needs options level {level}; broker level is {cfg.broker_options_level}",
        )
    value = max(
        abs(lg.quantity) * lg.contract.multiplier * lg.contract.strike * fx for lg in s.legs
    )
    if value > cfg.max_contract_value:
        return no(
            Reason.CONTRACT_VALUE_LIMIT,
            f"contract value {value:,.0f} > {cfg.max_contract_value:,.0f}",
        )
    dtes = [lg.contract.days_to_expiry(today) for lg in s.legs]
    if cfg.no_new_positions_on_expiry_day and min(dtes) <= 0:
        return no(Reason.EXPIRY_DAY, "a leg expires today")
    if min(dtes) < cfg.min_days_to_expiry:
        return no(
            Reason.MIN_DAYS_TO_EXPIRY, f"{min(dtes)} days to expiry < {cfg.min_days_to_expiry}"
        )
    for lg in s.legs:
        q = quotes[lg.contract.symbol]
        if q.bid <= 0 or q.spread_pct > cfg.max_spread_pct:
            return no(
                Reason.ILLIQUID_OPTION,
                f"{lg.contract.symbol} spread {q.spread_pct:.0%} of mid > {cfg.max_spread_pct:.0%}",
            )
        if q.open_interest is not None and q.open_interest < cfg.min_open_interest:
            return no(
                Reason.ILLIQUID_OPTION,
                f"{lg.contract.symbol} open interest {q.open_interest:g} < "
                f"{cfg.min_open_interest:g}",
            )
    m = structure_metrics(s, quotes, fx=fx, fee_per_contract=fee_per_contract)
    if cfg.defined_risk_only:
        naked = naked_shorts(s)
        if naked:
            return no(Reason.NAKED_SHORT_OPTION, "; ".join(naked), m)
        if not m["bounded"]:
            return no(Reason.UNDEFINED_RISK, "loss is unbounded if the underlying rises", m)
    if m["max_loss"] > cfg.max_loss_per_structure:
        return no(
            Reason.MAX_LOSS_PER_STRUCTURE,
            f"worst case {m['max_loss']:,.2f} > {cfg.max_loss_per_structure:,.2f}",
            m,
        )
    prem = book.premium_at_risk + m["premium_paid"]
    if m["premium_paid"] > 0 and prem > cfg.max_premium_at_risk:
        return no(
            Reason.PREMIUM_AT_RISK_LIMIT,
            f"premium at risk {prem:,.2f} > {cfg.max_premium_at_risk:,.2f}",
            m,
        )
    nd, nv = book.delta + m["delta"], book.vega + m["vega"]
    if abs(nd) > cfg.max_portfolio_delta and abs(nd) > abs(book.delta):
        return no(
            Reason.PORTFOLIO_DELTA_LIMIT, f"delta {nd:,.0f} > {cfg.max_portfolio_delta:,.0f}", m
        )
    if abs(nv) > cfg.max_portfolio_vega and abs(nv) > abs(book.vega):
        return no(Reason.PORTFOLIO_VEGA_LIMIT, f"vega {nv:,.1f} > {cfg.max_portfolio_vega:,.1f}", m)
    return OptionsDecision(True, Reason.OK, "within every options limit", m)
