"""Options simulation on a synthetic chain (``strategy.kind: options``).

Each day of underlying bars, in order:

1. **Expiry and settlement.** Legs that expire today settle at the close.
   Cash-settled legs pay intrinsic value. Physically settled (equity) legs
   that finish in the money are exercised or assigned: stock changes hands
   at the strike. Coin-settled (inverse) legs pay intrinsic / price in coin,
   which is the same value in the quote currency at that price.
2. **Early assignment (American options, a simple documented rule).** A
   short American leg that is in the money with time value (mid minus
   intrinsic) below ``early_assignment_time_value`` per unit is assigned at
   the close: stock changes hands at the strike, and the leg is gone.
3. **Stock from exercise or assignment** that the structure did not hold to
   begin with is flattened at the same close, with the stock fee. The sim
   does not carry assigned stock.
4. **Exit rules.** An open structure is closed when it has captured
   ``take_profit`` of its opening credit, lost ``stop_loss`` times it, or
   when it is within ``exit_days_to_expiry`` of expiry.
5. **Entry.** With no open structure, every ``entry_every_days`` the
   template builds a structure from the day's chain; the options gate
   (:mod:`shadowdesk.options.risk`) decides.

Fills are at mid, moved against you by ``slippage_spread_fraction`` of the
bid/ask spread, plus ``fee_per_contract``. The chain is synthetic (see
:mod:`shadowdesk.options.chain`): implied volatility follows the
underlying's recent realised volatility through a fixed rule. Everything is
journalled, so the same inputs give the same head hash.
"""

from __future__ import annotations

import math
import shutil
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

from shadowdesk import __version__
from shadowdesk.config import DeskConfig
from shadowdesk.data.local import LocalBars
from shadowdesk.journal import Journal
from shadowdesk.models import Bar
from shadowdesk.options.chain import ChainSpec, OptionQuote, quote, synthetic_chain
from shadowdesk.options.contracts import Leg, Structure
from shadowdesk.options.disclosure import DISCLOSURE_SHA256
from shadowdesk.options.risk import (
    BookGreeks,
    OptionsRiskConfig,
    check_structure,
    leg_value,
)
from shadowdesk.options.strategies import TemplateError, build
from shadowdesk.runtime import CAVEATS, RETENTION_YEARS, build_converter, citations

ACTOR = "system:sim"
GATE = "system:gate"


@dataclass
class OpenStructure:
    sid: str
    structure: Structure
    opened: str
    open_cash: float  # cash flow at entry in the option currency (credit > 0)
    stock_at_open: float


@dataclass(frozen=True)
class OptionsSimResult:
    run_dir: Path
    head: str
    records: int
    final_equity: float
    proposals: int
    fills: int
    rejections: int


def _realised_vol(hist: list[Bar], n: int = 20, per_year: float = 252) -> float | None:
    if len(hist) <= n:
        return None
    rets = [math.log(hist[i].close / hist[i - 1].close) for i in range(len(hist) - n, len(hist))]
    mean = sum(rets) / n
    var = sum((r - mean) ** 2 for r in rets) / (n - 1)
    return math.sqrt(var * per_year)


def run_options_sim(cfg: DeskConfig, run_dir: Path, *, replace: bool = False) -> OptionsSimResult:
    st = cfg.strategy
    und = str(st["underlying"])
    spec = ChainSpec.from_dict({"underlying": und, **dict(st.get("chain") or {})})
    template = str(st.get("template", "iron_condor"))
    params = dict(st.get("params") or {})
    every = int(st.get("entry_every_days", 7))
    take_profit = float(st.get("take_profit", 0.5))
    stop_loss = float(st.get("stop_loss", 2.0))
    exit_dte = int(st.get("exit_days_to_expiry", 2))
    fee = float(st.get("fee_per_contract", 0.0))
    slip = float(st.get("slippage_spread_fraction", 0.25))
    stock_fee_bps = float(cfg.costs.fee_bps)
    early_tv = float(st.get("early_assignment_time_value", 0.05))
    vol_follow = float(st.get("iv_follows_realised", 0.5))
    risk = OptionsRiskConfig.from_dict(cfg.options_risk)

    path = cfg.data.get("path") or cfg.data.get("offline_path")
    if not path:
        raise ValueError("the options sim runs on local underlying bars: set data.path")
    if run_dir.exists() and any(run_dir.iterdir()):
        if not replace:
            raise FileExistsError(f"{run_dir} already has a run; pass --replace or --out")
        n = 1
        while (archived := run_dir.with_name(f"{run_dir.name}.superseded-{n}")).exists():
            n += 1
        shutil.move(str(run_dir), str(archived))
    run_dir.mkdir(parents=True, exist_ok=True)
    feed = LocalBars(cfg.resolve(path))
    if und not in feed.bars:
        raise ValueError(f"no bars for {und} in {feed.path.name}")
    bars = feed.bars[und]
    conv = build_converter(cfg)
    journal = Journal(run_dir / "journal.jsonl")
    cites = citations(cfg)
    journal.append(
        "session",
        {
            "event": "start",
            "mode": "sim",
            "kind": "options",
            "desk": cfg.name,
            "shadowdesk_version": __version__,
            "config_sha256": cfg.digest(),
            "risk_sha256": cfg.risk_digest(),
            "options_risk": risk.to_dict(),
            "strategy": {
                "template": template,
                "params": params,
                "underlying": und,
                "chain": spec.__dict__,
                "fee_per_contract": fee,
                "slippage_spread_fraction": slip,
                "take_profit": take_profit,
                "stop_loss": stop_loss,
                "exit_days_to_expiry": exit_dte,
                "early_assignment_time_value": early_tv,
            },
            "data": {
                "source": cfg.data["source"],
                "file": feed.path.name,
                "file_sha256": feed.sha256,
                "synthetic": feed.synthetic,
                "chain": "synthetic",
            },
            "starting_book": {"cash": cfg.starting_cash, "positions": {}},
            "base_currency": cfg.base_currency,
            "bars_per_year": cfg.bars_per_year,
            "symbols": [und],
            "citations": cites,
            "caveats": CAVEATS,
            "retention_years": RETENTION_YEARS,
            "risk_disclosure": {
                "id": "options-risk",
                "sha256": DISCLOSURE_SHA256,
                "shown": True,
                "acknowledged": st.get("disclosure_acknowledged") or False,
            },
        },
        bars[0].ts,
        actor=ACTOR,
    )

    cash = cfg.starting_cash  # base currency
    book: OpenStructure | None = None
    hist: list[Bar] = []
    proposals = fills = rejections = 0
    seq = 0
    last_entry: date | None = None

    def fx_at(ts: datetime, price: float) -> float:
        _, rates = conv.to_base({und: price}, ts)
        return float(rates.get(und, 1.0))

    def quotes_for(s: Structure, px: float, today: date, shift: float) -> dict[str, OptionQuote]:
        return {lg.contract.symbol: quote(spec, lg.contract, px, today, shift) for lg in s.legs}

    def trade_price(q: OptionQuote, qty: float) -> float:
        p = q.mid + (slip * (q.ask - q.bid) if qty > 0 else -slip * (q.ask - q.bid))
        return max(p, 0.0)

    def flows(
        s: Structure, qs: dict[str, OptionQuote], sign: float
    ) -> tuple[float, float, list[Any]]:
        """Cash flow (option currency) to open (sign=1) or close (sign=-1) ``s``."""
        total, fees, legs = 0.0, 0.0, []
        for lg in s.legs:
            q = qs[lg.contract.symbol]
            qty = sign * lg.quantity
            p = trade_price(q, qty)
            value = leg_value(q, p) * lg.contract.multiplier * qty
            total -= value
            fees += abs(qty) * fee
            legs.append(
                {
                    "symbol": lg.contract.symbol,
                    "quantity": qty,
                    "price": p,
                    # A limit order at the modelled price (always for Indian contracts).
                    "order_type": "limit",
                    "limit_price": p,
                    "mid": q.mid,
                    "bid": q.bid,
                    "ask": q.ask,
                    "iv": q.iv,
                }
            )
        return total - fees, fees, legs

    def mark_value(s: Structure, qs: dict[str, OptionQuote], px: float) -> float:
        v = s.stock_quantity * px
        for lg in s.legs:
            q = qs[lg.contract.symbol]
            v += leg_value(q, q.mid) * lg.contract.multiplier * lg.quantity
        return v

    for bar in bars:
        ts, today, px = bar.ts, bar.ts.date(), bar.close
        hist.append(bar)
        rv = _realised_vol(hist, per_year=cfg.bars_per_year)
        shift = vol_follow * (rv - spec.atm_vol) if rv is not None else 0.0
        fx = fx_at(ts, px)

        if book is not None:
            s = book.structure
            # 1-3: expiry, early assignment, stock flattening.
            remaining: list[Leg] = []
            stock = s.stock_quantity
            for lg in s.legs:
                c = lg.contract
                q = quote(spec, c, px, today, shift)
                intrinsic = c.intrinsic(px)
                expires = c.expiry <= today
                early = (
                    not expires
                    and c.style == "american"
                    and lg.quantity < 0
                    and intrinsic > 0
                    and q.mid - intrinsic < early_tv
                )
                if not (expires or early):
                    remaining.append(lg)
                    continue
                units = lg.quantity * c.multiplier
                event: dict[str, Any] = {
                    "structure": book.sid,
                    "symbol": c.symbol,
                    "quantity": lg.quantity,
                    "underlying_price": px,
                    "intrinsic": intrinsic,
                    "fx": fx,
                }
                if intrinsic <= 0:
                    event["event"] = "expired_worthless"
                elif c.settlement == "cash" or c.inverse:
                    cash += units * intrinsic * fx
                    event["event"] = "cash_settled"
                    event["cash"] = units * intrinsic * fx
                else:
                    # Physical: long call/short put buys stock at K; long put/short call sells.
                    d = units if c.right == "call" else -units
                    stock += d
                    cash -= d * c.strike * fx
                    event["event"] = (
                        "early_assignment"
                        if early
                        else "assigned"
                        if lg.quantity < 0
                        else "exercised"
                    )
                    event["stock_delta"] = d
                    event["at_strike"] = c.strike
                journal.append("option_event", event, ts, actor=ACTOR)
            book.structure = Structure(s.name, tuple(remaining), stock, s.cash_secured, s.meta)
            extra = stock - book.stock_at_open
            if abs(extra) > 1e-9 or (not remaining and abs(stock) > 1e-9):
                flat = stock if not remaining else extra
                proceeds = flat * px * fx
                stock_fee = abs(proceeds) * stock_fee_bps / 10_000
                cash += proceeds - stock_fee
                stock -= flat
                book.structure = Structure(s.name, tuple(remaining), stock, s.cash_secured, s.meta)
                journal.append(
                    "option_event",
                    {
                        "structure": book.sid,
                        "event": "stock_flattened",
                        "quantity": -flat,
                        "price": px,
                        "fee": stock_fee,
                        "fx": fx,
                    },
                    ts,
                    actor=ACTOR,
                )
            if not remaining:
                journal.append(
                    "option_event",
                    {"structure": book.sid, "event": "closed", "how": "expiry"},
                    ts,
                    actor=ACTOR,
                )
                book = None

        # 4: exit rules.
        if book is not None:
            s = book.structure
            qs = quotes_for(s, px, today, shift)
            close_cash, fees, legs = flows(s, qs, -1.0)
            close_cash += s.stock_quantity * px
            pnl = book.open_cash + close_cash
            credit = max(book.open_cash, 0.0)
            dte = min(lg.contract.days_to_expiry(today) for lg in s.legs)
            why = None
            if credit > 0 and pnl >= take_profit * credit:
                why = f"captured {pnl / credit:.0%} of the credit"
            elif credit > 0 and pnl <= -stop_loss * credit:
                why = f"loss {-pnl / credit:.1f}x the credit"
            elif dte <= exit_dte:
                why = f"{dte} days to expiry"
            if why:
                cash += close_cash * fx
                fills += 1
                journal.append(
                    "option_fill",
                    {
                        "structure": book.sid,
                        "action": "close",
                        "reason": why,
                        "legs": legs,
                        "stock_quantity": -s.stock_quantity,
                        "stock_price": px,
                        "cash": close_cash * fx,
                        "fees": fees * fx,
                        "fx": fx,
                        "pnl": pnl * fx,
                        "hypothetical": True,
                    },
                    ts,
                    actor=ACTOR,
                )
                book = None

        # 5: entry.
        due = last_entry is None or (today - last_entry).days >= every
        if book is None and due and len(hist) > 20:
            last_entry = today
            chain = synthetic_chain(spec, px, today, shift)
            new: Structure | None
            try:
                new = build(template, chain, today, params)
            except TemplateError as exc:
                journal.append("note", {"template": template, "error": str(exc)}, ts, actor=ACTOR)
                new = None
            if new is not None:
                s = new
                proposals += 1
                seq += 1
                sid = f"{template}-{seq}"
                qs = {q.contract.symbol: q for q in chain}
                legq = {lg.contract.symbol: qs[lg.contract.symbol] for lg in s.legs}
                journal.append(
                    "proposal",
                    {
                        "agent": "engine:options-template",
                        "structure_id": sid,
                        "structure": s.to_dict(),
                        "quotes": {k: v.to_dict() for k, v in legq.items()},
                        "citations": cites,
                    },
                    ts,
                    actor="engine:options-template",
                )
                dec = check_structure(
                    risk,
                    s,
                    legq,
                    today,
                    BookGreeks(),
                    cfg.risk.symbol_allowlist,
                    fx=fx,
                    fee_per_contract=fee,
                )
                outcome = "accept" if dec.ok else "reject"
                journal.append(
                    "decision",
                    {
                        "structure_id": sid,
                        "outcome": outcome,
                        "reason": str(dec.reason),
                        "detail": dec.detail,
                        "metrics": dec.metrics,
                        "order": {"symbol": und, "structure": s.name},
                    },
                    ts,
                    actor=GATE,
                )
                if not dec.ok:
                    rejections += 1
                else:
                    open_cash, fees, legs = flows(s, legq, 1.0)
                    open_cash -= s.stock_quantity * px
                    cash += open_cash * fx
                    fills += 1
                    book = OpenStructure(sid, s, ts.isoformat(), open_cash, s.stock_quantity)
                    journal.append(
                        "option_fill",
                        {
                            "structure": sid,
                            "action": "open",
                            "legs": legs,
                            "stock_quantity": s.stock_quantity,
                            "stock_price": px,
                            "cash": open_cash * fx,
                            "fees": fees * fx,
                            "fx": fx,
                            "max_loss": dec.metrics.get("max_loss"),
                            "hypothetical": True,
                        },
                        ts,
                        actor=ACTOR,
                    )

        # Mark.
        value = 0.0
        greeks = {"delta": 0.0, "vega": 0.0, "theta": 0.0, "gamma": 0.0}
        positions: dict[str, float] = {}
        if book is not None:
            s = book.structure
            qs = quotes_for(s, px, today, shift)
            value = mark_value(s, qs, px) * fx
            for lg in s.legs:
                g = qs[lg.contract.symbol].greeks
                k = lg.quantity * lg.contract.multiplier
                conv_k = px if lg.contract.inverse else 1.0
                greeks["delta"] += k * g.delta * px * fx
                greeks["vega"] += k * g.vega * conv_k * fx
                greeks["theta"] += k * g.theta * conv_k * fx
                greeks["gamma"] += k * g.gamma
                positions[lg.contract.symbol] = lg.quantity
            greeks["delta"] += s.stock_quantity * px * fx
            if s.stock_quantity:
                positions[und] = s.stock_quantity
        equity = cash + value
        journal.append(
            "mark",
            {
                "equity": equity,
                "cash": cash,
                "prices": {und: px * fx},
                "prices_local": {und: px},
                "fx": {und: fx},
                "positions": positions,
                "greeks": greeks,
                "book": {
                    "cash": cash,
                    "options_value": value,
                    "structure": book.sid if book else None,
                },
            },
            ts,
            actor=ACTOR,
        )
        last_equity = equity

    end = journal.append(
        "session",
        {
            "event": "end",
            "final_equity": last_equity,
            "proposals": proposals,
            "fills": fills,
            "rejections": rejections,
        },
        bars[-1].ts,
        actor=ACTOR,
    )
    return OptionsSimResult(
        run_dir, end.hash, end.seq + 1, last_equity, proposals, fills, rejections
    )
