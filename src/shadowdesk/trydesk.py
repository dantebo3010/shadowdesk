"""``shadowdesk try``: the five-minute tour, fully offline, on SYNTHETIC data.

1. ``init`` a starter desk into a fresh directory;
2. ``sim`` all three strategies (crypto momentum, equity trend, NIFTY put spread);
3. rehearse a short shadow session (crypto momentum, recorded bars);
4. write reports and verify every journal.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from shadowdesk.config import load_config, strategy_names
from shadowdesk.options.disclosure import OPTIONS_RISK_DISCLOSURE
from shadowdesk.report import build_report, write_report
from shadowdesk.runtime import build_feed
from shadowdesk.scaffold import init_desk
from shadowdesk.shadow import run_shadow
from shadowdesk.sim import run_sim
from shadowdesk.verify import verify_run


def run_try(
    target: Path, *, shadow_cycles: int = 5, echo: Callable[[str], None] = print
) -> dict[str, Any]:
    init_desk(target)
    config = target / "desk" / "config.yaml"
    runs = target / "runs"
    out: dict[str, Any] = {"desk": str(config), "strategies": {}, "verify": {}}
    echo(f"1. Wrote a starter desk: {config}")
    echo("   (data is SYNTHETIC: generated prices, not a real market)")
    echo("2. Simulating each strategy...")
    for name in strategy_names(config):
        cfg = load_config(config, name)
        if cfg.strategy.get("kind") == "options":
            echo("")
            echo(OPTIONS_RISK_DISCLOSURE)
            echo("")
        run = runs / f"{name}-sim"
        res = run_sim(cfg, run)
        write_report(run)
        rep = build_report(run)
        m = rep["metrics"]
        out["strategies"][name] = {
            "run": str(run),
            "metrics": m,
            "rejections": rep["gate_rejections"],
        }
        rej = ", ".join(f"{k} {v}" for k, v in rep["gate_rejections"].items()) or "none"
        echo(
            f"   {name}: {res.proposals} proposals, {res.fills} fills; "
            f"return {m['total_return']:+.2%}, max drawdown {m['max_drawdown']:.2%}; "
            f"gate rejections: {rej}"
        )
    cfg = load_config(config, "crypto-momentum")
    shadow_dir = runs / "crypto-momentum-shadow"
    feed = build_feed(cfg, offline=True)
    results = run_shadow(cfg, shadow_dir, feed, cycles=shadow_cycles, offline=True)
    write_report(shadow_dir)
    would = sum(1 for r in results for o in r["outcomes"] if o["outcome"] == "accept")
    echo(
        f"3. Shadow rehearsal: {len(results)} cycles on recorded bars, {would} would-be "
        "fills. No orders were sent."
    )
    out["shadow"] = {"run": str(shadow_dir), "cycles": len(results), "would_fill": would}
    echo("4. Verifying every journal...")
    for run in sorted(p for p in runs.iterdir() if (p / "journal.jsonl").is_file()):
        v = verify_run(run)
        out["verify"][run.name] = v["ok"]
        echo(
            f"   {run.name}: {'OK' if v['ok'] else 'BROKEN'} "
            f"({v['journal']['records']} records, head {v['journal']['head'][:16]})"
        )
    out["ok"] = all(out["verify"].values())
    echo("")
    echo(f"Reports: {runs}/*/report.md")
    echo(
        "Next: `shadowdesk doctor desk/config.yaml` lists what shadow on real data and paper need."
    )
    echo(
        "Not investment advice. Trading can lose money. shadowdesk is software you run "
        "yourself; it is not a fund, adviser or broker."
    )
    return out
