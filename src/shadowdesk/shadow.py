"""``shadow`` and ``paper`` modes: decide in real time on live data.

Each cycle:

1. read the latest bars and prices (read-only adapter), store them as a
   content-addressed snapshot and journal its hash;
2. rebuild the book from the journal (the journal is the only state);
3. **paper only:** book any new fills the venue reports, and reconcile the
   desk's positions and open orders with the venue; a mismatch stops trading;
4. mark the book to the latest prices (``mark`` record);
5. ask the agent for a proposal and send it through the gate.

In ``shadow`` accepted orders become **hypothetical** fills at the live price
with modelled costs, marked later against real prices. **Nothing is sent.**
In ``paper`` they go through the order manager to a broker paper account or
exchange testnet; nothing can reach a live account (see
:mod:`shadowdesk.execution.base`). Paper mode also requires the desk's
strategy card to be ``reviewed`` and promoted to ``paper``.

``--offline`` rehearses shadow on local bars: the clock steps through the file
one bar at a time, so you can see the whole flow without a network.
"""

from __future__ import annotations

import json
import time as _time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from shadowdesk import __version__
from shadowdesk.agents import Agent, DecisionContext, build_agent
from shadowdesk.config import DeskConfig
from shadowdesk.data.base import MarketData
from shadowdesk.data.local import LocalBars
from shadowdesk.execution.base import Execution
from shadowdesk.gate import BookState, DeskGate, OrderOutcome
from shadowdesk.integrations.carveout import build_advisor
from shadowdesk.journal import Journal, canonical, read_journal, sha256_text
from shadowdesk.knowledge import KnowledgeBase, KnowledgeError
from shadowdesk.models import Bar, Fill, Mode, Proposal, parse_ts
from shadowdesk.notify import Notifier, build_notifier
from shadowdesk.oms import OrderManager
from shadowdesk.portfolio import Portfolio, Position
from shadowdesk.risk import RiskEngine
from shadowdesk.runtime import (
    CAVEATS,
    RETENTION_YEARS,
    build_converter,
    build_events,
    build_proofs,
    build_signoff,
    citations,
    terms_records,
    venue_lock,
)
from shadowdesk.terms import venue_key

PROMOTION_STAGES = {"paper": ("paper", "live"), "live": ("live",)}


class PromotionError(PermissionError):
    pass


@dataclass
class ShadowState:
    portfolio: Portfolio
    started: bool
    peak_equity: float
    day_start_equity: float
    kill_switch: bool
    last_ts: datetime | None
    last_equity: float | None
    starting: dict[str, Any] = field(default_factory=dict)


def load_state(journal_path: Path, starting_cash: float) -> ShadowState:
    """Rebuild the book from the journal alone."""
    pf = Portfolio(cash=starting_cash)
    st = ShadowState(pf, False, starting_cash, starting_cash, False, None, None)
    current_day = None
    for rec in read_journal(journal_path):
        ts = parse_ts(rec.ts)
        st.last_ts = ts
        if rec.kind == "session" and rec.data.get("event") == "start" and not st.started:
            st.started = True
            start = rec.data.get("starting_book", {})
            pf.cash = float(start.get("cash", starting_cash))
            for sym, pos in start.get("positions", {}).items():
                pf.positions[sym] = Position(float(pos["quantity"]), float(pos["avg_price"]))
            st.starting = start
        elif rec.kind == "fill":
            pf.apply(Fill.from_dict(rec.data))
        elif rec.kind == "mark":
            eq = float(rec.data["equity"])
            if ts.date() != current_day:
                current_day = ts.date()
                st.day_start_equity = st.last_equity if st.last_equity is not None else eq
            st.last_equity = eq
            st.peak_equity = max(st.peak_equity, eq)
        elif rec.kind == "kill_switch":
            st.kill_switch = True
        elif rec.kind == "kill_switch_reset":
            st.kill_switch = False
            st.peak_equity = st.last_equity or st.peak_equity
    return st


def halt_flag(run_dir: Path) -> Path:
    """A file whose presence halts all new exposure (``shadowdesk halt``)."""
    return run_dir / "HALT"


def check_promotion(cfg: DeskConfig, mode: Mode) -> dict[str, Any]:
    """Paper (and later live) needs a reviewed strategy card promoted to that stage."""
    card_id = cfg.knowledge.get("strategy_card")
    if not card_id:
        raise PromotionError(
            f"{mode.value} mode needs knowledge.strategy_card in the desk "
            "config: a reviewed strategy card promoted to this stage"
        )
    try:
        card = KnowledgeBase(cfg.knowledge_dir()).get(str(card_id))
    except KnowledgeError as exc:
        raise PromotionError(str(exc)) from exc
    if card.kind != "strategy-card":
        raise PromotionError(f"{card_id} is a {card.kind}, not a strategy card")
    if card.status != "reviewed":
        raise PromotionError(
            f"strategy card {card_id} is {card.status}; a person must review "
            "it first (shadowdesk review)"
        )
    stage = str(card.meta.get("stage", "sim"))
    if stage not in PROMOTION_STAGES.get(mode.value, ()):
        raise PromotionError(
            f"strategy card {card_id} is at stage {stage!r}; promote it to "
            f"{mode.value} first (shadowdesk promote)"
        )
    return card.citation()


def _venue_key(cfg: DeskConfig) -> Callable[[str], str]:
    if str(cfg.execution.get("venue")) == "ccxt":
        return lambda s: s.split("/")[0]
    return lambda s: s


class ShadowDesk:
    """One workspace (a directory with a journal, proofs and snapshots), shadow or paper."""

    def __init__(
        self,
        cfg: DeskConfig,
        run_dir: Path,
        feed: MarketData,
        *,
        agent: Agent | None = None,
        clock: Callable[[], datetime] | None = None,
        events: Any = None,
        mode: Mode = Mode.SHADOW,
        execution: Execution | None = None,
        actor: str = "system:shadowdesk",
        notifier: Notifier | None = None,
    ) -> None:
        self.cfg = cfg
        self.notifier = notifier if notifier is not None else build_notifier(cfg.raw)
        self.run_dir = run_dir
        self.feed = feed
        self.agent = agent
        self.mode = mode
        self.actor = actor
        self.clock = clock or (lambda: datetime.now(UTC))
        cites = citations(cfg)
        if mode is Mode.PAPER:
            card = check_promotion(cfg, mode)
            if card["id"] not in {c["id"] for c in cites}:
                cites.append(card)
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "snapshots").mkdir(exist_ok=True)
        self.journal = Journal(run_dir / "journal.jsonl")
        self.events = events if events is not None else build_events(cfg)
        self.risk = RiskEngine(cfg.risk, cfg.venue_of())
        self.conv = build_converter(cfg)
        self.oms = OrderManager(self.journal, mode, execution=execution)
        self.gate = DeskGate(
            cfg,
            mode,
            self.journal,
            risk=self.risk,
            events=self.events,
            signoff=build_signoff(cfg),
            proofs=build_proofs(cfg, run_dir),
            oms=self.oms,
            citations=cites,
            venue_lock=venue_lock(cfg, getattr(feed, "capabilities", None), execution),
            advisor=build_advisor(cfg.raw),
        )

    # -------------------------------------------------------------- helpers

    def _snapshot(
        self, now: datetime
    ) -> tuple[dict[str, list[Bar]], dict[str, float], dict[str, Any]]:
        limit = int(self.cfg.strategy.get("history", 120))
        syms = sorted(self.cfg.symbols)
        bars = {s: self.feed.get_bars(s, self.cfg.timeframe, limit) for s in syms}
        prices = {s: self.feed.get_last_price(s) for s in syms}
        body = {
            "as_of": now,
            "source": self.feed.name,
            "bars": {s: [b.to_dict() for b in bs] for s, bs in bars.items()},
            "prices": prices,
        }
        text = canonical(body)
        digest = sha256_text(text)
        path = self.run_dir / "snapshots" / f"{digest}.json"
        if not path.exists():
            path.write_text(text, encoding="utf-8")
        ref = {
            "source": self.feed.name,
            "sha256": digest,
            "as_of": now,
            "file": f"snapshots/{digest}.json",
        }
        if isinstance(self.feed, LocalBars):
            ref["synthetic"] = self.feed.synthetic
        return bars, prices, ref

    def _ensure_started(self, state: ShadowState, prices: dict[str, float], now: datetime) -> None:
        if state.started:
            return
        holdings: dict[str, Any] | None = None
        start_positions: dict[str, dict[str, float]] = {}
        cash = self.cfg.starting_cash
        if self.mode is Mode.PAPER and self.oms.execution is not None:
            key = _venue_key(self.cfg)
            venue = self.oms.execution.positions()
            for sym in self.cfg.symbols:
                q = venue.get(key(sym), 0.0)
                if q:
                    start_positions[sym] = {"quantity": q, "avg_price": prices[sym]}
        else:
            try:
                holdings = self.feed.get_holdings()
            except Exception as exc:  # a failed holdings sync must not stop a read-only run
                holdings = {"error": f"holdings sync failed: {type(exc).__name__}"}
            if holdings and "positions" in holdings:
                for sym, qty in holdings["positions"].items():
                    if sym in self.cfg.symbols and sym in prices:
                        start_positions[sym] = {"quantity": float(qty), "avg_price": prices[sym]}
                if holdings.get("cash") is not None:
                    cash = float(holdings["cash"])
        starting_book = {"cash": cash, "positions": start_positions}
        synthetic = isinstance(self.feed, LocalBars) and self.feed.synthetic
        self.journal.append(
            "session",
            {
                "event": "start",
                "mode": self.mode.value,
                "desk": self.cfg.name,
                "shadowdesk_version": __version__,
                "config_sha256": self.cfg.digest(),
                "risk_sha256": self.cfg.risk_digest(),
                "risk": self.cfg.risk.to_dict(),
                "costs": self.cfg.costs.to_dict(),
                "data": {
                    "source": self.feed.name,
                    "synthetic": synthetic,
                    "venue": venue_key(str(self.cfg.data.get("source", "")), self.cfg.data),
                },
                "terms_acknowledged": terms_records(self.cfg),
                "execution": (
                    self.oms.execution.capabilities.to_dict() if self.oms.execution else None
                ),
                "holdings_synced": bool(start_positions),
                "starting_book": starting_book,
                "base_currency": self.cfg.base_currency,
                "currencies": self.cfg.currency_of(),
                "bars_per_year": self.cfg.bars_per_year,
                "symbols": sorted(self.cfg.symbols),
                "citations": self.gate.citations,
                "caveats": CAVEATS,
                "retention_years": RETENTION_YEARS,
            },
            now,
            actor=self.actor,
        )
        state.started = True
        state.portfolio.cash = cash
        for sym, pos in start_positions.items():
            state.portfolio.positions[sym] = Position(pos["quantity"], pos["avg_price"])
        eq = state.portfolio.equity(prices)
        state.peak_equity = state.day_start_equity = eq

    def _book(
        self, now: datetime
    ) -> tuple[
        ShadowState, dict[str, list[Bar]], dict[str, float], dict[str, float], dict[str, Any]
    ]:
        state = load_state(self.journal.path, self.cfg.starting_cash)
        bars, local, ref = self._snapshot(now)
        prices, rates = self.conv.to_base(local, now)
        ref["fx"] = rates
        self._ensure_started(state, prices, now)
        self.risk.kill_switch = state.kill_switch or halt_flag(self.run_dir).exists()
        if self.mode is Mode.PAPER:
            book = BookState(state.portfolio, state.day_start_equity, state.peak_equity)
            self.gate.book_venue_increments(book, now, rates)
            res = self.oms.reconcile(
                state.portfolio.quantities(),
                now,
                symbols=sorted(self.cfg.symbols),
                venue_key=_venue_key(self.cfg),
            )
            if not res.ok:
                self._notify(
                    "reconcile_mismatch", now, "RECONCILE_MISMATCH", sorted(res.position_mismatches)
                )
        return state, bars, prices, rates, ref

    # ------------------------------------------------------------------ API

    def mark(self, now: datetime | None = None) -> dict[str, Any]:
        now = now or self.clock()
        state, _bars, prices, rates, ref = self._book(now)
        return self._mark(state, prices, rates, ref, now)

    def _mark(
        self,
        state: ShadowState,
        prices: dict[str, float],
        rates: dict[str, float],
        ref: dict[str, Any],
        now: datetime,
    ) -> dict[str, Any]:
        self.journal.append("snapshot", ref, now, actor=self.actor)
        equity = state.portfolio.equity(prices)
        if state.last_ts is None or now.date() != state.last_ts.date():
            state.day_start_equity = state.last_equity if state.last_equity is not None else equity
        state.peak_equity = max(state.peak_equity, equity)
        snap = {
            "equity": equity,
            "cash": state.portfolio.cash,
            "prices": prices,
            "fx": rates,
            "positions": state.portfolio.quantities(),
            "snapshot": ref["sha256"],
        }
        self.journal.append("mark", snap, now, actor=self.actor)
        book = BookState(state.portfolio, state.day_start_equity, state.peak_equity)
        if self.risk.update_kill_switch(book.view(prices)):
            self.journal.append(
                "kill_switch",
                {
                    "drawdown": self.risk.drawdown(book.view(prices)),
                    "limit": self.cfg.risk.max_drawdown,
                },
                now,
                actor=self.actor,
            )
            self._notify("kill_switch", now, "KILL_SWITCH_DRAWDOWN")
        return snap

    def _notify(self, event: str, now: datetime, reason: str, ids: list[str] | None = None) -> None:
        if self.notifier is not None:
            self.notifier.send(
                event,
                desk=self.cfg.name,
                run=self.run_dir.name,
                at=now,
                reason_code=reason,
                ids=ids,
            )

    def cycle(self, now: datetime | None = None) -> dict[str, Any]:
        """Snapshot, (paper: book fills and reconcile), mark, and decide once."""
        now = now or self.clock()
        state, bars, prices, rates, ref = self._book(now)
        snap = self._mark(state, prices, rates, ref, now)
        outcomes: list[OrderOutcome] = []
        if self.agent is not None:
            local = {s: p / rates.get(s, 1.0) for s, p in prices.items()}
            ctx = DecisionContext(
                now,
                bars,
                prices,
                state.portfolio.quantities(),
                state.portfolio.equity(prices),
                local_prices=local,
            )
            proposal = self.agent.decide(ctx)
            if proposal is not None and proposal.orders:
                outcomes = self._gate(state, proposal, prices, rates, now, ref)
        return {
            "as_of": now,
            "mode": self.mode.value,
            "mark": snap,
            "halted": self.oms.halted,
            "outcomes": [o.to_dict() for o in outcomes],
        }

    def propose(self, proposal: Proposal, now: datetime | None = None) -> list[OrderOutcome]:
        """The MCP ``propose_orders`` path: gate an external proposal now."""
        now = now or self.clock()
        state, _bars, prices, rates, ref = self._book(now)
        self._mark(state, prices, rates, ref, now)
        return self._gate(state, proposal, prices, rates, now, ref)

    def _gate(
        self,
        state: ShadowState,
        proposal: Proposal,
        prices: dict[str, float],
        rates: dict[str, float],
        now: datetime,
        ref: dict[str, Any],
    ) -> list[OrderOutcome]:
        book = BookState(state.portfolio, state.day_start_equity, state.peak_equity)

        def local_price(sym: str) -> float | None:
            p = prices.get(sym)
            return None if p is None else p / rates.get(sym, 1.0)

        return self.gate.process(proposal, book, prices, now, local_price, ref, fx=rates)


def _fixed_clock(ts: datetime) -> Callable[[], datetime]:
    return lambda: ts


def run_shadow(
    cfg: DeskConfig,
    run_dir: Path,
    feed: MarketData,
    *,
    cycles: int = 1,
    interval: float = 60.0,
    offline: bool = False,
    agent_kind: str = "builtin",
    start_index: int | None = None,
    sleep: Callable[[float], None] = _time.sleep,
    mode: Mode = Mode.SHADOW,
    execution: Execution | None = None,
) -> list[dict[str, Any]]:
    agent = build_agent(cfg) if agent_kind == "builtin" else None
    results = []
    if offline:
        if mode is not Mode.SHADOW:
            raise ValueError("--offline rehearses shadow mode only")
        if not isinstance(feed, LocalBars):
            raise ValueError("--offline needs local bars (data.path or data.offline_path)")
        timeline = feed.timeline()
        journal_path = run_dir / "journal.jsonl"
        last = (
            load_state(journal_path, cfg.starting_cash).last_ts if journal_path.exists() else None
        )
        if last is not None:
            later = [i for i, t in enumerate(timeline) if t > last]
            i0 = later[0] if later else len(timeline)
        else:
            i0 = start_index if start_index is not None else max(0, len(timeline) - cycles)
        steps = timeline[i0 : i0 + cycles]
        if not steps:
            raise ValueError("no more bars to rehearse on; use a new --out directory")
        for ts in steps:
            feed.cursor = ts
            desk = ShadowDesk(cfg, run_dir, feed, agent=agent, clock=_fixed_clock(ts))
            results.append(desk.cycle(ts))
        return results
    desk = ShadowDesk(cfg, run_dir, feed, agent=agent, mode=mode, execution=execution)
    for i in range(cycles):
        results.append(desk.cycle())
        if i + 1 < cycles:
            sleep(interval)
    return results


def dumps(obj: Any) -> str:
    return json.dumps(json.loads(canonical(obj)), indent=2)
