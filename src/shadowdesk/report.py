"""Sim and shadow reports, built from the journal alone (Markdown and JSON).

Metrics: total and annualised return, Sharpe ratio (no risk-free rate),
maximum drawdown, turnover, hit rate, costs and gate rejections by reason
code. Shadow reports also mark each hypothetical fill against the latest
real price. Every report carries the caveats in
:data:`shadowdesk.runtime.CAVEATS`.
"""

from __future__ import annotations

import json
import math
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

from shadowdesk.journal import canonical, read_journal, verify_journal
from shadowdesk.models import Fill, parse_ts
from shadowdesk.portfolio import Portfolio, Position
from shadowdesk.runtime import CAVEATS


def _metrics(curve: list[tuple[str, float]], bars_per_year: float) -> dict[str, Any]:
    if len(curve) < 2:
        return {
            "bars": len(curve),
            "total_return": 0.0,
            "annualised_return": None,
            "sharpe": None,
            "max_drawdown": 0.0,
            "volatility": None,
        }
    eq = [e for _, e in curve]
    rets = [eq[i] / eq[i - 1] - 1 for i in range(1, len(eq)) if eq[i - 1] > 0]
    total = eq[-1] / eq[0] - 1 if eq[0] > 0 else 0.0
    n = len(rets)
    mean = sum(rets) / n if n else 0.0
    sd = math.sqrt(sum((r - mean) ** 2 for r in rets) / (n - 1)) if n > 1 else 0.0
    sharpe = mean / sd * math.sqrt(bars_per_year) if sd > 0 else None
    ann = (1 + total) ** (bars_per_year / n) - 1 if n and total > -1 else None
    peak, mdd = eq[0], 0.0
    for e in eq:
        peak = max(peak, e)
        if peak > 0:
            mdd = max(mdd, 1 - e / peak)
    return {
        "bars": len(curve),
        "total_return": total,
        "annualised_return": ann,
        "sharpe": sharpe,
        "volatility": sd * math.sqrt(bars_per_year) if sd else None,
        "max_drawdown": mdd,
    }


def build_report(run_dir: str | Path, *, day: date | None = None) -> dict[str, Any]:
    run = Path(run_dir)
    jpath = run / "journal.jsonl" if run.is_dir() else run
    check = verify_journal(jpath)
    records = list(read_journal(jpath))
    if not records:
        raise ValueError(f"{jpath} has no records")
    start = next(
        (r for r in records if r.kind == "session" and r.data.get("event") == "start"), None
    )
    if start is None:
        raise ValueError("the journal has no session start record")
    mode = start.data["mode"]
    bpy = float(start.data.get("bars_per_year", 252))
    starting = start.data.get(
        "starting_book", {"cash": start.data.get("starting_cash", 0.0), "positions": {}}
    )
    in_day = [r for r in records if parse_ts(r.ts).date() == day] if day is not None else records
    marks = [(r.ts, float(r.data["equity"])) for r in records if r.kind == "mark"]
    day_marks = [(r.ts, float(r.data["equity"])) for r in in_day if r.kind == "mark"]
    if day is not None:
        before = [m for m in marks if parse_ts(m[0]).date() < day]
        if before:
            day_marks = [before[-1], *day_marks]
    curve = day_marks if day is not None else marks
    metrics = _metrics(curve, bpy)

    pf = Portfolio(cash=float(starting.get("cash", 0.0)))
    for sym, pos in (starting.get("positions") or {}).items():
        pf.positions[sym] = Position(float(pos["quantity"]), float(pos["avg_price"]))
    fills = [Fill.from_dict(r.data) for r in records if r.kind == "fill"]
    for f in fills:
        pf.apply(f)
    period_fills = [Fill.from_dict(r.data) for r in in_day if r.kind == "fill"]
    mean_equity = sum(e for _, e in curve) / len(curve) if curve else 0.0
    traded = sum(f.notional for f in period_fills)
    decisions = [r.data for r in in_day if r.kind == "decision"]
    rejected = Counter(d["reason"] for d in decisions if d["outcome"] != "accept")
    accepted = sum(1 for d in decisions if d["outcome"] == "accept")
    last_prices: dict[str, float] = {}
    for r in records:
        if r.kind == "mark":
            last_prices.update({k: float(v) for k, v in r.data.get("prices", {}).items()})

    report: dict[str, Any] = {
        "mode": mode,
        "desk": start.data.get("desk"),
        "base_currency": start.data.get("base_currency"),
        "period": {
            "from": curve[0][0] if curve else None,
            "to": curve[-1][0] if curve else None,
            "day": day.isoformat() if day else None,
        },
        "data": start.data.get("data", {}),
        "journal": {
            "ok": check.ok,
            "records": check.records,
            "head": check.head,
            "error": check.error,
        },
        "metrics": {
            **metrics,
            "turnover": traded / mean_equity if mean_equity else 0.0,
            "hit_rate": (pf.winning_trades / pf.closed_trades) if pf.closed_trades else None,
            "closed_trades": pf.closed_trades,
            "fees": sum(f.fee for f in period_fills),
            "slippage": sum(f.slippage_cost for f in period_fills),
            "orders_accepted": accepted,
            "orders_not_filled": sum(rejected.values()),
        },
        "gate_rejections": dict(sorted(rejected.items())),
        "final_book": pf.snapshot(last_prices),
        "kill_switch_events": sum(1 for r in in_day if r.kind == "kill_switch"),
        "advisory_compliance": dict(
            sorted(
                Counter(
                    str(r.data.get("verdict")) for r in in_day if r.kind == "compliance"
                ).items()
            )
        ),
        "caveats": list(start.data.get("caveats") or CAVEATS),
    }
    if start.data.get("kind") == "options":
        ofills = [r.data for r in in_day if r.kind == "option_fill"]
        closes = [f for f in ofills if f["action"] == "close"]
        events = Counter(r.data["event"] for r in in_day if r.kind == "option_event")
        settled = sum(float(r.data.get("cash", 0.0)) for r in in_day if r.kind == "option_event")
        report["metrics"]["fees"] = sum(float(f.get("fees", 0.0)) for f in ofills)
        report["metrics"]["slippage"] = None
        report["metrics"]["closed_trades"] = len(closes)
        report["metrics"]["hit_rate"] = (
            sum(1 for f in closes if float(f.get("pnl", 0.0)) > 0) / len(closes) if closes else None
        )
        report["metrics"]["orders_accepted"] = sum(1 for f in ofills if f["action"] == "open")
        report["metrics"]["turnover"] = None
        last = next((r for r in reversed(records) if r.kind == "mark"), None)
        report["options"] = {
            "strategy": start.data.get("strategy"),
            "structures_opened": sum(1 for f in ofills if f["action"] == "open"),
            "structures_closed_early": len(closes),
            "expiry_events": dict(sorted(events.items())),
            "settlement_cash": settled,
            "greeks_at_end": last.data.get("greeks") if last else None,
        }
        if last is not None:
            report["final_book"] = {
                "cash": last.data["cash"],
                "equity": last.data["equity"],
                "positions": last.data.get("positions", {}),
            }
    if mode == "shadow":
        report["hypothetical_fills"] = [
            {
                **f.to_dict(),
                "mark_price": last_prices.get(f.symbol),
                "hypothetical_pnl": (
                    (last_prices[f.symbol] - f.price) * f.signed_qty - f.fee
                    if f.symbol in last_prices
                    else None
                ),
            }
            for f in period_fills
        ]
    out: dict[str, Any] = json.loads(canonical(report))
    return out


def _pct(v: Any) -> str:
    return "n/a" if v is None else f"{v:+.2%}"


def _num(v: Any, digits: int = 2) -> str:
    return "n/a" if v is None else f"{v:,.{digits}f}"


def render_markdown(rep: dict[str, Any]) -> str:
    m = rep["metrics"]
    synthetic = bool(rep.get("data", {}).get("synthetic"))
    title = {"shadow": "Shadow report", "paper": "Paper report"}.get(rep["mode"], "Sim report")
    if rep.get("options"):
        title = "Options " + title.lower()
    lines = [f"# {title}: {rep.get('desk')}", ""]
    if synthetic:
        lines += [
            "> **SYNTHETIC DATA.** These numbers come from generated sample prices, "
            "not a real market. They show how the desk works and nothing else.",
            "",
        ]
    if rep["mode"] == "shadow":
        lines += [
            "> **Hypothetical.** shadowdesk sent no orders. Every fill below is what the "
            "desk would have done, marked against later prices.",
            "",
        ]
    p = rep["period"]
    jr = rep["journal"]
    turn_x = "" if m["turnover"] is None else "x"
    jstate = "verified" if jr["ok"] else "BROKEN: " + str(jr["error"])
    lines += [
        f"Period: {p['from']} to {p['to']}" + (f" (day {p['day']})" if p.get("day") else ""),
        f"Journal: {jstate}, {jr['records']} records, head `{jr['head'][:16]}`",
        "",
        "## Results",
        "",
        "| Measure | Value |",
        "|---|---|",
        f"| Total return | {_pct(m['total_return'])} |",
        f"| Annualised return | {_pct(m['annualised_return'])} |",
        f"| Sharpe ratio (no risk-free rate) | {_num(m['sharpe'])} |",
        f"| Maximum drawdown | {_pct(-m['max_drawdown'] if m['max_drawdown'] else 0.0)} |",
        f"| Turnover (traded value / average equity) | {_num(m['turnover'])}{turn_x} |",
        f"| Hit rate (closed trades in profit) | "
        f"{'n/a' if m['hit_rate'] is None else format(m['hit_rate'], '.0%')} "
        f"of {m['closed_trades']} |",
        f"| Fees (modelled) | {_num(m['fees'])} {rep.get('base_currency') or ''} |",
        f"| Slippage (modelled) | {_num(m['slippage'])} {rep.get('base_currency') or ''} |",
        f"| Orders filled / not filled | {m['orders_accepted']} / {m['orders_not_filled']} |",
        f"| Kill-switch events | {rep['kill_switch_events']} |",
        "",
        "## Gate rejections",
        "",
    ]
    if rep["gate_rejections"]:
        lines += ["| Reason code | Orders |", "|---|---|"]
        lines += [f"| `{k}` | {v} |" for k, v in rep["gate_rejections"].items()]
    else:
        lines.append("None.")
    book = rep["final_book"]
    lines += [
        "",
        "## Book at the end",
        "",
        f"Cash: {_num(book['cash'])}, equity: {_num(book['equity'])}",
        "",
    ]
    if book["positions"]:
        lines += ["| Symbol | Quantity | Avg price | Last price | Value |", "|---|---|---|---|---|"]
        for s, pos in book["positions"].items():
            if not isinstance(pos, dict):
                lines.append(f"| {s} | {float(pos):g} | | | |")
                continue
            lines.append(
                f"| {s} | {pos['quantity']:g} | {_num(pos['avg_price'])} | "
                f"{_num(pos['price'])} | {_num(pos['value'])} |"
            )
    else:
        lines.append("No open positions.")
    adv = rep.get("advisory_compliance") or {}
    if adv:
        lines += [
            "",
            "## Advisory market-abuse checks (carveout)",
            "",
            "Advisory only: carveout's rules are drafts and the facts are the desk's own "
            "assertions. These verdicts did not change any gate decision.",
            "",
            ", ".join(f"`{k}` {v}" for k, v in adv.items()),
        ]
    opt = rep.get("options")
    if opt:
        g = opt.get("greeks_at_end") or {}
        st = opt.get("strategy") or {}
        lines += [
            "",
            "## Options",
            "",
            f"Template `{st.get('template')}` on {st.get('underlying')}; the chain is "
            "synthetic. Fees are per contract; slippage is a fraction of the bid/ask spread.",
            "",
            f"- Structures opened: {opt['structures_opened']}; closed before expiry: "
            f"{opt['structures_closed_early']}",
            "- At expiry: "
            + (", ".join(f"{k} {v}" for k, v in opt["expiry_events"].items()) or "none"),
            f"- Cash from settlement: {_num(opt['settlement_cash'])}",
            f"- Greeks at the end (base currency): delta {_num(g.get('delta'))}, "
            f"vega {_num(g.get('vega'))} per vol point, theta {_num(g.get('theta'))} a day",
        ]
    if rep["mode"] == "shadow":
        lines += ["", "## Would-be fills, marked to the latest real price", ""]
        hf = rep.get("hypothetical_fills") or []
        if hf:
            lines += [
                "| Time | Symbol | Side | Qty | Fill price | Latest | Hypothetical P&L |",
                "|---|---|---|---|---|---|---|",
            ]
            for f in hf:
                lines.append(
                    f"| {f['ts']} | {f['symbol']} | {f['side']} | {f['quantity']:g} | "
                    f"{_num(f['price'])} | {_num(f['mark_price'])} | "
                    f"{_num(f['hypothetical_pnl'])} |"
                )
        else:
            lines.append("No would-be fills in this period.")
    lines += ["", "## Read this before you rely on any number above", ""]
    lines += [f"- {c}" for c in rep["caveats"]]
    if synthetic:
        lines.append("- The data is synthetic. Results on it say nothing about any real market.")
    return "\n".join(lines) + "\n"


def write_report(run_dir: str | Path, *, day: date | None = None) -> tuple[Path, Path]:
    run = Path(run_dir)
    rep = build_report(run, day=day)
    stem = f"report-{day.isoformat()}" if day else "report"
    md = run / f"{stem}.md"
    js = run / f"{stem}.json"
    md.write_text(render_markdown(rep), encoding="utf-8")
    js.write_text(json.dumps(rep, indent=2, sort_keys=True), encoding="utf-8")
    return md, js


def run_summary(run_dir: Path, events: int | None = None, currency: str = "") -> list[str]:
    """A few plain lines on a run: what fed the proposals, what the gate decided,
    and which regulatory checks ran. Read from the journal only."""
    proposals: list[dict[str, Any]] = []
    outcomes: Counter[str] = Counter()
    verdicts: Counter[str] = Counter()
    proofs: Counter[str] = Counter()
    pack, cited = "", ""
    first_option: tuple[dict[str, Any], dict[str, Any]] | None = None
    option_prop: dict[str, Any] | None = None
    for r in read_journal(Path(run_dir) / "journal.jsonl"):
        if r.kind == "proposal":
            proposals.append(r.data)
            if "structure" in r.data and option_prop is None:
                option_prop = r.data
        elif r.kind == "decision":
            d = r.data
            outcomes[str(d.get("reason") if d.get("outcome") != "accept" else "accept")] += 1
            if option_prop is not None and first_option is None and "structure_id" in d:
                first_option = (option_prop, d)
        elif r.kind == "compliance":
            verdicts[str(r.data.get("verdict"))] += 1
            pack = str(r.data.get("pack", ""))
            findings = (r.data.get("record") or {}).get("findings") or []
            if findings and not cited:
                c = (findings[0].get("cites") or [{}])[0]
                cited = str(c.get("id") or "")
        elif r.kind == "proof":
            proofs[str(r.data.get("engine"))] += 1
    lines: list[str] = []
    feeds: list[str] = []
    ev = (proposals[0].get("evidence") or {}) if proposals else {}
    if "sigc" in ev:
        s = ev["sigc"]
        comp = s.get("compile") or {}
        how = f"compiled by {comp['via']}" if comp.get("checked") else "not compiled (no sigc)"
        feeds.append(
            f"sigc signal {s.get('signal')} ({s.get('file')} {str(s.get('sha256'))[:8]}, {how})"
        )
    if "model" in ev:
        m = ev["model"]
        feeds.append(f"autoxgb model {m.get('model_id')} (card {str(m.get('card_sha256'))[:8]})")
    if option_prop is not None:
        feeds.append(
            f"options template {option_prop['structure'].get('name')} on a synthetic chain"
        )
    if events:
        feeds.append(f"event calendar ({events} events)")
    if feeds:
        lines.append("  inputs:     " + "; ".join(feeds))
    if outcomes:
        acc = outcomes.pop("accept", 0)
        n_rej = sum(outcomes.values())
        rej = ", ".join(f"{k} {v}" for k, v in sorted(outcomes.items()))
        what = "structures" if option_prop is not None else "orders"
        lines.append(
            f"  risk gate:  {acc} {what} accepted, {n_rej} rejected" + (f": {rej}" if rej else "")
        )
    reg: list[str] = []
    if verdicts:
        vs = ", ".join(f"{k} {v}" for k, v in sorted(verdicts.items()))
        reg.append(f"carveout {pack}: {vs} (advisory)" + (f", citing {cited}" if cited else ""))
    more: list[str] = []
    if proofs:
        more += [f"{v} regulog proof records ({k})" for k, v in sorted(proofs.items())]
    pins = {
        c["id"]
        for p in proposals[:1]
        for c in (p.get("citations") or [])
        if str(c.get("id", "")).startswith("lexcore-")
    }
    if pins:
        more.append(f"{len(pins)} lexcore pins cited by every proposal")
    if more:
        reg.append("; ".join(more))
    for i, text in enumerate(reg):
        lines.append(("  regulatory: " if i == 0 else " " * 14) + text)
    if first_option is not None:
        prop, dec = first_option
        legs = prop["structure"].get("legs") or []
        desc = " / ".join(
            f"{'sell' if lg['quantity'] < 0 else 'buy'} {lg['contract']['strike']:g}"
            f"{lg['contract']['right'][0].upper()}"
            for lg in legs
        )
        exp = legs[0]["contract"]["expiry"] if legs else "?"
        ml = (dec.get("metrics") or {}).get("max_loss")
        loss = f"; max loss {ml:,.2f} {currency}".rstrip() if isinstance(ml, int | float) else ""
        lines.append(
            f"  first options proposal: {prop['structure'].get('name')} "
            f"{legs[0]['contract']['underlying'] if legs else ''} {exp}, {desc}{loss}; "
            f"gate: {dec.get('outcome')} ({dec.get('reason')})"
        )
    return lines
