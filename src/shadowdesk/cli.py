"""The ``shadowdesk`` command line (Typer).

Modes: ``sim`` and ``shadow`` send nothing; ``paper`` sends orders only to broker
paper accounts and exchange testnets; ``live`` is designed but not enabled in v0.1.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Annotated

import typer

from shadowdesk import __version__
from shadowdesk.config import load_config
from shadowdesk.data.ratelimit import SourceBackoff
from shadowdesk.models import Mode
from shadowdesk.secrets import install_log_redaction

app = typer.Typer(
    help=(
        "shadowdesk: trading-desk software for your own account. Your agent proposes; a fixed "
        "risk gate decides. Modes: sim, shadow (no orders), paper (test accounts only); live "
        "is not enabled in v0.1. Not investment advice."
    ),
    no_args_is_help=True,
    add_completion=False,
)

ConfigArg = Annotated[Path, typer.Argument(help="Desk config YAML", exists=True, dir_okay=False)]
JsonOpt = Annotated[bool, typer.Option("--json", help="Print JSON")]
KiteAck = Annotated[
    bool,
    typer.Option(
        "--i-have-checked-kite-terms",
        help="Enable the Kite adapter for this run. Off by default; read docs/regulatory.md first.",
    ),
]


def _out(obj: object, as_json: bool, text: str) -> None:
    typer.echo(json.dumps(obj, indent=2, default=str) if as_json else text)


def _version(value: bool) -> None:
    if value:
        typer.echo(f"shadowdesk {__version__}")
        raise typer.Exit()


@app.callback()
def main_callback(
    version: Annotated[
        bool, typer.Option("--version", callback=_version, is_eager=True, help="Show the version")
    ] = False,
) -> None:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    install_log_redaction()


@app.command()
def sim(
    config: ConfigArg,
    decisions: Annotated[
        Path | None,
        typer.Option(
            help="Replay recorded proposals (a decisions JSONL file or an earlier journal)"
        ),
    ] = None,
    out: Annotated[Path | None, typer.Option(help="Run directory")] = None,
    replace: Annotated[
        bool,
        typer.Option(help="Move an existing run aside (it is kept, never deleted) and start again"),
    ] = False,
    as_json: JsonOpt = False,
) -> None:
    """Replay historical bars through the paper broker. Deterministic."""
    from shadowdesk.report import write_report
    from shadowdesk.sim import run_sim

    cfg = load_config(config)
    run_dir = out or cfg.default_run_dir("sim")
    try:
        res = run_sim(cfg, run_dir, decisions=decisions, replace=replace)
    except FileExistsError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(2) from exc
    md, js = write_report(run_dir)
    summary = {
        "run_dir": str(res.run_dir),
        "journal_head": res.head,
        "records": res.records,
        "proposals": res.proposals,
        "fills": res.fills,
        "not_filled": res.rejections,
        "final_equity": round(res.final_equity, 2),
        "report": str(md),
        "report_json": str(js),
    }
    _out(
        summary,
        as_json,
        f"sim done: {res.proposals} proposals, {res.fills} fills, {res.rejections} not filled\n"
        f"journal head {res.head[:16]} ({res.records} records)\nreport: {md}",
    )


@app.command()
def shadow(
    config: ConfigArg,
    cycles: Annotated[int, typer.Option(min=1, help="Decision cycles to run")] = 1,
    interval: Annotated[float, typer.Option(min=5.0, help="Seconds between live cycles")] = 60.0,
    offline: Annotated[
        bool,
        typer.Option(
            help="Rehearse on local bars (data.path or data.offline_path), one bar per cycle"
        ),
    ] = False,
    agent: Annotated[
        str,
        typer.Option(
            help="builtin: the config's strategy proposes; none: only snapshot and mark "
            "(proposals then come from your coding agent over MCP)"
        ),
    ] = "builtin",
    out: Annotated[Path | None, typer.Option(help="Shadow workspace directory")] = None,
    kite_terms: KiteAck = False,
    as_json: JsonOpt = False,
) -> None:
    """Decide in real time and record what the desk would have done. Never sends an order."""
    _run_live_like(config, Mode.SHADOW, cycles, interval, offline, agent, out, kite_terms, as_json)


@app.command()
def paper(
    config: ConfigArg,
    cycles: Annotated[int, typer.Option(min=1, help="Decision cycles to run")] = 1,
    interval: Annotated[float, typer.Option(min=5.0, help="Seconds between cycles")] = 60.0,
    agent: Annotated[str, typer.Option(help="builtin or none (MCP proposals)")] = "builtin",
    out: Annotated[Path | None, typer.Option(help="Paper workspace directory")] = None,
    kite_terms: KiteAck = False,
    as_json: JsonOpt = False,
) -> None:
    """Send orders to a broker paper account or exchange testnet only (Alpaca paper, IB DU
    accounts, Binance/Bybit testnets, OKX demo, Deribit test). Needs a reviewed strategy
    card promoted to paper."""
    _run_live_like(config, Mode.PAPER, cycles, interval, False, agent, out, kite_terms, as_json)


@app.command()
def live(config: ConfigArg) -> None:
    """Live trading. Designed, not enabled: it refuses to start in v0.1."""
    from shadowdesk.execution.base import LIVE_NOT_AVAILABLE

    load_config(config)
    typer.echo(LIVE_NOT_AVAILABLE, err=True)
    raise typer.Exit(4)


def _run_live_like(
    config: Path,
    mode: Mode,
    cycles: int,
    interval: float,
    offline: bool,
    agent: str,
    out: Path | None,
    kite_terms: bool,
    as_json: bool,
) -> None:
    from shadowdesk.execution.base import NotPaperEndpoint
    from shadowdesk.runtime import build_execution, build_feed
    from shadowdesk.shadow import PromotionError, run_shadow

    cfg = load_config(config)
    run_dir = out or cfg.default_run_dir(mode.value)
    try:
        feed = build_feed(cfg, offline=offline, kite_terms_ack=kite_terms)
        execution = build_execution(cfg, mode)
        results = run_shadow(
            cfg,
            run_dir,
            feed,
            cycles=cycles,
            interval=interval,
            offline=offline,
            agent_kind=agent,
            mode=mode,
            execution=execution,
        )
    except SourceBackoff as exc:
        typer.echo(f"stopped: {exc}", err=True)
        raise typer.Exit(3) from exc
    except (RuntimeError, PromotionError, NotPaperEndpoint, ValueError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(2) from exc
    done = "submitted" if mode is Mode.PAPER else "accept"
    filled = sum(1 for r in results for o in r["outcomes"] if o["outcome"] == done)
    other = sum(1 for r in results for o in r["outcomes"] if o["outcome"] != done)
    halted = next((r["halted"] for r in results if r.get("halted")), None)
    what = (
        "hypothetical fill(s)"
        if mode is Mode.SHADOW
        else "order(s) sent to the paper/testnet venue"
    )
    tail = "No orders were sent." if mode is Mode.SHADOW else "Paper/testnet only."
    _out(
        {
            "run_dir": str(run_dir),
            "mode": mode.value,
            "cycles": len(results),
            "done": filled,
            "not_done": other,
            "halted": halted,
            "results": results,
        },
        as_json,
        f"{mode.value}: {len(results)} cycle(s), {filled} {what}, {other} not. {tail}"
        + (f"\nHALTED: {halted}" if halted else "")
        + f"\nworkspace: {run_dir}",
    )


@app.command()
def report(
    run_dir: Annotated[Path, typer.Argument(help="A sim or shadow run directory", exists=True)],
    day: Annotated[
        str | None, typer.Option(help="One day, YYYY-MM-DD (daily shadow report)")
    ] = None,
    as_json: JsonOpt = False,
) -> None:
    """Write the Markdown and JSON report for a run. Local files only."""
    from shadowdesk.report import build_report, write_report

    d = date.fromisoformat(day) if day else None
    md, js = write_report(run_dir, day=d)
    if as_json:
        typer.echo(json.dumps(build_report(run_dir, day=d), indent=2))
    else:
        typer.echo(md.read_text(encoding="utf-8"))
        typer.echo(f"(written to {md} and {js})")


@app.command()
def verify(
    target: Annotated[Path, typer.Argument(help="A run directory or a journal.jsonl", exists=True)],
    as_json: JsonOpt = False,
) -> None:
    """Check the journal's hash chain and the proof and snapshot files it references."""
    from shadowdesk.verify import verify_run

    res = verify_run(target)
    j = res["journal"]
    text = (
        f"journal: {'OK' if j['ok'] else 'BROKEN'} ({j['records']} records, head {j['head'][:16]})"
    )
    if j.get("error"):
        text += f"\n  line {j['line']}: {j['error']}"
    text += (
        f"\nproofs checked: {res['proofs_checked']}, snapshots checked: {res['snapshots_checked']}"
    )
    for p in res["problems"]:
        text += f"\n  {p}"
    _out(res, as_json, text)
    if not res["ok"]:
        raise typer.Exit(1)


@app.command()
def doctor(
    config: Annotated[Path | None, typer.Argument(help="Optional desk config to check")] = None,
    connect: Annotated[
        bool,
        typer.Option(
            help="Also connect (read-only) to the IB gateway and check crypto key permissions"
        ),
    ] = False,
    as_json: JsonOpt = False,
) -> None:
    """Check the install, the read-only guard and (optionally) a desk config."""
    from shadowdesk.doctor import run_doctor

    res = run_doctor(config, connect=connect)
    lines = [
        f"{'ok  ' if c['ok'] else 'FAIL'} {c['check']}: {c['detail']}"
        + (f"\n     fix: {c['fix']}" if not c["ok"] and c["fix"] else "")
        for c in res["checks"]
    ]
    if "integrations" in res:
        lines.append(
            "integrations: " + ", ".join(f"{k}={v}" for k, v in res["integrations"].items())
        )
    _out(res, as_json, "\n".join(lines))
    if not res["ok"]:
        raise typer.Exit(1)


@app.command()
def mcp(
    config: ConfigArg,
    run_dir: Annotated[Path | None, typer.Option(help="Shadow workspace directory")] = None,
    offline: Annotated[bool, typer.Option(help="Serve local bars instead of live data")] = False,
    kite_terms: KiteAck = False,
    mode: Annotated[str, typer.Option(help="shadow (default) or paper")] = "shadow",
) -> None:
    """Run the MCP server on stdio (for Claude Code, Codex and other MCP clients)."""
    from shadowdesk.mcp_server import serve

    m = Mode(mode)
    if m not in (Mode.SHADOW, Mode.PAPER):
        typer.echo("the MCP server runs in shadow or paper mode", err=True)
        raise typer.Exit(2)
    cfg = load_config(config)
    serve(
        cfg,
        run_dir or cfg.default_run_dir(m.value),
        offline=offline,
        kite_terms_ack=kite_terms,
        mode=m,
    )


@app.command()
def venues(as_json: JsonOpt = False) -> None:
    """List installed venue adapters (built-in and plug-ins) and their capabilities."""
    from shadowdesk.venues import load_venues, planned_venues

    installed = {
        k: v.capabilities.to_dict()  # type: ignore[attr-defined]
        for k, v in sorted(load_venues().items())
    }
    planned = [p.to_dict() for p in planned_venues()]
    if as_json:
        typer.echo(json.dumps({"installed": installed, "planned": planned}, indent=2))
        return
    for vid, c in installed.items():
        flags = [
            f
            for f, on in (
                ("local gateway", c["needs_local_gateway"]),
                ("terms ack", c["requires_user_terms_ack"]),
                ("keys", c["needs_keys"]),
            )
            if on
        ]
        typer.echo(
            f"{vid:8} {c['name']}  [{', '.join(c['asset_classes'])}] "
            f"data: {', '.join(c['data_kinds'])}; ccy {c['currency']}; region "
            f"{', '.join(c['region'])}"
            + (f"; needs {', '.join(flags)}" if flags else "")
            + (f"; extra: {c['extra']}" if c["extra"] else "")
        )
    typer.echo(
        f"\nplanned ({len(planned)}): "
        + ", ".join(p["id"] for p in planned)
        + "  (see docs/venues.md)"
    )


kb_app = typer.Typer(help="The knowledge base: strategy cards, notes, mandates, artefacts.")
app.add_typer(kb_app, name="kb")


def _kb(config: Path) -> tuple[object, object]:
    from shadowdesk.knowledge import KnowledgeBase

    cfg = load_config(config)
    return cfg, KnowledgeBase(cfg.knowledge_dir())


@kb_app.command("check")
def kb_check(config: ConfigArg, as_json: JsonOpt = False) -> None:
    """Validate every item (front matter, artefact hashes)."""
    from shadowdesk.knowledge import KnowledgeBase

    cfg = load_config(config)
    kb = KnowledgeBase(cfg.knowledge_dir())
    problems = kb.check()
    n = len(kb.items())
    _out(
        {"items": n, "problems": problems},
        as_json,
        f"{n} items; "
        + (
            "no problems"
            if not problems
            else "\n".join(f"  {k}: {'; '.join(v)}" for k, v in problems.items())
        ),
    )
    if problems:
        raise typer.Exit(1)


@kb_app.command("search")
def kb_search(config: ConfigArg, query: str, limit: int = 10) -> None:
    """Full-text search (local SQLite FTS5 index)."""
    from shadowdesk.knowledge import KnowledgeBase, build_index, search

    cfg = load_config(config)
    db = cfg.default_run_dir("shadow") / "knowledge.sqlite"
    build_index(KnowledgeBase(cfg.knowledge_dir()), db)
    for hit in search(db, query, limit):
        typer.echo(
            f"{hit['id']} ({hit['kind']}, {hit['status']}): {hit['title']}\n    {hit['snippet']}"
        )


@kb_app.command("new")
def kb_new(
    config: ConfigArg,
    kind: Annotated[
        str,
        typer.Option(
            help="strategy-card, research-note, hypothesis, post-mortem, mandate or artefact"
        ),
    ],
    title: Annotated[str, typer.Option()],
    as_person: Annotated[str | None, typer.Option("--as", help="Your id in team.yaml")] = None,
    body: Annotated[str, typer.Option(help="Text")] = "",
) -> None:
    """Write a new draft item, authored by you."""
    from shadowdesk.journal import Journal
    from shadowdesk.knowledge import KnowledgeBase
    from shadowdesk.team import Team

    cfg = load_config(config)
    team = Team.load(cfg.team_path())
    actor = team.actor(as_person)
    item = KnowledgeBase(cfg.knowledge_dir()).write(kind=kind, title=title, body=body, author=actor)
    run = cfg.default_run_dir("shadow")
    Journal(run / "journal.jsonl").append(
        "knowledge", {"event": "write", **item.citation()}, datetime.now(UTC), actor=actor
    )
    typer.echo(f"wrote {item.path} (draft)")


def _approve(
    cfg: object,
    item_id: str,
    as_person: str | None,
    solo: bool,
    what: str,
    fields: dict[str, object],
) -> None:
    from shadowdesk.journal import Journal
    from shadowdesk.knowledge import KnowledgeBase
    from shadowdesk.team import Team, check_approval

    assert hasattr(cfg, "knowledge_dir")
    kb = KnowledgeBase(cfg.knowledge_dir())
    item = kb.get(item_id)
    team = Team.load(cfg.team_path())  # type: ignore[attr-defined]
    approver = team.actor(as_person)
    proposer = str(item.meta.get("promotion_requested_by") or item.meta.get("author"))
    res = check_approval(team, proposer=proposer, approver=approver, solo=solo)
    run = cfg.default_run_dir("shadow")  # type: ignore[attr-defined]
    Journal(run / "journal.jsonl").append(
        "approval",
        {
            "what": what,
            "item": item.citation(),
            "proposer": proposer,
            "approver": approver,
            **res.to_dict(),
            "fields": fields,
        },
        datetime.now(UTC),
        actor=approver,
    )
    if not res.ok:
        typer.echo(f"refused: {res.reason}", err=True)
        raise typer.Exit(1)
    updated = kb.update(item_id, **fields)
    typer.echo(f"{what}: {item_id} ({res.reason}); sha256 {updated.sha256[:16]}")


@app.command()
def review(
    config: ConfigArg,
    item_id: str,
    as_person: Annotated[str | None, typer.Option("--as", help="Your id in team.yaml")] = None,
    solo: Annotated[
        bool,
        typer.Option(help="Single-user mode: acknowledge self-approval (recorded in the journal)"),
    ] = False,
) -> None:
    """Mark a knowledge item reviewed. The reviewer may not be its author (unless --solo)."""
    from shadowdesk.team import Team

    cfg = load_config(config)
    approver = Team.load(cfg.team_path()).actor(as_person)
    _approve(
        cfg,
        item_id,
        as_person,
        solo,
        "review",
        {"status": "reviewed", "reviewed": date.today().isoformat(), "reviewed_by": approver},
    )


@app.command()
def promote(
    config: ConfigArg,
    item_id: str,
    to: Annotated[str, typer.Option(help="shadow or paper (live lands in v0.2)")],
    as_person: Annotated[str | None, typer.Option("--as", help="Your id in team.yaml")] = None,
    solo: Annotated[bool, typer.Option(help="Single-user mode: acknowledge self-approval")] = False,
) -> None:
    """Promote a reviewed strategy card to the next stage. The approver may not be the
    card's author (or whoever requested the promotion)."""
    from shadowdesk.execution.base import LIVE_NOT_AVAILABLE
    from shadowdesk.knowledge import KnowledgeBase

    if to == "live":
        typer.echo(LIVE_NOT_AVAILABLE, err=True)
        raise typer.Exit(4)
    if to not in ("shadow", "paper"):
        typer.echo("--to must be shadow or paper", err=True)
        raise typer.Exit(2)
    cfg = load_config(config)
    card = KnowledgeBase(cfg.knowledge_dir()).get(item_id)
    if card.kind != "strategy-card":
        typer.echo(f"{item_id} is not a strategy card", err=True)
        raise typer.Exit(2)
    if card.status != "reviewed" and to != "shadow":
        typer.echo(
            f"{item_id} is {card.status}; it must be reviewed before promotion past shadow",
            err=True,
        )
        raise typer.Exit(1)
    _approve(cfg, item_id, as_person, solo, f"promote to {to}", {"stage": to})


@app.command("sample-data")
def sample_data(
    out: Annotated[Path, typer.Option(help="Directory for the CSV files")] = Path("examples/data"),
) -> None:
    """Write the bundled SYNTHETIC sample bars (not real prices)."""
    from shadowdesk.data.synthetic import write_sample

    for kind in ("crypto", "nse"):
        p = write_sample(kind, out / f"synthetic_{kind}_daily.csv")
        typer.echo(f"wrote {p} (synthetic)")


@app.command()
def halt(
    run_dir: Annotated[Path, typer.Argument(help="Shadow workspace", exists=True, file_okay=False)],
    reason: Annotated[str, typer.Option(help="Why you are halting")],
) -> None:
    """Kill switch: block all new exposure in a shadow workspace until reset."""
    from shadowdesk.journal import Journal
    from shadowdesk.shadow import halt_flag

    halt_flag(run_dir).write_text(reason + "\n", encoding="utf-8")
    Journal(run_dir / "journal.jsonl").append(
        "kill_switch", {"manual": True, "reason": reason}, datetime.now(UTC)
    )
    typer.echo(f"halted: {run_dir} (only reducing orders pass until reset-kill-switch)")


@app.command("reset-kill-switch")
def reset_kill_switch(
    run_dir: Annotated[Path, typer.Argument(help="Shadow workspace", exists=True, file_okay=False)],
    reason: Annotated[str, typer.Option(help="Why it is safe to resume")],
) -> None:
    """Reset the drawdown kill switch or a manual halt. Recorded in the journal."""
    from shadowdesk.journal import Journal
    from shadowdesk.shadow import halt_flag

    flag = halt_flag(run_dir)
    if flag.exists():
        flag.unlink()
    Journal(run_dir / "journal.jsonl").append(
        "kill_switch_reset", {"reason": reason}, datetime.now(UTC)
    )
    typer.echo("kill switch reset")


def main() -> None:
    app()


if __name__ == "__main__":
    main()
