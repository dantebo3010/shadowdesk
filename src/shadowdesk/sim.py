"""``sim`` mode: replay historical bars through the paper broker.

Timing, to avoid look-ahead: at bar *t* the agent sees only bars that closed
before *t* opened. Its orders are decided at *t*'s open and filled at *t*'s
open price, moved by slippage, with fees. The book is marked at *t*'s close.
On a desk that mixes venues (NSE, US, crypto), each symbol trades only at its
own bars' times, and everything is valued in the base currency at the FX rate
for that day (recorded on each ``mark`` and ``fill``).

The journal's clock is the bar clock, so a sim is deterministic: the same
config, the same bars and the same recorded decisions produce the same
journal, line for line, and the same head hash.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from shadowdesk import __version__
from shadowdesk.agents import Agent, DecisionContext, build_agent
from shadowdesk.config import DeskConfig
from shadowdesk.data.local import LocalBars
from shadowdesk.gate import BookState, DeskGate
from shadowdesk.integrations.autoxgb import AutoxgbScorer
from shadowdesk.integrations.carveout import build_advisor
from shadowdesk.integrations.eventindex import EventRiskPolicy
from shadowdesk.journal import Journal
from shadowdesk.models import Bar, Mode
from shadowdesk.portfolio import Portfolio
from shadowdesk.runtime import (
    CAVEATS,
    RETENTION_YEARS,
    build_converter,
    build_events,
    build_proofs,
    build_signoff,
    citations,
)


@dataclass(frozen=True)
class SimResult:
    run_dir: Path
    journal_path: Path
    head: str
    records: int
    final_equity: float
    proposals: int
    fills: int
    rejections: int


def run_sim(
    cfg: DeskConfig,
    run_dir: Path,
    *,
    decisions: str | Path | None = None,
    replace: bool = False,
    agent: Agent | None = None,
    scorer: AutoxgbScorer | None = None,
    events: EventRiskPolicy | None = None,
    actor: str = "system:sim",
) -> SimResult:
    if cfg.strategy.get("kind") == "options":
        from shadowdesk.options.sim import run_options_sim

        r = run_options_sim(cfg, run_dir, replace=replace)
        return SimResult(
            r.run_dir,
            r.run_dir / "journal.jsonl",
            r.head,
            r.records,
            r.final_equity,
            r.proposals,
            r.fills,
            r.rejections,
        )
    path = (
        cfg.data.get("path")
        if cfg.data["source"] in ("csv", "parquet")
        else cfg.data.get("offline_path")
    )
    if not path:
        raise ValueError(
            "sim replays local bars: set data.path (csv or parquet), or "
            "data.offline_path on a live-data desk"
        )
    if run_dir.exists() and any(run_dir.iterdir()):
        if not replace:
            raise FileExistsError(f"{run_dir} already has a run; pass --replace or --out")
        # Journals are never deleted (see RETENTION_YEARS): the old run is moved aside.
        n = 1
        while (archived := run_dir.with_name(f"{run_dir.name}.superseded-{n}")).exists():
            n += 1
        shutil.move(str(run_dir), str(archived))
    run_dir.mkdir(parents=True, exist_ok=True)
    feed = LocalBars(cfg.resolve(path))
    journal = Journal(run_dir / "journal.jsonl")
    agent = agent if agent is not None else build_agent(cfg, decisions=decisions, scorer=scorer)
    conv = build_converter(cfg)
    gate = DeskGate(
        cfg,
        Mode.SIM,
        journal,
        events=events if events is not None else build_events(cfg),
        signoff=build_signoff(cfg),
        proofs=build_proofs(cfg, run_dir),
        citations=citations(cfg),
        advisor=build_advisor(cfg.raw),
    )
    symbols = sorted(cfg.symbols)
    missing = [s for s in symbols if s not in feed.bars]
    if missing:
        raise ValueError(f"no bars for {missing} in {feed.path.name}")
    timeline = sorted({b.ts for s in symbols for b in feed.bars[s]})
    index: dict[str, dict[Any, Bar]] = {s: {b.ts: b for b in feed.bars[s]} for s in symbols}
    first_ts = timeline[0]
    journal.append(
        "session",
        {
            "event": "start",
            "mode": "sim",
            "desk": cfg.name,
            "shadowdesk_version": __version__,
            "config_sha256": cfg.digest(),
            "risk_sha256": cfg.risk_digest(),
            "risk": cfg.risk.to_dict(),
            "costs": cfg.costs.to_dict(),
            "data": {
                "source": cfg.data["source"],
                "file": feed.path.name,
                "file_sha256": feed.sha256,
                "synthetic": feed.synthetic,
            },
            "agent": getattr(agent, "agent_id", None),
            "decisions_file": Path(decisions).name if decisions else None,
            "starting_book": {"cash": cfg.starting_cash, "positions": {}},
            "base_currency": cfg.base_currency,
            "currencies": cfg.currency_of(),
            "bars_per_year": cfg.bars_per_year,
            "symbols": symbols,
            "citations": gate.citations,
            "caveats": CAVEATS,
            "retention_years": RETENTION_YEARS,
        },
        first_ts,
        actor=actor,
    )
    state = BookState(Portfolio(cash=cfg.starting_cash), cfg.starting_cash, cfg.starting_cash)
    last_close: dict[str, float] = {}  # local currency
    history: dict[str, list[Bar]] = {s: [] for s in symbols}
    proposals = fills = rejections = 0
    current_day = None
    last_equity = cfg.starting_cash
    for ts in timeline:
        day = ts.date()
        if day != current_day:
            current_day = day
            state.day_start_equity = last_equity
        bars_now = {s: index[s].get(ts) for s in symbols}
        tradable = frozenset(s for s, b in bars_now.items() if b is not None)
        if agent is not None and last_close:
            base_prices, rates = conv.to_base(last_close, ts)
            ctx = DecisionContext(
                now=ts,
                bars={s: list(history[s]) for s in symbols},
                prices=dict(base_prices),
                positions=state.portfolio.quantities(),
                equity=state.portfolio.equity(base_prices),
                tradable=tradable,
                local_prices=dict(last_close),
            )
            proposal = agent.decide(ctx)
            if proposal is not None and proposal.orders:
                proposals += 1
                snap = {
                    "source": "csv",
                    "file_sha256": feed.sha256,
                    "as_of": ts,
                    "visible": "bars closed before as_of",
                }
                journal.append("snapshot", snap, ts, actor=actor)

                def open_price(sym: str, _now: Any = bars_now) -> float | None:
                    b = _now.get(sym)
                    return b.open if b else None

                outcomes = gate.process(
                    proposal, state, base_prices, ts, open_price, snap, fx=rates
                )
                fills += sum(1 for o in outcomes if o.fill is not None)
                rejections += sum(1 for o in outcomes if o.outcome != "accept")
        for s in symbols:
            b = bars_now[s]
            if b is not None:
                history[s].append(b)
                last_close[s] = b.close
        base_prices, rates = conv.to_base(last_close, ts)
        equity = state.portfolio.equity(base_prices)
        last_equity = equity
        state.peak_equity = max(state.peak_equity, equity)
        journal.append(
            "mark",
            {
                "equity": equity,
                "cash": state.portfolio.cash,
                "prices": base_prices,
                "prices_local": dict(last_close),
                "fx": rates,
                "positions": state.portfolio.quantities(),
            },
            ts,
            actor=actor,
        )
        if gate.risk.update_kill_switch(state.view(base_prices)):
            journal.append(
                "kill_switch",
                {
                    "drawdown": gate.risk.drawdown(state.view(base_prices)),
                    "limit": cfg.risk.max_drawdown,
                },
                ts,
                actor=actor,
            )
    journal.append(
        "session", {"event": "end", "final_equity": last_equity}, timeline[-1], actor=actor
    )
    return SimResult(
        run_dir,
        journal.path,
        journal.head,
        journal.next_seq,
        last_equity,
        proposals,
        fills,
        rejections,
    )
