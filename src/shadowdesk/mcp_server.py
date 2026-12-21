"""MCP server (official ``mcp`` Python SDK 2.x): read tools, knowledge tools, ``propose_orders``.

The server works on a **shadow** workspace (or a **paper** one, with
``--mode paper``). ``propose_orders`` is the only trading tool, and it never
reaches a venue directly: every order goes through the risk gate and the
order manager. In shadow it becomes a hypothetical fill; in paper it goes to a
broker paper account or exchange testnet. There is no execution tool (no
submit, cancel or replace), and a test checks that.

Knowledge: ``search_knowledge`` (SQLite FTS5 over ``desk/knowledge``),
``get_knowledge_item`` and ``write_note`` (agent-written items are always
drafts), plus the ``knowledge://items`` and ``knowledge://item/{item_id}``
resources.
"""

from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

from shadowdesk import __version__
from shadowdesk.agents import build_agent
from shadowdesk.config import DeskConfig
from shadowdesk.data.base import MarketData
from shadowdesk.data.local import LocalBars
from shadowdesk.integrations.autoxgb import AutoxgbScorer, bar_features
from shadowdesk.integrations.eventindex import EventIndexReader, hedge_check
from shadowdesk.integrations.sigc import compile_check, load_sig, signal_values
from shadowdesk.journal import read_journal
from shadowdesk.knowledge import ITEM_KINDS, KnowledgeBase, build_index, search
from shadowdesk.models import Mode, OrderProposal, Proposal, iso
from shadowdesk.report import build_report
from shadowdesk.runtime import (
    CAVEATS,
    build_events,
    build_execution,
    build_feed,
    integration_status,
)
from shadowdesk.shadow import ShadowDesk, load_state

INSTRUCTIONS = """\
shadowdesk is a trading desk for the user's own account that never sends an \
order. You research and propose; a fixed risk gate decides. Everything you \
propose is recorded in an append-only journal, and accepted orders become \
hypothetical shadow fills, marked later against real prices.

How to work with it:
- Read before you propose: desk_info (limits, costs, caveats), get_portfolio, \
get_bars, get_signals, get_model_scores, get_event_risk, get_journal.
- propose_orders is the only way to act. Give a short rationale and a reason \
per order. The gate's answer is final: a rejection carries a reason code \
(for example POSITION_LIMIT, EVENT_RISK_BLOCK, HUMAN_SIGNOFF_REQUIRED). \
Report it to the user; never resize or rephrase an order to get round a limit \
unless the user asks you to.
- Never describe results as investment advice or as a promise of returns. \
Shadow fills are hypothetical; costs are modelled; past results mean little.
- If the data is synthetic (desk_info.data.synthetic), say so in every answer.
- Search the knowledge base (search_knowledge) before proposing, and write your \
reasoning as a research-note or hypothesis with write_note. Your notes are drafts \
until a person reviews them; never present a draft as reviewed."""

READ = ToolAnnotations(
    read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False
)
PROPOSE = ToolAnnotations(
    read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False
)


class OrderInput(BaseModel):
    symbol: str = Field(description="A symbol from desk_info.symbols, e.g. BTC/USDT or NSE:INFY")
    side: str = Field(description="buy or sell")
    quantity: float = Field(gt=0, description="Units (coins or shares), not money")
    reason: str = Field(default="", description="One line: why this order")
    order_type: str = Field(
        default="market", description="market or limit. NSE/BSE symbols take limit only."
    )
    limit_price: float | None = Field(default=None, gt=0, description="Required for limit orders")


class DeskService:
    """State shared by the tools: the config, the data feed and the workspace."""

    def __init__(
        self,
        cfg: DeskConfig,
        run_dir: Path,
        feed: MarketData,
        *,
        offline: bool = False,
        eventindex_reader: EventIndexReader | None = None,
        scorer: AutoxgbScorer | None = None,
        mode: Mode = Mode.SHADOW,
        execution: Any = None,
    ) -> None:
        self.cfg = cfg
        self.mode = mode
        self.execution = execution
        self.kb = KnowledgeBase(cfg.knowledge_dir())
        self.index_path = run_dir / "knowledge.sqlite"
        self.run_dir = run_dir
        self.feed = feed
        self.offline = offline
        self.reader = eventindex_reader
        self.events = build_events(cfg, reader=eventindex_reader)
        self._scorer = scorer

    def now(self) -> datetime:
        if self.offline and isinstance(self.feed, LocalBars):
            last = self.feed.timeline()[-1]
            if self.feed.cursor is None:
                self.feed.cursor = last
            return self.feed.cursor
        return datetime.now(UTC)

    def desk(self) -> ShadowDesk:
        return ShadowDesk(
            self.cfg,
            self.run_dir,
            self.feed,
            clock=self.now,
            events=self.events,
            mode=self.mode,
            execution=self.execution,
        )

    def reindex(self) -> int:
        self.run_dir.mkdir(parents=True, exist_ok=True)
        return build_index(self.kb, self.index_path)

    def scorer(self) -> AutoxgbScorer | None:
        model = self.cfg.strategy.get("model")
        if self._scorer is None and model:
            self._scorer = AutoxgbScorer(
                self.cfg.resolve(model["workspace"]), str(model["model_id"])
            )
        return self._scorer


FIRST_PROMPT = (
    "Run the shadowdesk tour with the run_tour tool, then walk me through the reports in "
    "plain words: what each of the three strategies did, what the risk gate rejected and "
    "why (reason codes), what the journal verification means, and what I would need for "
    "shadow mode on real data. Remind me the data is synthetic and that this is not "
    "investment advice."
)

TOUR = ToolAnnotations(
    read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False
)


def build_server(svc: DeskService) -> MCPServer:
    app = MCPServer(
        "shadowdesk",
        instructions=INSTRUCTIONS,
        version=__version__,
        website_url="https://github.com/esploro-group/shadowdesk",
    )
    cfg = svc.cfg

    @app.tool(title="Desk settings, limits and caveats", annotations=READ)
    def desk_info() -> dict[str, Any]:
        """The desk's symbols, risk limits, cost model, data source, integrations and caveats."""
        synthetic = isinstance(svc.feed, LocalBars) and svc.feed.synthetic
        return {
            "desk": cfg.name,
            "mode": (
                "shadow (no orders are ever sent)"
                if svc.mode is Mode.SHADOW
                else "paper (paper accounts and testnets only)"
            ),
            "offline": svc.offline,
            "now": iso(svc.now()),
            "base_currency": cfg.base_currency,
            "symbols": {
                s: {"venue": v.venue, "qty_step": v.qty_step} for s, v in cfg.symbols.items()
            },
            "risk": cfg.risk.to_dict(),
            "costs": cfg.costs.to_dict(),
            "signoff": None
            if cfg.signoff is None
            else {
                "materiality": cfg.signoff.materiality,
                "always_human_symbols": sorted(cfg.signoff.always_human_symbols),
                "applies_in": sorted(cfg.signoff.apply_in),
            },
            "data": {"source": svc.feed.name, "synthetic": synthetic},
            "integrations": integration_status(cfg),
            "caveats": CAVEATS,
        }

    @app.tool(title="Recent bars for a symbol", annotations=READ)
    def get_bars(symbol: str, limit: int = 60) -> dict[str, Any]:
        """The most recent closed OHLCV bars for one symbol, oldest first (max 500)."""
        if symbol not in cfg.symbols:
            raise ValueError(f"{symbol} is not one of this desk's symbols: {sorted(cfg.symbols)}")
        svc.now()
        bars = svc.feed.get_bars(symbol, cfg.timeframe, max(1, min(limit, 500)))
        return {"symbol": symbol, "timeframe": cfg.timeframe, "bars": [b.to_dict() for b in bars]}

    @app.tool(title="Signal values", annotations=READ)
    def get_signals() -> dict[str, Any]:
        """Signal values at the latest bar: simple momentum, plus each configured sigc signal."""
        svc.now()
        lookback = int(cfg.strategy.get("lookback", 20))
        out: dict[str, Any] = {"as_of": iso(svc.now()), "momentum": {}}
        closes: dict[str, list[float]] = {}
        for s in sorted(cfg.symbols):
            bars = svc.feed.get_bars(s, cfg.timeframe, 250)
            closes[s] = [b.close for b in bars]
            if len(bars) > lookback:
                out["momentum"][s] = bars[-1].close / bars[-1 - lookback].close - 1
        n = min(len(v) for v in closes.values()) if closes else 0
        aligned = {s: v[-n:] for s, v in closes.items()}
        sig_files = list(cfg.strategy.get("signals", []))
        if cfg.strategy.get("sig_file"):
            sig_files.insert(0, cfg.strategy["sig_file"])
        out["sigc"] = {}
        for f in sig_files:
            prog = load_sig(cfg.resolve(f))
            values, engine = signal_values(prog, aligned)
            out["sigc"][prog.signal_name] = {
                "values": values,
                "engine": engine,
                "compile": compile_check(prog),
                "sha256": prog.sha256,
            }
        return out

    @app.tool(title="Model scores (autoxgb)", annotations=READ)
    def get_model_scores() -> dict[str, Any]:
        """Scores from the configured autoxgb model, with its model id and model card hash."""
        scorer = svc.scorer()
        if scorer is None:
            return {
                "configured": False,
                "how": "set strategy.model.workspace and strategy.model.model_id",
            }
        svc.now()
        feats = {}
        for s in sorted(cfg.symbols):
            f = bar_features(svc.feed.get_bars(s, cfg.timeframe, 60))
            if f is not None:
                feats[s] = f
        return {
            "configured": True,
            "scores": scorer.score(feats),
            "features": feats,
            "model": scorer.evidence(),
        }

    @app.tool(title="Upcoming event risk", annotations=READ)
    def get_event_risk(hours: float = 72) -> dict[str, Any]:
        """Scheduled high-impact events in the next ``hours`` and what the gate will do."""
        now = svc.now()
        if svc.events is None:
            return {"configured": False, "how": "add an events section to the desk config"}
        upcoming = svc.events.upcoming(now, hours)
        per_symbol = {}
        for s in sorted(cfg.symbols):
            verdict, ev = svc.events.assess(s, now)
            per_symbol[s] = {"new_exposure": verdict, "event": ev.to_dict() if ev else None}
        out: dict[str, Any] = {
            "configured": True,
            "as_of": iso(now),
            "events": [e.to_dict() for e in upcoming],
            "per_symbol": per_symbol,
            "policy": {
                "block_hours": svc.events.block_hours,
                "reduce_hours": svc.events.reduce_hours,
                "reduce_factor": svc.events.reduce_factor,
            },
        }
        ei = (cfg.events or {}).get("eventindex") or {}
        if ei.get("hedger_id"):
            reader = svc.reader or EventIndexReader(str(ei.get("base_url")))
            out["hedge_check"] = hedge_check(reader, str(ei["hedger_id"]))
        return out

    @app.tool(title="Shadow portfolio", annotations=READ)
    def get_portfolio() -> dict[str, Any]:
        """The shadow book rebuilt from the journal, marked to the latest prices."""
        svc.now()
        st = load_state(svc.run_dir / "journal.jsonl", cfg.starting_cash)
        prices = {s: svc.feed.get_last_price(s) for s in sorted(cfg.symbols)}
        snap = st.portfolio.snapshot(prices)
        return {
            **snap,
            "kill_switch": st.kill_switch,
            "peak_equity": st.peak_equity,
            "started": st.started,
            "hypothetical": True,
        }

    @app.tool(title="Journal records", annotations=READ)
    def get_journal(limit: int = 20, kind: str | None = None) -> dict[str, Any]:
        """The last ``limit`` journal records (optionally one kind), and counts by kind."""
        recs = list(read_journal(svc.run_dir / "journal.jsonl"))
        counts = Counter(r.kind for r in recs)
        if kind:
            recs = [r for r in recs if r.kind == kind]
        tail = recs[-max(1, min(limit, 200)) :]
        return {
            "counts": dict(counts),
            "records": [
                {"seq": r.seq, "ts": r.ts, "kind": r.kind, "data": r.data, "hash": r.hash}
                for r in tail
            ],
        }

    @app.tool(title="Shadow report", annotations=READ)
    def get_report(day: str | None = None) -> dict[str, Any]:
        """The shadow report (returns, drawdown, costs, rejections, would-be fills).

        ``day`` is YYYY-MM-DD; omit it for the whole run.
        """
        from datetime import date

        if not (svc.run_dir / "journal.jsonl").exists():
            return {"available": False, "why": "no shadow journal yet"}
        return build_report(svc.run_dir, day=date.fromisoformat(day) if day else None)

    @app.tool(title="Search the knowledge base", annotations=READ)
    def search_knowledge(query: str, limit: int = 10) -> dict[str, Any]:
        """Full-text search over strategy cards, notes, hypotheses, post-mortems and mandates."""
        n = svc.reindex()
        return {"indexed": n, "results": search(svc.index_path, query, max(1, min(limit, 50)))}

    @app.tool(title="Read a knowledge item", annotations=READ)
    def get_knowledge_item(item_id: str) -> dict[str, Any]:
        """One knowledge item: front matter, text, SHA-256 and any validation problems."""
        item = svc.kb.get(item_id)
        return {
            "meta": item.meta,
            "body": item.body,
            "sha256": item.sha256,
            "problems": item.problems,
        }

    @app.tool(title="Write a draft note", annotations=PROPOSE)
    def write_note(
        kind: str,
        title: str,
        body: str,
        links: list[str] | None = None,
        agent_name: str = "coding-agent",
    ) -> dict[str, Any]:
        """Write a draft knowledge item (research-note, hypothesis, post-mortem, strategy-card).

        It is saved as status: draft with author agent:<agent_name>. Only a person can
        mark it reviewed. Mandates cannot be written by an agent.
        """
        if kind == "mandate":
            raise ValueError("an agent cannot write a mandate; a person writes and signs it")
        if kind not in ITEM_KINDS:
            raise ValueError(f"kind must be one of {ITEM_KINDS}")
        item = svc.kb.write(
            kind=kind, title=title, body=body, author=f"agent:{agent_name}", links=links
        )
        from shadowdesk.journal import Journal

        Journal(svc.run_dir / "journal.jsonl").append(
            "knowledge",
            {"event": "write", **item.citation(), "path": item.path.name},
            svc.now(),
            actor=f"agent:{agent_name}",
        )
        return {"written": item.citation(), "path": str(item.path), "status": "draft"}

    @app.resource("knowledge://items", title="Knowledge items", mime_type="application/json")
    def knowledge_items() -> str:
        import json

        return json.dumps(
            [{**i.citation(), "title": i.title} for i in svc.kb.items().values()], indent=2
        )

    @app.resource("knowledge://item/{item_id}", title="A knowledge item", mime_type="text/markdown")
    def knowledge_item(item_id: str) -> str:
        return svc.kb.get(item_id).path.read_text(encoding="utf-8")

    @app.tool(title="Propose orders (through the gate)", annotations=PROPOSE)
    def propose_orders(
        orders: list[OrderInput], rationale: str, agent_id: str = "agent:coding-agent"
    ) -> dict[str, Any]:
        """Send proposed orders through the risk gate and the order manager.

        In shadow mode accepted orders become hypothetical fills at the current price,
        with modelled costs; nothing is sent anywhere. In paper mode they go to a broker
        paper account or exchange testnet. Each order comes back as accept, submitted,
        reject, held or unfilled, with a reason code. Quantities are units, not money.
        """
        props = tuple(OrderProposal.from_dict(o.model_dump()) for o in orders)
        aid = agent_id if agent_id.startswith("agent:") else f"agent:{agent_id.split(':')[-1]}"
        proposal = Proposal(aid, props, rationale, {"via": "mcp"})
        outcomes = svc.desk().propose(proposal)
        return {
            "mode": svc.mode.value,
            "sent_to_venue": svc.mode is Mode.PAPER
            and any(o.outcome == "submitted" for o in outcomes),
            "hypothetical": svc.mode is Mode.SHADOW,
            "outcomes": [o.to_dict() for o in outcomes],
            "summary": dict(Counter(o.outcome for o in outcomes)),
        }

    @app.tool(title="Run the five-minute tour (offline, synthetic)", annotations=TOUR)
    def run_tour() -> dict[str, Any]:
        """Run ``shadowdesk try`` in a new temporary directory: a starter desk, a sim of
        three strategies (crypto momentum, equity trend, NIFTY put spread), a shadow
        rehearsal and journal verification. Offline, on SYNTHETIC data; nothing is sent.
        Returns each strategy's report as Markdown so you can walk the user through it."""
        import tempfile

        from shadowdesk.trydesk import run_try

        lines: list[str] = []
        target = Path(tempfile.mkdtemp(prefix="shadowdesk-try-"))
        res = run_try(target, echo=lines.append)
        reports = {
            p.parent.name: p.read_text(encoding="utf-8")
            for p in sorted((target / "runs").glob("*/report.md"))
        }
        return {
            "ok": res["ok"],
            "directory": str(target),
            "transcript": "\n".join(lines),
            "reports": reports,
            "synthetic": True,
        }

    @app.prompt(title="First run: the tour")
    def first_run() -> str:
        """Run the offline tour and explain the results."""
        return FIRST_PROMPT

    @app.prompt(title="Morning brief")
    def morning_brief() -> str:
        """Brief the user on the desk before the session."""
        return (
            "Use shadowdesk's read tools: desk_info, get_portfolio, get_event_risk and "
            "get_report. Give a short morning brief: book, limits in force, events today, "
            "anything the gate rejected yesterday and why. Propose nothing unless asked; any "
            "proposal goes through propose_orders and the gate decides."
        )

    return app


def list_tools_over_stdio(config: Path, strategy: str | None = None) -> list[dict[str, str]]:
    """Start ``shadowdesk mcp`` as a subprocess, list its tools over stdio, stop it.

    This is the same path Claude Code, Codex and other MCP clients take."""
    import sys

    import anyio
    from mcp.client import Client
    from mcp.client.stdio import StdioServerParameters

    args = ["-I", "-m", "shadowdesk.cli", "mcp", str(config), "--offline"]
    if strategy:
        args += ["--strategy", strategy]
    params = StdioServerParameters(command=sys.executable, args=args)

    async def go() -> list[dict[str, str]]:
        async with Client(params) as c:
            tools = (await c.list_tools()).tools
        out = []
        for t in tools:
            ann = t.annotations
            kind = "read" if ann is not None and ann.read_only_hint else "propose"
            if t.name == "run_tour":
                kind = "tour"
            out.append({"name": t.name, "title": t.title or "", "kind": kind})
        return out

    return anyio.run(go)


def serve(
    cfg: DeskConfig,
    run_dir: Path,
    *,
    offline: bool = False,
    kite_terms_ack: bool = False,
    mode: Mode = Mode.SHADOW,
) -> None:
    feed = build_feed(cfg, offline=offline, kite_terms_ack=kite_terms_ack)
    is_offline = offline or isinstance(feed, LocalBars)
    _ = build_agent  # the MCP server has no built-in agent; the coding agent proposes
    execution = build_execution(cfg, mode)
    app = build_server(
        DeskService(cfg, run_dir, feed, offline=is_offline, mode=mode, execution=execution)
    )
    app.run(transport="stdio")
