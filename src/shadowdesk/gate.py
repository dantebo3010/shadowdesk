"""The desk gate: the only path from an agent's proposal to an order or a paper fill.

For every order in a proposal, in order:

1. **Event overlay** (if configured): block or cut new exposure ahead of a
   scheduled high-impact event.
2. **Risk engine**: the fixed limits in :mod:`shadowdesk.risk`.
3. **Sign-off** (closegate-style, in the modes listed in ``signoff.apply_in``):
   materiality and segregation of duties. An order that needs a person is
   held, not sent.
4. **Order manager**: the order gets an idempotent client order id and moves
   through the order state machine. In ``sim`` and ``shadow`` the paper broker
   answers (a simulated or hypothetical fill). In ``paper`` the order goes to
   a broker paper account or exchange testnet through an execution adapter.

Every step is journalled with the actor that took it: the proposal (by the
agent), one decision per order and each order-state change (by the desk), each
fill, and a proof record for the whole proposal. Each proposal cites the
knowledge items behind it (strategy card, signal or model, mandate) by id and
SHA-256.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from shadowdesk.config import DeskConfig
from shadowdesk.integrations.closegate import SignoffGate
from shadowdesk.integrations.eventindex import EventRiskPolicy
from shadowdesk.integrations.regulog import ProofRecorder
from shadowdesk.journal import Journal
from shadowdesk.models import Fill, Mode, OrderProposal, Proposal, Side, iso
from shadowdesk.oms import OrderManager, client_order_id
from shadowdesk.paper import PaperBroker
from shadowdesk.portfolio import Portfolio
from shadowdesk.risk import REASON_TEXT, BookView, Reason, RiskEngine

GATE_ACTOR = "system:gate"


@dataclass(frozen=True)
class OrderOutcome:
    order_ref: str
    order: OrderProposal
    outcome: str  # accept | reject | held | unfilled | submitted
    reason: str
    detail: str
    quantity: float
    fill: Fill | None
    notes: tuple[str, ...] = ()
    client_order_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "order_ref": self.order_ref,
            "client_order_id": self.client_order_id,
            "order": self.order.to_dict(),
            "outcome": self.outcome,
            "reason": self.reason,
            "detail": self.detail,
            "quantity": self.quantity,
            "notes": list(self.notes),
            "fill": self.fill.to_dict() if self.fill else None,
        }


@dataclass
class BookState:
    """Mutable book (in the base currency) plus the equity anchors the risk engine needs."""

    portfolio: Portfolio
    day_start_equity: float
    peak_equity: float

    def view(self, prices: dict[str, float], fx: dict[str, float] | None = None) -> BookView:
        return BookView(
            equity=self.portfolio.equity(prices),
            positions=self.portfolio.quantities(),
            prices=dict(prices),
            day_start_equity=self.day_start_equity,
            peak_equity=self.peak_equity,
            fx=dict(fx or {}),
        )


def signoff_actor(agent_id: str) -> str:
    """closegate's actor kinds are human, engine and llm; an ``agent:`` is an llm."""
    if agent_id.startswith("agent:"):
        return "llm:" + agent_id.split(":", 1)[1]
    return agent_id if ":" in agent_id else f"llm:{agent_id}"


class DeskGate:
    def __init__(
        self,
        cfg: DeskConfig,
        mode: Mode,
        journal: Journal,
        *,
        risk: RiskEngine | None = None,
        events: EventRiskPolicy | None = None,
        signoff: SignoffGate | None = None,
        proofs: ProofRecorder | None = None,
        oms: OrderManager | None = None,
        run_key: str = "",
        citations: list[dict[str, Any]] | None = None,
        venue_lock: str | None = None,
        advisor: Any = None,
    ) -> None:
        if mode is Mode.LIVE:
            from shadowdesk.execution.base import LIVE_NOT_AVAILABLE, LiveModeNotAvailable

            raise LiveModeNotAvailable(LIVE_NOT_AVAILABLE)
        self.cfg = cfg
        self.mode = mode
        self.journal = journal
        self.risk = risk or RiskEngine(cfg.risk, cfg.venue_of())
        self.events = events
        self.signoff = signoff
        self.proofs = proofs
        self.broker = PaperBroker(cfg.costs, mode)
        self.oms = oms or OrderManager(journal, mode)
        self.run_key = run_key or cfg.digest()[:16]
        self.citations = list(citations or [])
        # Set when the data venue's terms require orders on the same venue and
        # the execution venue differs: every order is then rejected.
        self.venue_lock = venue_lock
        # carveout market-abuse check for crypto orders: advisory, journalled only.
        self.advisor = advisor
        if mode is Mode.PAPER and self.oms.execution is None:
            raise RuntimeError("paper mode needs an execution adapter")

    def _event_overlay(
        self, order: OrderProposal, book: BookView, now: datetime
    ) -> tuple[OrderProposal | None, OrderOutcome | None, list[str]]:
        if self.events is None:
            return order, None, []
        pos = book.positions.get(order.symbol, 0.0)
        signed = order.quantity if order.side is Side.BUY else -order.quantity
        if abs(pos + signed) <= abs(pos) + 1e-12:
            return order, None, []
        verdict, event = self.events.assess(order.symbol, now)
        if verdict == "block" and event is not None:
            detail = f"{event.name} at {iso(event.at)} ({event.source})"
            return (
                None,
                OrderOutcome(
                    "",
                    order,
                    "reject",
                    Reason.EVENT_RISK_BLOCK.value,
                    f"{REASON_TEXT[Reason.EVENT_RISK_BLOCK]} {detail}",
                    0.0,
                    None,
                ),
                [],
            )
        if verdict == "reduce" and event is not None:
            spec = self.cfg.symbols.get(order.symbol)
            qty = order.quantity * self.events.reduce_factor
            qty = spec.round_qty(qty) if spec else qty
            note = (
                f"{Reason.EVENT_RISK_REDUCED.value}: cut to {qty:g} ahead of "
                f"{event.name} at {iso(event.at)}"
            )
            if qty <= 0:
                return (
                    None,
                    OrderOutcome(
                        "", order, "reject", Reason.EVENT_RISK_REDUCED.value, note, 0.0, None
                    ),
                    [],
                )
            return order.with_quantity(qty), None, [note]
        return order, None, []

    def _decide(self, outcome: OrderOutcome, now: datetime, out: list[OrderOutcome]) -> None:
        out.append(outcome)
        self.journal.append("decision", outcome.to_dict(), now, actor=GATE_ACTOR)

    def process(
        self,
        proposal: Proposal,
        state: BookState,
        prices: dict[str, float],
        now: datetime,
        fill_price: Callable[[str], float | None],
        snapshot_ref: dict[str, Any],
        *,
        fx: dict[str, float] | None = None,
    ) -> list[OrderOutcome]:
        """Gate every order in ``proposal``.

        ``prices`` are in the desk's base currency; ``fill_price`` returns the
        reference price in the symbol's own currency; ``fx`` converts one to
        the other (1.0 when absent).
        """
        fx = fx or {}
        prec = self.journal.append(
            "proposal",
            {
                **proposal.to_dict(),
                "snapshot": snapshot_ref,
                "mode": self.mode.value,
                "citations": self.citations,
            },
            now,
            actor=proposal.agent_id if ":" in proposal.agent_id else f"agent:{proposal.agent_id}",
        )
        outcomes: list[OrderOutcome] = []
        for i, original in enumerate(proposal.orders):
            ref = f"{prec.seq}-{i}"
            spec = self.cfg.symbols.get(original.symbol)
            order = original.with_quantity(spec.round_qty(original.quantity)) if spec else original
            # The desk paces orders at the OPS cap, as a real sender must, so a
            # batch is spread over time; the risk gate's rate check is the backstop.
            send_at = now + timedelta(seconds=i / self.cfg.risk.max_orders_per_second)
            if self.venue_lock:
                self._decide(
                    OrderOutcome(
                        ref, original, "reject", "DATA_VENUE_MISMATCH", self.venue_lock, 0.0, None
                    ),
                    now,
                    outcomes,
                )
                continue
            if self.advisor is not None and (spec and spec.venue == "crypto"):
                adv = self.advisor.check(decided_at=iso(now))
                self.journal.append(
                    "compliance",
                    {"order_ref": ref, "symbol": original.symbol, **adv},
                    now,
                    actor="system:carveout",
                )
            book = state.view(prices, fx)
            adjusted, early, notes = self._event_overlay(order, book, now)
            if early is not None:
                self._decide(
                    OrderOutcome(
                        ref, original, early.outcome, early.reason, early.detail, 0.0, None
                    ),
                    now,
                    outcomes,
                )
                continue
            assert adjusted is not None
            rd = self.risk.check(adjusted, book, send_at)
            if not rd.accepted:
                self._decide(
                    OrderOutcome(
                        ref, original, "reject", rd.reason.value, rd.detail, 0.0, None, tuple(notes)
                    ),
                    now,
                    outcomes,
                )
                continue
            rate = fx.get(adjusted.symbol, 1.0)
            notional = adjusted.quantity * prices[adjusted.symbol]
            if self.signoff is not None and self.mode.value in self.signoff.cfg.apply_in:
                so = self.signoff.evaluate(
                    order_ref=ref,
                    proposer=signoff_actor(proposal.agent_id),
                    notional=notional,
                    symbol=adjusted.symbol,
                    rationale=" ".join(x for x in (proposal.rationale, original.reason) if x),
                )
                notes.append(f"signoff[{so.engine}]: {so.outcome}")
                if so.outcome != "allow":
                    reason = (
                        Reason.HUMAN_SIGNOFF_REQUIRED
                        if so.outcome == "human"
                        else Reason.SIGNOFF_DENIED
                    )
                    self._decide(
                        OrderOutcome(
                            ref,
                            original,
                            "held" if so.outcome == "human" else "reject",
                            reason.value,
                            f"{so.reason}: {so.rule_text} ({so.rule_source})",
                            0.0,
                            None,
                            tuple(notes),
                        ),
                        now,
                        outcomes,
                    )
                    continue
            coid = client_order_id(self.run_key, prec.seq, i)
            managed, created = self.oms.new(adjusted, coid, now)
            if not created:
                self._decide(
                    OrderOutcome(
                        ref,
                        original,
                        "reject",
                        Reason.INVALID_ORDER.value,
                        f"duplicate client order id {coid}; not resent",
                        0.0,
                        None,
                        tuple(notes),
                        coid,
                    ),
                    now,
                    outcomes,
                )
                continue
            if self.mode is Mode.PAPER:
                st = self.oms.submit(managed, now)
                if st is None or st.state == "rejected":
                    self._decide(
                        OrderOutcome(
                            ref,
                            original,
                            "reject",
                            "VENUE_REJECTED",
                            st.detail if st else str(self.oms.halted),
                            0.0,
                            None,
                            tuple(notes),
                            coid,
                        ),
                        now,
                        outcomes,
                    )
                    continue
                fill = None
                if st.filled_qty > 0 and st.avg_price:
                    fill = self._venue_fill(
                        adjusted, st.filled_qty, st.avg_price, now, coid, rate, state
                    )
                self._decide(
                    OrderOutcome(
                        ref,
                        original,
                        "submitted",
                        rd.reason.value,
                        f"sent to {self.oms.execution.capabilities.name} ({st.state})",  # type: ignore[union-attr]
                        adjusted.quantity,
                        fill,
                        tuple(notes),
                        coid,
                    ),
                    now,
                    outcomes,
                )
                continue
            ref_price = fill_price(adjusted.symbol)
            if ref_price is None or ref_price <= 0:
                self.oms.simulate(managed, None, now, "no fill price")
                self._decide(
                    OrderOutcome(
                        ref,
                        original,
                        "reject",
                        Reason.INVALID_ORDER.value,
                        "no fill price available",
                        0.0,
                        None,
                        tuple(notes),
                        coid,
                    ),
                    now,
                    outcomes,
                )
                continue
            local = self.broker.fill(adjusted, adjusted.quantity, ref_price, now, ref)
            if local is None:
                self.oms.simulate(managed, None, now, Reason.LIMIT_NOT_REACHED.value)
                self._decide(
                    OrderOutcome(
                        ref,
                        original,
                        "unfilled",
                        Reason.LIMIT_NOT_REACHED.value,
                        f"limit {adjusted.limit_price:g}, market {ref_price:g}",
                        0.0,
                        None,
                        tuple(notes),
                        coid,
                    ),
                    now,
                    outcomes,
                )
                continue
            fill = self._to_base(local, rate)
            self.oms.simulate(managed, fill, now)
            self._decide(
                OrderOutcome(
                    ref,
                    original,
                    "accept",
                    rd.reason.value,
                    rd.detail,
                    adjusted.quantity,
                    fill,
                    tuple(notes),
                    coid,
                ),
                now,
                outcomes,
            )
            state.portfolio.apply(fill)
            self.journal.append("fill", fill.to_dict(), now, actor=GATE_ACTOR)
        if self.proofs is not None:
            pref = self.proofs.record(
                inputs={
                    "proposal": proposal.to_dict(),
                    "snapshot": snapshot_ref,
                    "proposal_seq": prec.seq,
                    "mode": self.mode.value,
                    "citations": self.citations,
                },
                verdict={
                    "decisions": [o.to_dict() for o in outcomes],
                    "gate": "shadowdesk risk gate",
                    "risk_digest": self.cfg.risk_digest(),
                },
                rules_digest=self.cfg.risk_digest(),
                evaluated_at=iso(now),
            )
            self.journal.append("proof", {"proposal_seq": prec.seq, **pref}, now, actor=GATE_ACTOR)
        return outcomes

    def _to_base(self, local: Fill, rate: float) -> Fill:
        ccy = self.cfg.symbols[local.symbol].currency if local.symbol in self.cfg.symbols else ""
        return Fill(
            local.ts,
            local.symbol,
            local.side,
            local.quantity,
            local.price * rate,
            local.fee * rate,
            local.slippage_cost * rate,
            local.mode,
            local.order_ref,
            currency=ccy or self.cfg.base_currency,
            fx_rate=rate,
            price_local=local.price,
        )

    def _venue_fill(
        self,
        order: OrderProposal,
        qty: float,
        price: float,
        now: datetime,
        coid: str,
        rate: float,
        state: BookState,
    ) -> Fill:
        """A real fill reported by a paper/testnet venue, booked with modelled fees."""
        fee = qty * price * self.cfg.costs.fee_bps / 10_000 + self.cfg.costs.fixed_fee
        local = Fill(now, order.symbol, order.side, qty, price, fee, 0.0, self.mode, coid)
        fill = self._to_base(local, rate)
        state.portfolio.apply(fill)
        self.journal.append("fill", fill.to_dict(), now, actor=GATE_ACTOR)
        return fill

    def book_venue_increments(
        self, state: BookState, now: datetime, fx: dict[str, float] | None = None
    ) -> list[Fill]:
        """Paper mode: poll the venue and book new fill increments."""
        out = []
        for managed, qty, price in self.oms.poll(now):
            proto = OrderProposal(managed.symbol, managed.side, qty)
            out.append(
                self._venue_fill(
                    proto,
                    qty,
                    price,
                    now,
                    managed.client_order_id,
                    (fx or {}).get(managed.symbol, 1.0),
                    state,
                )
            )
        return out
