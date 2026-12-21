"""The book: cash, positions and realised P&L, driven only by fills."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from shadowdesk.models import Fill


@dataclass
class Position:
    quantity: float = 0.0
    avg_price: float = 0.0


@dataclass
class Portfolio:
    cash: float
    positions: dict[str, Position] = field(default_factory=dict)
    realized_pnl: float = 0.0
    fees_paid: float = 0.0
    slippage_paid: float = 0.0
    traded_notional: float = 0.0
    closed_trades: int = 0
    winning_trades: int = 0

    def qty(self, symbol: str) -> float:
        p = self.positions.get(symbol)
        return p.quantity if p else 0.0

    def quantities(self) -> dict[str, float]:
        return {s: p.quantity for s, p in self.positions.items() if p.quantity != 0}

    def equity(self, prices: dict[str, float]) -> float:
        return self.cash + sum(
            p.quantity * prices.get(s, p.avg_price) for s, p in self.positions.items()
        )

    def apply(self, fill: Fill) -> None:
        """Book a fill. Fees and slippage are already in ``fill``."""
        pos = self.positions.setdefault(fill.symbol, Position())
        signed = fill.signed_qty
        self.cash -= signed * fill.price + fill.fee
        self.fees_paid += fill.fee
        self.slippage_paid += fill.slippage_cost
        self.traded_notional += fill.notional
        old = pos.quantity
        new = old + signed
        if old == 0 or (old > 0) == (signed > 0):
            # Opening or adding: weighted average price.
            total = abs(old) + abs(signed)
            pos.avg_price = (abs(old) * pos.avg_price + abs(signed) * fill.price) / total
        else:
            # Reducing, closing or flipping.
            closed = min(abs(old), abs(signed))
            direction = 1.0 if old > 0 else -1.0
            pnl = closed * (fill.price - pos.avg_price) * direction
            self.realized_pnl += pnl
            self.closed_trades += 1
            if pnl > 0:
                self.winning_trades += 1
            if abs(signed) > abs(old):
                pos.avg_price = fill.price
            elif abs(new) < 1e-12:
                pos.avg_price = 0.0
        pos.quantity = 0.0 if abs(new) < 1e-12 else new

    def snapshot(self, prices: dict[str, float]) -> dict[str, Any]:
        return {
            "cash": self.cash,
            "equity": self.equity(prices),
            "positions": {
                s: {
                    "quantity": p.quantity,
                    "avg_price": p.avg_price,
                    "price": prices.get(s),
                    "value": p.quantity * prices.get(s, p.avg_price),
                }
                for s, p in sorted(self.positions.items())
                if p.quantity != 0
            },
            "realized_pnl": self.realized_pnl,
            "fees_paid": self.fees_paid,
            "slippage_paid": self.slippage_paid,
        }
