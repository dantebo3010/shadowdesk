"""Order management: one state machine for sim, shadow and paper (and later live).

States: ``new`` -> ``acknowledged`` -> ``partially_filled`` -> ``filled``, or
``cancelled``, ``rejected``, ``expired``. Every state change is a journal
``order`` record, so the order book can be rebuilt from the journal alone.

* **Idempotent client order ids.** :func:`client_order_id` derives the id
  from the run, the proposal's journal sequence number and the order's index,
  so re-sending the same decision cannot create a second order. Submitting an
  id the manager already knows returns the existing order and sends nothing.
* **Reconciliation.** :meth:`OrderManager.reconcile` compares the desk's
  positions and open orders with the venue's, on start-up and periodically.
  Any mismatch beyond the tolerance halts trading (``stop-trading-on-mismatch``)
  until a person resets it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any

from shadowdesk.execution.base import Execution, VenueOrder, VenueOrderStatus
from shadowdesk.journal import Journal, read_journal, sha256_text
from shadowdesk.models import Fill, Mode, OrderProposal, Side


class OrderState(StrEnum):
    NEW = "new"
    ACKNOWLEDGED = "acknowledged"
    PARTIALLY_FILLED = "partially_filled"
    FILLED = "filled"
    CANCELLED = "cancelled"
    REJECTED = "rejected"
    EXPIRED = "expired"


TERMINAL = frozenset(
    {OrderState.FILLED, OrderState.CANCELLED, OrderState.REJECTED, OrderState.EXPIRED}
)
TRANSITIONS: dict[OrderState, frozenset[OrderState]] = {
    OrderState.NEW: frozenset(
        {
            OrderState.ACKNOWLEDGED,
            OrderState.PARTIALLY_FILLED,
            OrderState.FILLED,
            OrderState.CANCELLED,
            OrderState.REJECTED,
            OrderState.EXPIRED,
        }
    ),
    OrderState.ACKNOWLEDGED: frozenset(
        {
            OrderState.PARTIALLY_FILLED,
            OrderState.FILLED,
            OrderState.CANCELLED,
            OrderState.REJECTED,
            OrderState.EXPIRED,
            OrderState.ACKNOWLEDGED,
        }
    ),
    OrderState.PARTIALLY_FILLED: frozenset(
        {OrderState.PARTIALLY_FILLED, OrderState.FILLED, OrderState.CANCELLED, OrderState.EXPIRED}
    ),
}


class OrderStateError(ValueError):
    pass


def client_order_id(run_key: str, proposal_seq: int, index: int) -> str:
    """Deterministic, venue-safe (alphanumeric plus ``-``, 24 characters)."""
    return "sd-" + sha256_text(f"{run_key}:{proposal_seq}:{index}")[:21]


@dataclass
class ManagedOrder:
    client_order_id: str
    symbol: str
    side: Side
    quantity: float
    order_type: str
    limit_price: float | None
    state: OrderState = OrderState.NEW
    filled_qty: float = 0.0
    avg_price: float | None = None
    venue_order_id: str | None = None
    history: list[str] = field(default_factory=list)

    @property
    def open(self) -> bool:
        return self.state not in TERMINAL

    def to_dict(self) -> dict[str, Any]:
        return {
            "client_order_id": self.client_order_id,
            "symbol": self.symbol,
            "side": self.side.value,
            "quantity": self.quantity,
            "order_type": self.order_type,
            "limit_price": self.limit_price,
            "state": self.state.value,
            "filled_qty": self.filled_qty,
            "avg_price": self.avg_price,
            "venue_order_id": self.venue_order_id,
        }


@dataclass(frozen=True)
class ReconcileResult:
    ok: bool
    position_mismatches: dict[str, dict[str, float]]
    unknown_venue_orders: list[str]
    missing_venue_orders: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "position_mismatches": self.position_mismatches,
            "unknown_venue_orders": self.unknown_venue_orders,
            "missing_venue_orders": self.missing_venue_orders,
        }


class OrderManager:
    def __init__(
        self,
        journal: Journal,
        mode: Mode,
        *,
        execution: Execution | None = None,
        actor: str = "system:oms",
        tolerance: float = 1e-6,
    ) -> None:
        self.journal = journal
        self.mode = mode
        self.execution = execution
        self.actor = actor
        self.tolerance = tolerance
        self.orders: dict[str, ManagedOrder] = {}
        self.halted: str | None = None
        self.last_increment_price = 0.0
        self._load()

    def _load(self) -> None:
        for rec in read_journal(self.journal.path):
            if rec.kind != "order":
                continue
            d = rec.data
            o = self.orders.get(d["client_order_id"])
            if o is None:
                o = ManagedOrder(
                    d["client_order_id"],
                    d["symbol"],
                    Side(d["side"]),
                    float(d["quantity"]),
                    d["order_type"],
                    d.get("limit_price"),
                )
                self.orders[o.client_order_id] = o
            o.state = OrderState(d["state"])
            o.filled_qty = float(d.get("filled_qty") or 0.0)
            o.avg_price = d.get("avg_price")
            o.venue_order_id = d.get("venue_order_id")
            o.history.append(o.state.value)
        for rec in read_journal(self.journal.path):
            if rec.kind == "reconcile" and not rec.data.get("ok", True):
                self.halted = "reconciliation mismatch"
            if rec.kind == "kill_switch_reset":
                self.halted = None

    def _transition(
        self, o: ManagedOrder, state: OrderState, now: datetime, detail: str = ""
    ) -> None:
        if o.state in TERMINAL:
            raise OrderStateError(f"{o.client_order_id} is {o.state.value}; no more changes")
        if o.history and state not in TRANSITIONS[o.state]:
            raise OrderStateError(
                f"{o.client_order_id}: {o.state.value} -> {state.value} is not allowed"
            )
        o.state = state
        o.history.append(state.value)
        self.journal.append(
            "order",
            {**o.to_dict(), "detail": detail, "mode": self.mode.value},
            now,
            actor=self.actor,
        )

    def new(self, order: OrderProposal, coid: str, now: datetime) -> tuple[ManagedOrder, bool]:
        """Register an order. Returns ``(order, created)``; an existing id is not resent."""
        if coid in self.orders:
            return self.orders[coid], False
        o = ManagedOrder(
            coid,
            order.symbol,
            order.side,
            order.quantity,
            order.order_type.value,
            order.limit_price,
        )
        self.orders[coid] = o
        self.journal.append(
            "order",
            {**o.to_dict(), "detail": "created", "mode": self.mode.value},
            now,
            actor=self.actor,
        )
        o.history.append(OrderState.NEW.value)
        return o, True

    # ------------------------------------------------------------- simulated

    def simulate(self, o: ManagedOrder, fill: Fill | None, now: datetime, why: str = "") -> None:
        """Sim and shadow: the paper broker's answer, applied as state changes."""
        self._transition(o, OrderState.ACKNOWLEDGED, now, "simulated")
        if fill is None:
            self._transition(o, OrderState.EXPIRED, now, why or "not filled")
            return
        o.filled_qty, o.avg_price = fill.quantity, fill.price
        self._transition(o, OrderState.FILLED, now, "simulated fill")

    # ------------------------------------------------------------------ venue

    def submit(self, o: ManagedOrder, now: datetime) -> VenueOrderStatus | None:
        if self.execution is None:
            raise RuntimeError("no execution adapter in this mode")
        if self.halted:
            self._transition(o, OrderState.REJECTED, now, f"halted: {self.halted}")
            return None
        self.execution.assert_paper()
        st = self.execution.submit(
            VenueOrder(
                o.client_order_id, o.symbol, o.side.value, o.quantity, o.order_type, o.limit_price
            )
        )
        o.venue_order_id = st.venue_order_id
        self._apply(o, st, now)
        return st

    def _apply(self, o: ManagedOrder, st: VenueOrderStatus, now: datetime) -> float:
        """Apply a venue status; return the newly filled quantity."""
        new_state = OrderState(st.state)
        delta = max(0.0, st.filled_qty - o.filled_qty)
        if new_state == o.state and delta == 0:
            return 0.0
        if o.state in TERMINAL:
            return 0.0
        prev_qty, prev_avg = o.filled_qty, o.avg_price or 0.0
        o.filled_qty = st.filled_qty
        o.avg_price = st.avg_price
        self._transition(o, new_state, now, st.detail)
        if delta and st.avg_price is not None:
            # Price of this increment, from the change in the average.
            inc = (st.avg_price * st.filled_qty - prev_avg * prev_qty) / delta
            self.last_increment_price = inc
        return delta

    def poll(self, now: datetime) -> list[tuple[ManagedOrder, float, float]]:
        """Refresh open orders from the venue. Returns ``(order, qty, price)`` fill increments."""
        out: list[tuple[ManagedOrder, float, float]] = []
        if self.execution is None:
            return out
        for o in list(self.orders.values()):
            if not o.open or o.venue_order_id is None:
                continue
            st = self.execution.get_order(o.client_order_id)
            self.last_increment_price = st.avg_price or 0.0
            delta = self._apply(o, st, now)
            if delta:
                out.append((o, delta, self.last_increment_price))
        return out

    def cancel_all(self, now: datetime) -> None:
        if self.execution is None:
            return
        for o in self.orders.values():
            if o.open and o.venue_order_id:
                self._apply(o, self.execution.cancel(o.client_order_id), now)

    def reconcile(
        self,
        local_positions: dict[str, float],
        now: datetime,
        *,
        symbols: list[str] | None = None,
        venue_key: Any = None,
    ) -> ReconcileResult:
        """Compare the desk's book with the venue's for the desk's ``symbols``.

        ``venue_key`` maps a desk symbol to the venue's position key (for spot
        crypto, ``BTC/USDT`` -> ``BTC``). Other venue balances are ignored.
        """
        if self.execution is None:
            return ReconcileResult(True, {}, [], [])
        venue = self.execution.positions()
        key = venue_key or (lambda s: s)
        mism = {}
        for sym in sorted(set(symbols or []) | set(local_positions)):
            a, b = local_positions.get(sym, 0.0), venue.get(key(sym), 0.0)
            if abs(a - b) > self.tolerance:
                mism[sym] = {"desk": a, "venue": b}
        venue_open = {s.client_order_id for s in self.execution.open_orders()}
        ours_open = {c for c, o in self.orders.items() if o.open and o.venue_order_id}
        unknown = sorted(venue_open - set(self.orders))
        missing = sorted(ours_open - venue_open)
        res = ReconcileResult(not (mism or unknown or missing), mism, unknown, missing)
        self.journal.append("reconcile", res.to_dict(), now, actor=self.actor)
        if not res.ok:
            self.halted = "reconciliation mismatch"
        return res
