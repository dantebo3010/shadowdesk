"""Paper fills: the only "execution" shadowdesk has.

A paper fill is a calculation, not an order. It takes a reference price,
moves it against you by the slippage model and charges the fee model. In
``sim`` the reference is the next bar's open; in ``shadow`` it is the live
price at decision time, and the fill is marked hypothetical.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from shadowdesk.models import Fill, Mode, OrderProposal, OrderType, Side


@dataclass(frozen=True)
class CostModel:
    """Fees and slippage, in basis points of notional, plus an optional flat fee."""

    fee_bps: float = 10.0
    slippage_bps: float = 5.0
    fixed_fee: float = 0.0

    @classmethod
    def from_dict(cls, raw: dict[str, Any] | None) -> CostModel:
        raw = raw or {}
        return cls(
            fee_bps=float(raw.get("fee_bps", 10.0)),
            slippage_bps=float(raw.get("slippage_bps", 5.0)),
            fixed_fee=float(raw.get("fixed_fee", 0.0)),
        )

    def to_dict(self) -> dict[str, float]:
        return {
            "fee_bps": self.fee_bps,
            "slippage_bps": self.slippage_bps,
            "fixed_fee": self.fixed_fee,
        }


class PaperBroker:
    """Computes fills. It has no network access and no order methods."""

    def __init__(self, costs: CostModel, mode: Mode) -> None:
        self.costs = costs
        self.mode = mode

    def fill(
        self, order: OrderProposal, quantity: float, ref_price: float, ts: datetime, order_ref: str
    ) -> Fill | None:
        """A fill, or ``None`` when a limit order is not marketable at ``ref_price``.

        Limit orders are immediate-or-cancel in v0.1: they fill at the reference
        price plus slippage, never through the limit, or not at all.
        """
        slip = ref_price * self.costs.slippage_bps / 10_000
        price = ref_price + slip if order.side is Side.BUY else ref_price - slip
        if order.order_type is OrderType.LIMIT and order.limit_price is not None:
            lim = order.limit_price
            if (order.side is Side.BUY and ref_price > lim) or (
                order.side is Side.SELL and ref_price < lim
            ):
                return None
            price = min(price, lim) if order.side is Side.BUY else max(price, lim)
            slip = abs(price - ref_price)
        notional = quantity * price
        fee = notional * self.costs.fee_bps / 10_000 + self.costs.fixed_fee
        return Fill(
            ts=ts,
            symbol=order.symbol,
            side=order.side,
            quantity=quantity,
            price=price,
            fee=fee,
            slippage_cost=quantity * slip,
            mode=self.mode,
            order_ref=order_ref,
        )
