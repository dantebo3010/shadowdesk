"""Plain data types shared across shadowdesk.

Everything here is a frozen dataclass with a ``to_dict`` that gives a
JSON-safe, deterministic form. Floats are rounded where they are written to
the journal (see :func:`shadowdesk.journal.canonical`), not here.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any


class Side(StrEnum):
    BUY = "buy"
    SELL = "sell"


class OrderType(StrEnum):
    MARKET = "market"
    LIMIT = "limit"


class Mode(StrEnum):
    """The ladder: sim, then shadow, then paper, then live (live is not enabled in v0.1)."""

    SIM = "sim"
    SHADOW = "shadow"
    PAPER = "paper"
    LIVE = "live"


def parse_ts(value: str | datetime) -> datetime:
    """Parse an ISO-8601 timestamp; naive values are taken as UTC."""
    if isinstance(value, datetime):
        dt = value
    else:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def iso(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class Bar:
    """One OHLCV bar. ``ts`` is the bar's open time, in UTC."""

    ts: datetime
    symbol: str
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0
    source: str = ""

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["ts"] = iso(self.ts)
        return d


@dataclass(frozen=True)
class OrderProposal:
    """One order an agent would like to place. It is only ever a proposal."""

    symbol: str
    side: Side
    quantity: float
    reason: str = ""
    reduce_only: bool = False
    order_type: OrderType = OrderType.MARKET
    limit_price: float | None = None

    def with_quantity(self, quantity: float) -> OrderProposal:
        return OrderProposal(
            self.symbol,
            self.side,
            quantity,
            self.reason,
            self.reduce_only,
            self.order_type,
            self.limit_price,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "side": self.side.value,
            "quantity": self.quantity,
            "reason": self.reason,
            "reduce_only": self.reduce_only,
            "order_type": self.order_type.value,
            "limit_price": self.limit_price,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> OrderProposal:
        side = Side(str(d["side"]).lower())
        qty = float(d["quantity"])
        return cls(
            symbol=str(d["symbol"]),
            side=side,
            quantity=qty,
            reason=str(d.get("reason", "")),
            reduce_only=bool(d.get("reduce_only", False)),
            order_type=OrderType(str(d.get("order_type") or "market").lower()),
            limit_price=None if d.get("limit_price") is None else float(d["limit_price"]),
        )


@dataclass(frozen=True)
class Proposal:
    """A batch of orders from one agent at one decision time."""

    agent_id: str
    orders: tuple[OrderProposal, ...]
    rationale: str = ""
    evidence: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "agent_id": self.agent_id,
            "rationale": self.rationale,
            "orders": [o.to_dict() for o in self.orders],
            "evidence": self.evidence,
        }


@dataclass(frozen=True)
class Fill:
    """A simulated (sim) or hypothetical (shadow) fill. Never a real trade."""

    ts: datetime
    symbol: str
    side: Side
    quantity: float
    price: float
    fee: float
    slippage_cost: float
    mode: Mode
    order_ref: str
    currency: str = ""
    fx_rate: float = 1.0
    price_local: float | None = None

    @property
    def signed_qty(self) -> float:
        return self.quantity if self.side is Side.BUY else -self.quantity

    @property
    def notional(self) -> float:
        return self.quantity * self.price

    def to_dict(self) -> dict[str, Any]:
        return {
            "ts": iso(self.ts),
            "symbol": self.symbol,
            "side": self.side.value,
            "quantity": self.quantity,
            "price": self.price,
            "fee": self.fee,
            "slippage_cost": self.slippage_cost,
            "mode": self.mode.value,
            "order_ref": self.order_ref,
            "hypothetical": self.mode in (Mode.SIM, Mode.SHADOW),
            "venue_fill": self.mode in (Mode.PAPER, Mode.LIVE),
            "currency": self.currency,
            "fx_rate": self.fx_rate,
            "price_local": self.price_local,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Fill:
        return cls(
            ts=parse_ts(d["ts"]),
            symbol=d["symbol"],
            side=Side(d["side"]),
            quantity=float(d["quantity"]),
            price=float(d["price"]),
            fee=float(d["fee"]),
            slippage_cost=float(d.get("slippage_cost", 0.0)),
            mode=Mode(d["mode"]),
            order_ref=str(d.get("order_ref", "")),
            currency=str(d.get("currency", "")),
            fx_rate=float(d.get("fx_rate", 1.0)),
            price_local=None if d.get("price_local") is None else float(d["price_local"]),
        )
