"""The ``shadowdesk`` command line (Typer).

Modes: ``sim`` and ``shadow`` send nothing; ``paper`` sends orders only to broker
paper accounts and exchange testnets; ``live`` is designed but not enabled in v0.1.
"""

from __future__ import annotations

import json
import logging
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Annotated, Any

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
StrategyOpt = Annotated[
    str | None,
    typer.Option("--strategy", "-s", help="Strategy name in a multi-strategy desk config"),
]
JsonOpt = Annotated[bool, typer.Option("--json", help="Print JSON")]
KiteAck = Annotated[
    bool,
    typer.Option(
        "--i-have-checked-kite-terms",
        help="Enable the Kite adapter for this run. Off by default; read docs/regulatory.md first.",
    ),
]


def default_config(config: Path | None) -> Path:
    """The desk config to use when none is given (the MCP server's one-line install)."""
    import importlib.util
    import os

    if config is not None:
        return config
    env = os.environ.get("SHADOWDESK_CONFIG")
    if env:
        return Path(env)
    local = Path("desk/config.yaml")
    if local.is_file():
        return local
    home = Path(os.environ.get("SHADOWDESK_HOME") or Path.home() / ".shadowdesk")
    stack = home / "desk" / "stack.yaml"
    # The stack desk once `shadowdesk setup` has run, if this Python has the stack
    # (a `uvx` environment does not; it gets the starter desk instead).
    if stack.is_file() and importlib.util.find_spec("carveout") is not None:
        return stack
    cfg = home / "desk" / "config.yaml"
    if not cfg.is_file():
        from shadowdesk.scaffold import init_desk

        init_desk(home)
    return cfg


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
            help="Re-run recorded proposals (a decisions JSONL file or an earlier journal)"
        ),
    ] = None,
    out: Annotated[Path | None, typer.Option(help="Run directory")] = None,
    replace: Annotated[
        bool,
        typer.Option(help="Move an existing run aside (it is kept, never deleted) and start again"),
    ] = False,
    strategy: StrategyOpt = None,
    as_json: JsonOpt = False,
) -> None:
    """Run historical bars through the paper broker. Deterministic.

    On a multi-strategy desk (``shadowdesk init``), runs every strategy unless
    ``--strategy`` picks one; each gets its own run directory under ``--out``."""
    from shadowdesk.config import strategy_names

    names = strategy_names(config)
    if strategy is None and len(names) > 1:
        summaries = [
            _sim_one(config, n, (out / n) if out else None, decisions, replace) for n in names
        ]
        _out(
            summaries,
            as_json,
            "\n\n".join(f"[{n}]\n{x['text']}" for n, x in zip(names, summaries, strict=True)),
        )
        return
    one = _sim_one(config, strategy, out, decisions, replace)
    _out(one, as_json, one["text"])


def _sim_one(
    config: Path, strategy: str | None, out: Path | None, decisions: Path | None, replace: bool
) -> dict[str, Any]:
    from shadowdesk.report import write_report
    from shadowdesk.sim import run_sim

    cfg = load_config(config, strategy)
    run_dir = out or cfg.default_run_dir("sim")
    try:
        res = run_sim(cfg, run_dir, decisions=decisions, replace=replace)
    except (FileExistsError, ValueError) as exc:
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
    from shadowdesk.integrations.eventindex import load_calendar
    from shadowdesk.report import run_summary

    cal = (cfg.events or {}).get("calendar")
    # The options sim does not use the event overlay; the stock and crypto gate does.
    use_events = cal and cfg.strategy.get("kind") != "options"
    n_events = len(load_calendar(cfg.resolve(str(cal)))) if use_events else None
    lines = run_summary(res.run_dir, n_events, cfg.base_currency)
    summary["summary"] = lines
    summary["text"] = "\n".join(
        [
            f"sim done: {res.proposals} proposals, {res.fills} fills, {res.rejections} not filled",
            *lines,
            f"journal head {res.head[:16]} ({res.records} records)",
            f"report: {md}",
        ]
    )
    return summary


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
    strategy: StrategyOpt = None,
    as_json: JsonOpt = False,
) -> None:
    """Decide in real time and record what the desk would have done. Never sends an order."""
    _run_live_like(
        config, Mode.SHADOW, cycles, interval, offline, agent, out, kite_terms, as_json, strategy
    )


@app.command()
def paper(
    config: ConfigArg,
    cycles: Annotated[int, typer.Option(min=1, help="Decision cycles to run")] = 1,
    interval: Annotated[float, typer.Option(min=5.0, help="Seconds between cycles")] = 60.0,
    agent: Annotated[str, typer.Option(help="builtin or none (MCP proposals)")] = "builtin",
    out: Annotated[Path | None, typer.Option(help="Paper workspace directory")] = None,
    kite_terms: KiteAck = False,
    strategy: StrategyOpt = None,
    as_json: JsonOpt = False,
) -> None:
    """Send orders to a broker paper account or exchange testnet only (Alpaca paper, IB DU
    accounts, Binance/Bybit testnets, OKX demo, Deribit test). Needs a reviewed strategy
    card promoted to paper."""
    _run_live_like(
        config, Mode.PAPER, cycles, interval, False, agent, out, kite_terms, as_json, strategy
    )


@app.command()
def live(config: ConfigArg, strategy: StrategyOpt = None) -> None:
    """Live trading. Designed, not enabled: it refuses to start in v0.1."""
    from shadowdesk.execution.base import LIVE_NOT_AVAILABLE

    load_config(config, strategy)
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
    strategy: str | None = None,
) -> None:
    from shadowdesk.execution.base import NotPaperEndpoint
    from shadowdesk.runtime import build_execution, build_feed
    from shadowdesk.shadow import PromotionError, run_shadow

    cfg = load_config(config, strategy)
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
    stack: Annotated[
        bool, typer.Option(help="Also check every stack component (what setup installs)")
    ] = True,
    as_json: JsonOpt = False,
) -> None:
    """Check the install, the read-only guard, the stack and (optionally) a desk config."""
    from shadowdesk.doctor import run_doctor, stack_lines

    res = run_doctor(config, connect=connect, stack=stack)
    lines = [
        f"{'ok  ' if c['ok'] else 'FAIL'} {c['check']}: {c['detail']}"
        + (f"\n     fix: {c['fix']}" if not c["ok"] and c["fix"] else "")
        for c in res["checks"]
    ]
    if "stack" in res:
        lines += stack_lines(res["stack"])
    if "integrations" in res:
        lines.append(
            "integrations: " + ", ".join(f"{k}={v}" for k, v in res["integrations"].items())
        )
    for strat, steps in (res.get("next_steps") or {}).items():
        lines.append(f"\nnext steps for {strat}:")
        for step, needs in steps.items():
            lines.append(f"  {step}: " + ("ready" if not needs else ""))
            lines += [f"    - {n}" for n in needs]
    _out(res, as_json, "\n".join(lines))
    if not res["ok"]:
        raise typer.Exit(1)


@app.command()
def mcp(
    config: Annotated[
        Path | None,
        typer.Argument(
            help="Desk config. Default: $SHADOWDESK_CONFIG, then ./desk/config.yaml, then a "
            "starter desk in ~/.shadowdesk (created on first use, synthetic data)",
            dir_okay=False,
        ),
    ] = None,
    run_dir: Annotated[Path | None, typer.Option(help="Shadow workspace directory")] = None,
    offline: Annotated[bool, typer.Option(help="Serve local bars instead of live data")] = False,
    kite_terms: KiteAck = False,
    mode: Annotated[str, typer.Option(help="shadow (default) or paper")] = "shadow",
    strategy: StrategyOpt = None,
    list_tools: Annotated[
        bool,
        typer.Option(
            "--list-tools",
            help="Start the server on stdio as an MCP client would, list its tools and stop",
        ),
    ] = False,
) -> None:
    """Run the MCP server on stdio (for Claude Code, Codex and other MCP clients)."""
    from shadowdesk.mcp_server import list_tools_over_stdio, serve

    m = Mode(mode)
    if m not in (Mode.SHADOW, Mode.PAPER):
        typer.echo("the MCP server runs in shadow or paper mode", err=True)
        raise typer.Exit(2)
    path = default_config(config)
    if list_tools:
        tools = list_tools_over_stdio(path, strategy)
        typer.echo(f"shadowdesk MCP server on stdio: {len(tools)} tools ({path.name})")
        for t in tools:
            typer.echo(f"  {t['name']:20} {t['kind']:8} {t['title']}")
        typer.echo("None of them sends an order: propose_orders goes through the risk gate.")
        return
    cfg = load_config(path, strategy)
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
    from shadowdesk.terms import AVOID
    from shadowdesk.venues import load_venues, planned_venues

    installed = {
        k: v.capabilities.to_dict()  # type: ignore[attr-defined]
        for k, v in sorted(load_venues().items())
    }
    planned = [p.to_dict() for p in planned_venues() if p.id not in AVOID]
    if as_json:
        out = {"installed": installed, "planned": planned, "avoid": AVOID}
        typer.echo(json.dumps(out, indent=2))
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
    typer.echo(
        f"avoid ({len(AVOID)}): "
        + ", ".join(sorted(AVOID))
        + "  (their API terms; see docs/venues.md)"
    )


kb_app = typer.Typer(help="The knowledge base: strategy cards, notes, mandates, artefacts.")
app.add_typer(kb_app, name="kb")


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


@kb_app.command("pin-lexcore")
def kb_pin_lexcore(
    config: ConfigArg,
    provision_id: Annotated[str, typer.Argument(help="Leaf id, e.g. eurlex:32023R1114:art89(1)")],
    as_person: Annotated[str | None, typer.Option("--as", help="Your id in team.yaml")] = None,
) -> None:
    """Pin a lexcore provision (id and SHA-256) as a draft knowledge item."""
    from shadowdesk.integrations.lexcore import LexcoreError, pin_provision
    from shadowdesk.journal import Journal
    from shadowdesk.knowledge import KnowledgeBase
    from shadowdesk.team import Team

    cfg = load_config(config)
    actor = Team.load(cfg.team_path()).actor(as_person)
    try:
        pin = pin_provision(provision_id)
    except LexcoreError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(2) from exc
    m = pin["meta"]
    extra = {k: v for k, v in m.items() if k not in ("id", "kind", "title", "artefact")}
    item = KnowledgeBase(cfg.knowledge_dir()).write(
        kind="artefact",
        title=m["title"],
        body=pin["body"],
        author=actor,
        artefact=m["artefact"],
        item_id=m["id"],
        extra=extra,
    )
    Journal(cfg.desk_journal_path()).append(
        "knowledge", {"event": "pin-lexcore", **item.citation()}, datetime.now(UTC), actor=actor
    )
    typer.echo(f"pinned {provision_id} as {item.id} ({item.path})")


@kb_app.command("export-regllm")
def kb_export_regllm(
    config: ConfigArg,
    out: Annotated[Path, typer.Argument(help="Directory for regllm provision files")],
) -> None:
    """Write the desk's pinned regulation (lexcore pins) as regllm provision files.

    Then `regllm build OUT -o records/` turns them into source-traceable training
    and test records. Only pins whose text lexcore may store are written."""
    from shadowdesk.integrations.regllm import export_pins
    from shadowdesk.knowledge import KnowledgeBase

    cfg = load_config(config)
    res = export_pins(KnowledgeBase(cfg.knowledge_dir()), out)
    typer.echo(f"wrote {len(res['written'])} provision files to {out}")
    for skipped, why in res["skipped"].items():
        typer.echo(f"  skipped {skipped}: {why}")
    if res["written"]:
        from shadowdesk.stack import tilde, which

        exe = which("regllm")
        regllm = tilde(exe) if exe else "regllm (shadowdesk setup installs it)"
        typer.echo(f"next: {regllm} build {out} -o {out.parent / 'regllm-records'}")


def _approve(
    cfg: Any, item_id: str, as_person: str | None, solo: bool, what: str, fields: dict[str, Any]
) -> None:
    from shadowdesk.journal import Journal, read_journal
    from shadowdesk.knowledge import KnowledgeBase
    from shadowdesk.team import Team, check_approval, request_fingerprint

    kb = KnowledgeBase(cfg.knowledge_dir())
    item = kb.get(item_id)
    team = Team.load(cfg.team_path())
    approver = team.actor(as_person)
    proposer = str(item.meta.get("promotion_requested_by") or item.meta.get("author"))
    fp = request_fingerprint(what, item.citation(), fields)
    jpath = cfg.desk_journal_path()
    used = (
        frozenset(
            str(r.data.get("fingerprint"))
            for r in read_journal(jpath)
            if r.kind == "approval" and r.data.get("ok")
        )
        if jpath.is_file()
        else frozenset()
    )
    res = check_approval(
        team, proposer=proposer, approver=approver, solo=solo, fingerprint=fp, used=used
    )
    Journal(jpath).append(
        "approval",
        {
            "what": what,
            "item": item.citation(),
            "proposer": proposer,
            "approver": approver,
            "fingerprint": fp,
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


@app.command()
def init(
    directory: Annotated[Path, typer.Argument(help="Where to create desk/")] = Path("."),
    force: Annotated[bool, typer.Option(help="Overwrite the starter files")] = False,
    country: Annotated[
        str | None,
        typer.Option(
            help="Your country of residence (ISO code, e.g. IN, US, GB). Some crypto venues "
            "restrict some countries; shadowdesk refuses those venues for you."
        ),
    ] = None,
) -> None:
    """Create a ready-to-run desk with safe, commented defaults and SYNTHETIC data."""
    from shadowdesk.scaffold import init_desk

    try:
        files = init_desk(directory, force=force, country=country)
    except FileExistsError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(2) from exc
    typer.echo(f"wrote {len(files)} files under {directory / 'desk'}")
    typer.echo(f"next: shadowdesk sim {directory / 'desk' / 'config.yaml'}")


@app.command("try")
def try_cmd(
    directory: Annotated[
        Path | None,
        typer.Option("--dir", help="Where to put the tour (default: a new temporary directory)"),
    ] = None,
    as_json: JsonOpt = False,
) -> None:
    """The five-minute tour: init, sim three strategies, a shadow rehearsal, reports and
    journal verification. Offline, on SYNTHETIC data."""
    import tempfile

    from shadowdesk.trydesk import run_try

    target = directory or Path(tempfile.mkdtemp(prefix="shadowdesk-try-"))
    res = run_try(target, echo=(lambda _m: None) if as_json else typer.echo)
    if as_json:
        typer.echo(json.dumps(res, indent=2, default=str))
    if not res["ok"]:
        raise typer.Exit(1)


@app.command()
def setup(
    only: Annotated[
        str | None, typer.Option(help="Comma-separated components to install (default: all)")
    ] = None,
    skip: Annotated[
        str | None, typer.Option(help="Comma-separated components to leave out")
    ] = None,
    print_only: Annotated[
        bool,
        typer.Option("--print", help="Show what would be fetched, and its pins; fetch nothing"),
    ] = False,
    desk: Annotated[
        bool, typer.Option(help="Also write the stack desk (desk/stack.yaml) after installing")
    ] = True,
    as_json: JsonOpt = False,
) -> None:
    """Fetch every stack component at its pinned version and wire them into a desk.

    Python packages come from GitHub at pinned commits, sigc and m9m are built
    from pinned commits, grite (and m9m without Go) are release files checked
    against their SHA-256. Run once after installing; everything after runs
    offline. Never asks for or stores a key."""
    from shadowdesk.stack import SetupError, selected, stack_home
    from shadowdesk.stackdesk import run_setup

    o = [x.strip() for x in only.split(",") if x.strip()] if only else None
    k = [x.strip() for x in skip.split(",") if x.strip()] if skip else None
    try:
        comps = selected(o, k)
    except SetupError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(2) from exc
    home = stack_home()
    if print_only:
        for c in comps:
            where = c.spec() if c.kind == "python" else f"github.com/{c.repo} {c.rev}"
            if c.kind == "release" or c.assets:
                where += " (release sha256 pinned per platform)"
            typer.echo(f"{c.name:10} {c.kind:8} {where}")
        typer.echo(f"into: {home} (and this Python: {sys.executable})")
        return
    res = run_setup(
        home, only=o, skip=k, desk=desk, echo=(lambda _m: None) if as_json else typer.echo
    )
    if as_json:
        typer.echo(json.dumps(res, indent=2))
    if not res["ok"]:
        raise typer.Exit(1)


@app.command()
def install(
    client: Annotated[
        str | None,
        typer.Argument(
            help="claude-code, codex, gemini, cursor, vscode, windsurf, claude-desktop or m9m"
        ),
    ] = None,
    print_only: Annotated[
        bool, typer.Option("--print", help="Show the change; write nothing")
    ] = False,
    list_clients: Annotated[bool, typer.Option("--list", help="Show detected clients")] = False,
    force: Annotated[bool, typer.Option(help="Replace an existing shadowdesk entry")] = False,
) -> None:
    """Add shadowdesk's MCP server to an agent tool's config. Never touches other servers."""
    from shadowdesk import install as inst

    if list_clients or client is None:
        for d in inst.detect():
            mark = "found  " if d["detected"] else "not found"
            has = " (shadowdesk already added)" if d["has_shadowdesk"] else ""
            typer.echo(f"{mark} {d['client']:15} {d['config']}{has}")
        return
    if client == "m9m":
        typer.echo(inst.M9M_TEXT.format(one_line=inst.CLIENTS["claude-code"].one_line))
        return
    try:
        res = inst.install(client, write=not print_only, force=force)
    except inst.InstallError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(2) from exc
    if print_only:
        typer.echo(
            f"# merged into {res['path']} (not written; other entries kept)\n{res['snippet']}"
        )
    elif res["written"]:
        typer.echo(f"added shadowdesk to {res['path']}")
    else:
        typer.echo(f"{res['path']} already has a shadowdesk entry; left as is (--force replaces)")
    typer.echo(f"one-line alternative: {res['one_line']}")
    typer.echo(f"first prompt to try: {res['first_prompt']}")


@app.command("sample-data")
def sample_data(
    out: Annotated[Path, typer.Option(help="Directory for the CSV files")] = Path("examples/data"),
) -> None:
    """Write the bundled SYNTHETIC sample bars (not real prices)."""
    from shadowdesk.data.synthetic import write_sample

    for kind in ("crypto", "nse", "us", "india"):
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
