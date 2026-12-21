"""Who proposes trades.

In real use the proposer is Claude Code or Codex, calling the MCP
``propose_orders`` tool. For offline runs and tests, shadowdesk ships three
deterministic proposers that use the same path:

* :class:`MomentumAgent`: a plain rule (long when the lookback return is
  positive), optionally filtered by an autoxgb model score. It stands in for
  an agent so ``make try`` works with no model and no network.
* :class:`SigcAgent`: target weights from a sigc ``.sig`` signal.
* :class:`RecordedAgent`: re-runs proposals recorded earlier (a decisions
  JSONL file, or the proposal records of a journal). This is what makes a sim
  of an agent's decisions reproducible: same bars plus same recorded
  decisions gives the same journal, byte for byte.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

from shadowdesk.config import DeskConfig
from shadowdesk.integrations.autoxgb import AutoxgbScorer, bar_features
from shadowdesk.integrations.sigc import (
    SigError,
    compile_check,
    load_sig,
    signal_values,
    weights_from_signal,
)
from shadowdesk.models import Bar, OrderProposal, OrderType, Proposal, Side, iso, parse_ts


@dataclass(frozen=True)
class DecisionContext:
    now: datetime
    bars: dict[str, list[Bar]]  # closed bars only, oldest first
    prices: dict[str, float]  # latest known price per symbol, in the base currency
    positions: dict[str, float]
    equity: float
    tradable: frozenset[str] | None = None  # None: every symbol can trade now
    local_prices: dict[str, float] | None = None  # in each symbol's own currency


class Agent(Protocol):
    agent_id: str

    def decide(self, ctx: DecisionContext) -> Proposal | None: ...


def targets_to_orders(
    cfg: DeskConfig,
    ctx: DecisionContext,
    weights: dict[str, float],
    band: float,
    why: dict[str, str],
) -> list[OrderProposal]:
    orders = []
    for sym in sorted(weights):
        price = ctx.prices.get(sym)
        if not price or (ctx.tradable is not None and sym not in ctx.tradable):
            continue
        target_value = weights[sym] * ctx.equity
        current_value = ctx.positions.get(sym, 0.0) * price
        diff = target_value - current_value
        if abs(diff) < band * ctx.equity:
            continue
        spec = cfg.symbols[sym]
        # Step toward the target in orders the gate's per-order limit allows.
        cap = cfg.risk.max_order_notional * 0.98
        qty = spec.round_qty(min(abs(diff), cap) / price)
        if qty <= 0:
            continue
        side = Side.BUY if diff > 0 else Side.SELL
        if side is Side.SELL:
            qty = min(qty, max(0.0, ctx.positions.get(sym, 0.0)))
            if qty <= 0:
                continue
        order_type, limit = OrderType.MARKET, None
        if (
            spec.venue.lower() in cfg.risk.limit_only_venues
            or cfg.strategy.get("order_type") == "limit"
        ):
            # A marketable limit a little through the last price: it fills unless
            # the market gaps away by more than the offset.
            off = float(cfg.strategy.get("limit_offset_bps", 25)) / 10_000
            order_type = OrderType.LIMIT
            local = (ctx.local_prices or {}).get(sym, price)
            limit = round(local * (1 + off if side is Side.BUY else 1 - off), 4)
        orders.append(
            OrderProposal(
                sym,
                side,
                qty,
                why.get(sym, ""),
                reduce_only=side is Side.SELL and weights[sym] == 0,
                order_type=order_type,
                limit_price=limit,
            )
        )
    return orders


class MomentumAgent:
    def __init__(self, cfg: DeskConfig, scorer: AutoxgbScorer | None = None) -> None:
        s = cfg.strategy
        self.cfg = cfg
        self.lookback = int(s.get("lookback", 20))
        self.max_weight = float(s.get("max_weight", 0.4))
        self.band = float(s.get("rebalance_band", 0.05))
        self.min_score = float(s.get("min_score", 0.5))
        self.scorer = scorer
        self.agent_id = "engine:momentum-rule"

    def decide(self, ctx: DecisionContext) -> Proposal | None:
        weights: dict[str, float] = {}
        why: dict[str, str] = {}
        rets: dict[str, float] = {}
        for sym in sorted(self.cfg.symbols):
            bars = ctx.bars.get(sym, [])
            if len(bars) <= self.lookback:
                continue
            r = bars[-1].close / bars[-1 - self.lookback].close - 1
            rets[sym] = r
            weights[sym] = self.max_weight if r > 0 else 0.0
            why[sym] = f"{self.lookback}-bar return {r:+.2%}"
        evidence: dict[str, Any] = {"rule": "momentum", "lookback": self.lookback, "returns": rets}
        if self.scorer is not None:
            feats = {s: f for s in weights if (f := bar_features(ctx.bars[s])) is not None}
            scores = self.scorer.score(feats)
            evidence["model"] = {
                **self.scorer.evidence(),
                "scores": scores,
                "min_score": self.min_score,
            }
            for s, sc in scores.items():
                if sc < self.min_score:
                    weights[s] = 0.0
                    why[s] += f"; model score {sc:.2f} < {self.min_score:.2f}"
                else:
                    why[s] += f"; model score {sc:.2f}"
        orders = targets_to_orders(self.cfg, ctx, weights, self.band, why)
        if not orders:
            return None
        return Proposal(self.agent_id, tuple(orders), "rebalance to momentum targets", evidence)


class SigcAgent:
    def __init__(self, cfg: DeskConfig) -> None:
        s = cfg.strategy
        if "sig_file" not in s:
            raise SigError("strategy.kind 'sigc' needs strategy.sig_file")
        self.cfg = cfg
        self.program = load_sig(cfg.resolve(s["sig_file"]))
        self.compile = compile_check(self.program)
        if self.compile["checked"] and not self.compile["ok"]:
            raise SigError(f"sigc rejected {self.program.path.name}: {self.compile.get('error')}")
        if not self.compile["checked"] and s.get("require_compile_check", False):
            raise SigError("sigc is not installed and strategy.require_compile_check is true")
        self.max_weight = float(s.get("max_weight", 0.4))
        self.gross = float(s.get("gross", 0.9))
        self.band = float(s.get("rebalance_band", 0.05))
        self.warmup = int(s.get("warmup", 60))
        self.agent_id = f"engine:sigc-{self.program.signal_name}"

    def decide(self, ctx: DecisionContext) -> Proposal | None:
        syms = sorted(self.cfg.symbols)
        n = min((len(ctx.bars.get(s, [])) for s in syms), default=0)
        if n < self.warmup:
            return None
        closes = {s: [b.close for b in ctx.bars[s][-n:]] for s in syms}
        values, engine = signal_values(self.program, closes)
        weights = weights_from_signal(values, self.max_weight, self.gross)
        why = {
            s: f"sigc {self.program.signal_name}={values[s]:.4g}"
            for s in syms
            if not math.isnan(values[s])
        }
        orders = targets_to_orders(self.cfg, ctx, weights, self.band, why)
        if not orders:
            return None
        evidence = {
            "sigc": {
                **self.program.to_evidence(),
                "compile": self.compile,
                "engine": engine,
                "values": values,
                "weights": weights,
            }
        }
        return Proposal(self.agent_id, tuple(orders), "rebalance to sigc targets", evidence)


class RecordedAgent:
    """Re-runs proposals keyed by decision time. Accepts a decisions file or a journal."""

    def __init__(self, path: str | Path) -> None:
        self.by_ts: dict[str, list[Proposal]] = {}
        self.agent_id = "recorded"
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            d = json.loads(line)
            if "kind" in d and "data" in d:  # a journal line
                if d["kind"] != "proposal":
                    continue
                ts, body = d["ts"], d["data"]
            else:
                ts, body = d["ts"], d
            p = Proposal(
                agent_id=str(body.get("agent_id", "recorded")),
                orders=tuple(OrderProposal.from_dict(o) for o in body.get("orders", [])),
                rationale=str(body.get("rationale", "")),
                evidence=dict(body.get("evidence", {})),
            )
            self.by_ts.setdefault(iso(parse_ts(ts)), []).append(p)

    def decide(self, ctx: DecisionContext) -> Proposal | None:
        items = self.by_ts.get(iso(ctx.now))
        if not items:
            return None
        if len(items) == 1:
            return items[0]
        orders = tuple(o for p in items for o in p.orders)
        return Proposal(items[0].agent_id, orders, items[0].rationale, items[0].evidence)


def build_agent(
    cfg: DeskConfig, *, decisions: str | Path | None = None, scorer: AutoxgbScorer | None = None
) -> Agent | None:
    if decisions is not None:
        return RecordedAgent(decisions)
    kind = cfg.strategy.get("kind", "momentum")
    if kind in ("none", "options"):
        # Options structures come from the options sim or from MCP proposals.
        return None
    if kind == "recorded":
        return RecordedAgent(cfg.resolve(cfg.strategy["decisions"]))
    if kind == "sigc":
        return SigcAgent(cfg)
    model = cfg.strategy.get("model")
    if scorer is None and model:
        scorer = AutoxgbScorer(cfg.resolve(model["workspace"]), str(model["model_id"]))
    return MomentumAgent(cfg, scorer)
