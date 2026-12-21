"""Option contracts, legs and multi-leg structures."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any

STYLES = ("european", "american")
SETTLEMENTS = ("cash", "physical")
MODELS = ("black_scholes", "black76", "inverse_black76")


@dataclass(frozen=True)
class OptionContract:
    """One listed option.

    ``multiplier`` is units of underlying per contract (100 for US equity
    options, the exchange lot size for NSE index options, 1 coin for Deribit).
    ``inverse`` marks coin-settled options (premium and payoff in the coin).
    ``model`` picks the pricing model (see :mod:`shadowdesk.options.pricing`).
    """

    underlying: str
    expiry: date
    strike: float
    right: str  # "call" or "put"
    style: str = "european"
    multiplier: float = 1.0
    settlement: str = "cash"
    currency: str = "USD"
    model: str = "black_scholes"
    inverse: bool = False

    def __post_init__(self) -> None:
        if self.right not in ("call", "put"):
            raise ValueError(f"right must be call or put, not {self.right!r}")
        if self.style not in STYLES:
            raise ValueError(f"style must be one of {STYLES}")
        if self.settlement not in SETTLEMENTS:
            raise ValueError(f"settlement must be one of {SETTLEMENTS}")
        if self.model not in MODELS:
            raise ValueError(f"model must be one of {MODELS}")
        if self.strike <= 0 or self.multiplier <= 0:
            raise ValueError("strike and multiplier must be positive")

    @property
    def symbol(self) -> str:
        k = f"{self.strike:g}"
        return f"{self.underlying}-{self.expiry:%Y%m%d}-{k}-{self.right[0].upper()}"

    def intrinsic(self, underlying_price: float) -> float:
        """Payoff per unit of underlying at expiry, in the quote currency."""
        if self.right == "call":
            return max(underlying_price - self.strike, 0.0)
        return max(self.strike - underlying_price, 0.0)

    def days_to_expiry(self, today: date) -> int:
        return (self.expiry - today).days

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "underlying": self.underlying,
            "expiry": self.expiry.isoformat(),
            "strike": self.strike,
            "right": self.right,
            "style": self.style,
            "multiplier": self.multiplier,
            "settlement": self.settlement,
            "currency": self.currency,
            "model": self.model,
            "inverse": self.inverse,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> OptionContract:
        return cls(
            str(d["underlying"]),
            date.fromisoformat(str(d["expiry"])),
            float(d["strike"]),
            str(d["right"]),
            str(d.get("style", "european")),
            float(d.get("multiplier", 1.0)),
            str(d.get("settlement", "cash")),
            str(d.get("currency", "USD")),
            str(d.get("model", "black_scholes")),
            bool(d.get("inverse", False)),
        )


@dataclass(frozen=True)
class Leg:
    contract: OptionContract
    quantity: float  # contracts; positive long, negative short

    def to_dict(self) -> dict[str, Any]:
        return {"contract": self.contract.to_dict(), "quantity": self.quantity}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Leg:
        return cls(OptionContract.from_dict(d["contract"]), float(d["quantity"]))


@dataclass(frozen=True)
class Structure:
    """A multi-leg order or position, entered and exited as one unit.

    ``stock_quantity`` is underlying units bought or held with the options
    (a covered call or protective put); ``cash_secured`` reserves the strike
    value of short puts in cash.
    """

    name: str
    legs: tuple[Leg, ...]
    stock_quantity: float = 0.0
    cash_secured: bool = False
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def underlying(self) -> str:
        return self.legs[0].contract.underlying

    @property
    def expiry(self) -> date:
        return min(leg.contract.expiry for leg in self.legs)

    def scaled(self, k: float) -> Structure:
        return replace(
            self,
            legs=tuple(Leg(lg.contract, lg.quantity * k) for lg in self.legs),
            stock_quantity=self.stock_quantity * k,
        )

    def payoff(self, underlying_price: float) -> float:
        """Value at expiry in the quote currency (options plus any stock)."""
        v = self.stock_quantity * underlying_price
        for lg in self.legs:
            v += lg.quantity * lg.contract.multiplier * lg.contract.intrinsic(underlying_price)
        return v

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "legs": [lg.to_dict() for lg in self.legs],
            "stock_quantity": self.stock_quantity,
            "cash_secured": self.cash_secured,
            "meta": self.meta,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Structure:
        return cls(
            str(d["name"]),
            tuple(Leg.from_dict(x) for x in d["legs"]),
            float(d.get("stock_quantity", 0.0)),
            bool(d.get("cash_secured", False)),
            dict(d.get("meta") or {}),
        )
