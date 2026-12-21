"""The risk engine: a fixed, deterministic hard gate configured in YAML.

The model never decides what is allowed. It proposes; this module checks each
order against fixed limits and returns ``accept``, ``resize`` or ``reject``
with a reason code. The same inputs always give the same answer.

Checks, in order (the first failing check decides):

1. ``SYMBOL_NOT_ALLOWED``: symbol is not on the allowlist.
2. ``INVALID_ORDER``: non-positive or non-finite quantity, or no price.
3. ``LIMIT_ORDERS_ONLY``: a market order (or a limit order without a usable
   price) for a venue on ``limit_only_venues`` (NSE and BSE by default:
   NSE does not permit market orders from algos; see docs/regulatory.md).
   ``OUTSIDE_TRADING_HOURS``: the venue's window is closed.
4. ``KILL_SWITCH_DRAWDOWN``: the drawdown kill switch has tripped (orders
   that only reduce a position are still allowed, so you can flatten).
5. ``DAILY_LOSS_LIMIT``: today's loss is over the limit (same exception).
6. ``ORDER_RATE_LIMIT``: more than ``max_orders_per_second`` in one second.
   The default is 2 and config cannot raise it above :data:`HARD_MAX_OPS`
   (5), well under the 10 orders per second at which India's retail algo
   rules require exchange registration.
7. ``SHORTING_DISABLED``: the order would leave a short position.
8. ``ORDER_NOTIONAL_LIMIT``: the order is bigger than ``max_order_notional``.
9. ``POSITION_LIMIT``: the position after the order is over its cap.
10. ``GROSS_EXPOSURE_LIMIT`` / ``NET_EXPOSURE_LIMIT``: book totals.
11. ``LEVERAGE_LIMIT``: gross exposure divided by equity.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import yaml

from shadowdesk.models import OrderProposal, OrderType, Side


class Reason(StrEnum):
    OK = "OK"
    INVALID_ORDER = "INVALID_ORDER"
    LIMIT_ORDERS_ONLY = "LIMIT_ORDERS_ONLY"
    LIMIT_NOT_REACHED = "LIMIT_NOT_REACHED"
    SYMBOL_NOT_ALLOWED = "SYMBOL_NOT_ALLOWED"
    OUTSIDE_TRADING_HOURS = "OUTSIDE_TRADING_HOURS"
    KILL_SWITCH_DRAWDOWN = "KILL_SWITCH_DRAWDOWN"
    DAILY_LOSS_LIMIT = "DAILY_LOSS_LIMIT"
    ORDER_RATE_LIMIT = "ORDER_RATE_LIMIT"
    SHORTING_DISABLED = "SHORTING_DISABLED"
    ORDER_NOTIONAL_LIMIT = "ORDER_NOTIONAL_LIMIT"
    POSITION_LIMIT = "POSITION_LIMIT"
    GROSS_EXPOSURE_LIMIT = "GROSS_EXPOSURE_LIMIT"
    NET_EXPOSURE_LIMIT = "NET_EXPOSURE_LIMIT"
    LEVERAGE_LIMIT = "LEVERAGE_LIMIT"
    # Set by overlays in shadowdesk.gate, listed here so every code is in one place.
    EVENT_RISK_BLOCK = "EVENT_RISK_BLOCK"
    EVENT_RISK_REDUCED = "EVENT_RISK_REDUCED"
    HUMAN_SIGNOFF_REQUIRED = "HUMAN_SIGNOFF_REQUIRED"
    SIGNOFF_DENIED = "SIGNOFF_DENIED"
    BELOW_MIN_NOTIONAL = "BELOW_MIN_NOTIONAL"
    # Options (shadowdesk.options.risk).
    NAKED_SHORT_OPTION = "NAKED_SHORT_OPTION"
    UNDEFINED_RISK = "UNDEFINED_RISK"
    MAX_LOSS_PER_STRUCTURE = "MAX_LOSS_PER_STRUCTURE"
    PREMIUM_AT_RISK_LIMIT = "PREMIUM_AT_RISK_LIMIT"
    PORTFOLIO_DELTA_LIMIT = "PORTFOLIO_DELTA_LIMIT"
    PORTFOLIO_VEGA_LIMIT = "PORTFOLIO_VEGA_LIMIT"
    MIN_DAYS_TO_EXPIRY = "MIN_DAYS_TO_EXPIRY"
    EXPIRY_DAY = "EXPIRY_DAY"
    ILLIQUID_OPTION = "ILLIQUID_OPTION"
    NO_QUOTE = "NO_QUOTE"
    OPTIONS_LEVEL = "OPTIONS_LEVEL"
    CONTRACT_VALUE_LIMIT = "CONTRACT_VALUE_LIMIT"
    DATA_VENUE_MISMATCH = "DATA_VENUE_MISMATCH"


REASON_TEXT: dict[Reason, str] = {
    Reason.OK: "Within every limit.",
    Reason.INVALID_ORDER: "The order has no usable quantity or price.",
    Reason.LIMIT_ORDERS_ONLY: (
        "This venue takes limit orders only from algos; market orders are rejected "
        "(see docs/regulatory.md)."
    ),
    Reason.LIMIT_NOT_REACHED: "The limit price was not reached, so the order did not fill.",
    Reason.SYMBOL_NOT_ALLOWED: "The symbol is not on the allowlist.",
    Reason.OUTSIDE_TRADING_HOURS: "The venue's trading window is closed.",
    Reason.KILL_SWITCH_DRAWDOWN: "The drawdown kill switch has tripped; only reducing orders pass.",
    Reason.DAILY_LOSS_LIMIT: "Today's loss is over the daily limit; only reducing orders pass.",
    Reason.ORDER_RATE_LIMIT: "Too many orders in one second.",
    Reason.SHORTING_DISABLED: "Shorting is disabled; the order would leave a short position.",
    Reason.ORDER_NOTIONAL_LIMIT: "The order's value is over the per-order limit.",
    Reason.POSITION_LIMIT: "The position after this order would be over its limit.",
    Reason.GROSS_EXPOSURE_LIMIT: "Gross exposure after this order would be over its limit.",
    Reason.NET_EXPOSURE_LIMIT: "Net exposure after this order would be over its limit.",
    Reason.LEVERAGE_LIMIT: "Leverage after this order would be over its limit.",
    Reason.EVENT_RISK_BLOCK: "A scheduled high-impact event is too close; new exposure is blocked.",
    Reason.EVENT_RISK_REDUCED: "A scheduled high-impact event is near; the order was cut.",
    Reason.HUMAN_SIGNOFF_REQUIRED: "The order needs a person's sign-off before it could go ahead.",
    Reason.SIGNOFF_DENIED: "The sign-off gate refused the order.",
    Reason.BELOW_MIN_NOTIONAL: "The order is too small to be worth placing.",
    Reason.NAKED_SHORT_OPTION: (
        "A short option leg is not covered by a long option, stock or reserved cash."
    ),
    Reason.UNDEFINED_RISK: "The structure's loss is not bounded.",
    Reason.MAX_LOSS_PER_STRUCTURE: "The structure's worst-case loss is over the limit.",
    Reason.PREMIUM_AT_RISK_LIMIT: "Premium paid for options would be over the limit.",
    Reason.PORTFOLIO_DELTA_LIMIT: "Portfolio delta after this trade would be over its limit.",
    Reason.PORTFOLIO_VEGA_LIMIT: "Portfolio vega after this trade would be over its limit.",
    Reason.MIN_DAYS_TO_EXPIRY: "The option expires too soon for a new position.",
    Reason.EXPIRY_DAY: "No new option positions on expiry day.",
    Reason.ILLIQUID_OPTION: "The option's spread is too wide or its open interest too low.",
    Reason.NO_QUOTE: "There is no usable quote for a leg.",
    Reason.OPTIONS_LEVEL: "The structure needs a higher broker options approval level.",
    Reason.CONTRACT_VALUE_LIMIT: "The contracts' underlying value is over the limit.",
    Reason.DATA_VENUE_MISMATCH: ("The data venue's terms require orders to go to the same venue."),
}

#: Orders per second that no config can exceed. India's retail algo rules
#: require exchange registration above 10 OPS; 5 leaves room for retries.
HARD_MAX_OPS = 5.0
DEFAULT_OPS = 2.0
DEFAULT_LIMIT_ONLY_VENUES = ("nse", "bse")

WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class TradingHours:
    """When a venue is open. ``always`` means 24/7 (crypto)."""

    always: bool = True
    timezone: str = "UTC"
    days: tuple[int, ...] = (0, 1, 2, 3, 4, 5, 6)
    windows: tuple[tuple[time, time], ...] = ()

    @classmethod
    def parse(cls, raw: Any) -> TradingHours:
        if raw in (None, "always", "24/7"):
            return cls()
        if not isinstance(raw, dict):
            raise ConfigError(f"trading_hours entry must be 'always' or a mapping, got {raw!r}")
        tz = str(raw.get("timezone", "UTC"))
        ZoneInfo(tz)  # fail early on a bad name
        days_raw = raw.get("days", ["mon", "tue", "wed", "thu", "fri"])
        try:
            days = tuple(WEEKDAYS.index(str(d).lower()[:3]) for d in days_raw)
        except ValueError as exc:
            raise ConfigError(f"bad weekday in {days_raw!r}") from exc
        windows = []
        for w in raw.get("windows", []):
            start, end = (time.fromisoformat(str(x)) for x in w)
            windows.append((start, end))
        if not windows:
            raise ConfigError("trading_hours needs at least one window, or 'always'")
        return cls(False, tz, days, tuple(windows))

    def is_open(self, at: datetime) -> bool:
        if self.always:
            return True
        local = at.astimezone(ZoneInfo(self.timezone))
        if local.weekday() not in self.days:
            return False
        t = local.time()
        return any(start <= t <= end for start, end in self.windows)


@dataclass(frozen=True)
class RiskConfig:
    max_position_notional: dict[str, float] = field(default_factory=lambda: {"default": 10_000.0})
    max_gross_exposure: float | None = None
    max_net_exposure: float | None = None
    max_leverage: float = 1.0
    allow_short: bool = False
    max_order_notional: float = 5_000.0
    min_order_notional: float = 0.0
    daily_loss_limit: float = 0.05
    max_drawdown: float = 0.20
    max_orders_per_second: float = DEFAULT_OPS
    symbol_allowlist: tuple[str, ...] = ()
    limit_only_venues: tuple[str, ...] = DEFAULT_LIMIT_ONLY_VENUES
    trading_hours: dict[str, TradingHours] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> RiskConfig:
        known = {
            "max_position_notional",
            "max_gross_exposure",
            "max_net_exposure",
            "max_leverage",
            "allow_short",
            "max_order_notional",
            "min_order_notional",
            "daily_loss_limit",
            "max_drawdown",
            "max_orders_per_second",
            "symbol_allowlist",
            "trading_hours",
            "limit_only_venues",
        }
        unknown = set(raw) - known
        if unknown:
            raise ConfigError(f"unknown risk settings: {sorted(unknown)}")
        mpn = raw.get("max_position_notional", {"default": 10_000.0})
        if isinstance(mpn, int | float):
            mpn = {"default": float(mpn)}
        cfg = cls(
            max_position_notional={str(k): float(v) for k, v in mpn.items()},
            max_gross_exposure=_opt_float(raw.get("max_gross_exposure")),
            max_net_exposure=_opt_float(raw.get("max_net_exposure")),
            max_leverage=float(raw.get("max_leverage", 1.0)),
            allow_short=bool(raw.get("allow_short", False)),
            max_order_notional=float(raw.get("max_order_notional", 5_000.0)),
            min_order_notional=float(raw.get("min_order_notional", 0.0)),
            daily_loss_limit=float(raw.get("daily_loss_limit", 0.05)),
            max_drawdown=float(raw.get("max_drawdown", 0.20)),
            max_orders_per_second=float(raw.get("max_orders_per_second", DEFAULT_OPS)),
            symbol_allowlist=tuple(str(s) for s in raw.get("symbol_allowlist", [])),
            limit_only_venues=tuple(
                str(v).lower() for v in raw.get("limit_only_venues", DEFAULT_LIMIT_ONLY_VENUES)
            ),
            trading_hours={
                str(k): TradingHours.parse(v) for k, v in (raw.get("trading_hours") or {}).items()
            },
        )
        cfg.validate()
        return cfg

    @classmethod
    def load(cls, path: str | Path) -> RiskConfig:
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        if "risk" in raw and isinstance(raw["risk"], dict):
            raw = raw["risk"]
        return cls.from_dict(raw)

    def validate(self) -> None:
        if not self.symbol_allowlist:
            raise ConfigError("symbol_allowlist must name at least one symbol")
        if self.max_leverage <= 0:
            raise ConfigError("max_leverage must be positive")
        if not 0 < self.max_orders_per_second <= HARD_MAX_OPS:
            raise ConfigError(
                f"max_orders_per_second must be above 0 and at most {HARD_MAX_OPS:g}; the "
                "ceiling is fixed in code and config cannot raise it (see docs/regulatory.md)"
            )
        missing_ll = {"nse", "bse"} - set(self.limit_only_venues)
        if missing_ll:
            raise ConfigError(
                f"limit_only_venues must keep {sorted(missing_ll)}: simulated Indian exchange "
                "orders are limit orders only (see docs/regulatory.md)"
            )
        if not 0 < self.max_drawdown < 1:
            raise ConfigError("max_drawdown is a fraction of peak equity, between 0 and 1")
        if not 0 < self.daily_loss_limit < 1:
            raise ConfigError("daily_loss_limit is a fraction of equity, between 0 and 1")
        if self.max_order_notional <= 0:
            raise ConfigError("max_order_notional must be positive")
        if "default" not in self.max_position_notional:
            raise ConfigError("max_position_notional needs a 'default' entry")

    def position_cap(self, symbol: str) -> float:
        return self.max_position_notional.get(symbol, self.max_position_notional["default"])

    def to_dict(self) -> dict[str, Any]:
        return {
            "max_position_notional": dict(self.max_position_notional),
            "max_gross_exposure": self.max_gross_exposure,
            "max_net_exposure": self.max_net_exposure,
            "max_leverage": self.max_leverage,
            "allow_short": self.allow_short,
            "max_order_notional": self.max_order_notional,
            "min_order_notional": self.min_order_notional,
            "daily_loss_limit": self.daily_loss_limit,
            "max_drawdown": self.max_drawdown,
            "max_orders_per_second": self.max_orders_per_second,
            "symbol_allowlist": list(self.symbol_allowlist),
            "limit_only_venues": list(self.limit_only_venues),
            "trading_hours": {
                k: (
                    "always"
                    if v.always
                    else {
                        "timezone": v.timezone,
                        "days": [WEEKDAYS[d] for d in v.days],
                        "windows": [
                            [a.isoformat("minutes"), b.isoformat("minutes")] for a, b in v.windows
                        ],
                    }
                )
                for k, v in self.trading_hours.items()
            },
        }


def _opt_float(v: Any) -> float | None:
    return None if v is None else float(v)


@dataclass(frozen=True)
class BookView:
    """What the risk engine needs to know about the book at decision time."""

    equity: float
    positions: dict[str, float]  # symbol -> signed quantity
    prices: dict[str, float]  # symbol -> latest price
    day_start_equity: float
    peak_equity: float
    fx: dict[str, float] = field(default_factory=dict)  # symbol currency -> base

    def position_value(self, symbol: str) -> float:
        return self.positions.get(symbol, 0.0) * self.prices.get(symbol, 0.0)

    def gross(self) -> float:
        return sum(abs(q * self.prices.get(s, 0.0)) for s, q in self.positions.items())

    def net(self) -> float:
        return sum(q * self.prices.get(s, 0.0) for s, q in self.positions.items())


@dataclass(frozen=True)
class RiskDecision:
    outcome: str  # "accept" | "reject"
    reason: Reason
    detail: str
    quantity: float

    @property
    def accepted(self) -> bool:
        return self.outcome == "accept"

    def to_dict(self) -> dict[str, Any]:
        return {
            "outcome": self.outcome,
            "reason": self.reason.value,
            "detail": self.detail,
            "quantity": self.quantity,
        }


def _reject(reason: Reason, detail: str = "") -> RiskDecision:
    return RiskDecision("reject", reason, detail or REASON_TEXT[reason], 0.0)


class RiskEngine:
    """Stateful only in two ways: the order-rate window and the kill-switch latch."""

    def __init__(self, config: RiskConfig, venue_of: dict[str, str] | None = None) -> None:
        self.config = config
        self.venue_of = venue_of or {}
        self._recent: deque[datetime] = deque()
        self.kill_switch = False

    def trip_kill_switch(self) -> None:
        self.kill_switch = True

    def reset_kill_switch(self) -> None:
        self.kill_switch = False

    def drawdown(self, book: BookView) -> float:
        if book.peak_equity <= 0:
            return 0.0
        return max(0.0, 1.0 - book.equity / book.peak_equity)

    def update_kill_switch(self, book: BookView) -> bool:
        """Trip the latch if drawdown is over the limit. Returns True if it just tripped."""
        if not self.kill_switch and self.drawdown(book) >= self.config.max_drawdown:
            self.kill_switch = True
            return True
        return False

    def _reduces(self, order: OrderProposal, book: BookView) -> bool:
        pos = book.positions.get(order.symbol, 0.0)
        signed = order.quantity if order.side is Side.BUY else -order.quantity
        after = pos + signed
        return abs(after) < abs(pos) - 1e-12 and (
            pos == 0 or math.copysign(1, after) == math.copysign(1, pos) or after == 0
        )

    def check(self, order: OrderProposal, book: BookView, now: datetime) -> RiskDecision:
        cfg = self.config
        price = book.prices.get(order.symbol)
        if order.symbol not in cfg.symbol_allowlist:
            return _reject(Reason.SYMBOL_NOT_ALLOWED, f"{order.symbol} is not on the allowlist")
        if not (math.isfinite(order.quantity) and order.quantity > 0) or not price or price <= 0:
            return _reject(Reason.INVALID_ORDER)
        venue = self.venue_of.get(order.symbol, "default")
        if venue.lower() in cfg.limit_only_venues:
            if order.order_type is not OrderType.LIMIT:
                return _reject(
                    Reason.LIMIT_ORDERS_ONLY,
                    f"{venue} takes limit orders only; this was a market order",
                )
            if (
                not order.limit_price
                or not math.isfinite(order.limit_price)
                or order.limit_price <= 0
            ):
                return _reject(Reason.LIMIT_ORDERS_ONLY, "a limit order needs a positive price")
        hours = cfg.trading_hours.get(venue) or cfg.trading_hours.get("default") or TradingHours()
        if not hours.is_open(now):
            return _reject(Reason.OUTSIDE_TRADING_HOURS, f"{venue} is closed at {now.isoformat()}")
        reduces = self._reduces(order, book)
        if self.kill_switch and not reduces:
            return _reject(Reason.KILL_SWITCH_DRAWDOWN)
        if book.day_start_equity > 0:
            day_loss = 1.0 - book.equity / book.day_start_equity
            if day_loss >= cfg.daily_loss_limit and not reduces:
                return _reject(
                    Reason.DAILY_LOSS_LIMIT,
                    f"down {day_loss:.2%} today; limit {cfg.daily_loss_limit:.2%}",
                )
        # Order rate: a sliding one-second window over the decision clock.
        window_start = now - timedelta(seconds=1)
        while self._recent and self._recent[0] <= window_start:
            self._recent.popleft()
        if len(self._recent) + 1 > cfg.max_orders_per_second:
            return _reject(
                Reason.ORDER_RATE_LIMIT, f"cap is {cfg.max_orders_per_second:g} orders per second"
            )

        signed = order.quantity if order.side is Side.BUY else -order.quantity
        pos_after = book.positions.get(order.symbol, 0.0) + signed
        if pos_after < -1e-12 and not cfg.allow_short:
            return _reject(Reason.SHORTING_DISABLED)
        # Worst case for a buy limit above the market is the limit price.
        limit_base = (order.limit_price or 0.0) * book.fx.get(order.symbol, 1.0)
        ref = max(price, limit_base) if (order.limit_price and order.side is Side.BUY) else price
        notional = order.quantity * ref
        if notional > cfg.max_order_notional + 1e-9:
            return _reject(
                Reason.ORDER_NOTIONAL_LIMIT,
                f"order value {notional:,.2f} > limit {cfg.max_order_notional:,.2f}",
            )
        if notional < cfg.min_order_notional and not reduces:
            return _reject(Reason.BELOW_MIN_NOTIONAL)
        if not reduces:
            pos_value_after = abs(pos_after * price)
            cap = cfg.position_cap(order.symbol)
            if pos_value_after > cap + 1e-9:
                return _reject(
                    Reason.POSITION_LIMIT,
                    f"{order.symbol} would be {pos_value_after:,.2f} > cap {cap:,.2f}",
                )
            positions_after = dict(book.positions)
            positions_after[order.symbol] = pos_after
            after = BookView(
                book.equity,
                positions_after,
                book.prices,
                book.day_start_equity,
                book.peak_equity,
                book.fx,
            )
            gross, net = after.gross(), after.net()
            if cfg.max_gross_exposure is not None and gross > cfg.max_gross_exposure + 1e-9:
                return _reject(
                    Reason.GROSS_EXPOSURE_LIMIT,
                    f"gross {gross:,.2f} > limit {cfg.max_gross_exposure:,.2f}",
                )
            if cfg.max_net_exposure is not None and abs(net) > cfg.max_net_exposure + 1e-9:
                return _reject(
                    Reason.NET_EXPOSURE_LIMIT,
                    f"net {net:,.2f} > limit {cfg.max_net_exposure:,.2f}",
                )
            if book.equity <= 0 or gross / book.equity > cfg.max_leverage + 1e-9:
                lev = gross / book.equity if book.equity > 0 else math.inf
                return _reject(
                    Reason.LEVERAGE_LIMIT, f"leverage {lev:.2f}x > limit {cfg.max_leverage:.2f}x"
                )
        self._recent.append(now)
        return RiskDecision("accept", Reason.OK, REASON_TEXT[Reason.OK], order.quantity)
