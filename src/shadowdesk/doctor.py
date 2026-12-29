"""``shadowdesk doctor``: check the install and a desk config, without sending anything."""

from __future__ import annotations

import importlib.util
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any

from shadowdesk import __version__
from shadowdesk.config import DeskConfig, load_config, strategy_names
from shadowdesk.data.base import ADAPTERS, forbidden_methods
from shadowdesk.runtime import integration_status, kite_acknowledged
from shadowdesk.secrets import SecretStore
from shadowdesk.venues import load_venues


def stack_report(home: Path | None = None) -> dict[str, Any]:
    """Every stack component: installed, version, pin, a working check and a fix hint."""
    import yaml

    from shadowdesk.stack import stack_config, stack_home, status

    rows = [s.to_dict() for s in status(home)]
    cfg = stack_config(home)
    desk: dict[str, Any] = {"config": str(cfg), "ok": cfg.is_file()}
    if cfg.is_file():
        raw = yaml.safe_load(cfg.read_text(encoding="utf-8")) or {}
        desk["strategies"] = list(raw.get("strategies") or {})
    return {
        "home": str(home or stack_home()),
        "components": rows,
        "desk": desk,
        "ok": all(r["status"] == "ok" for r in rows) and desk["ok"],
    }


MARK = {"ok": "ok  ", "warn": "warn", "missing": "MISS", "broken": "FAIL"}


def stack_lines(rep: dict[str, Any]) -> list[str]:
    """Doctor's text for the stack section: one line per component."""
    from shadowdesk.stack import tilde

    lines = [
        f"stack in {tilde(rep['home'])} (pins: shadowdesk/stack.py; install: shadowdesk setup)"
    ]
    for r in rep["components"]:
        lines.append(
            f"{MARK[r['status']]} {r['component']:10} {r['role']:20} {r['version'][:9]:9} "
            f"{r['pin'][:8]:8} {r['detail']}"
        )
        if r["status"] != "ok" and r["fix"]:
            lines.append(f"     fix: {r['fix']}")
    d = rep["desk"]
    if d["ok"]:
        lines.append(
            f"ok   {'desk':10} {tilde(d['config'])} ({len(d.get('strategies', []))} strategies, "
            "synthetic data, offline)"
        )
    else:
        lines.append(f"MISS {'desk':10} no stack desk yet\n     fix: shadowdesk setup")
    n = sum(1 for r in rep["components"] if r["status"] == "ok")
    lines.append(f"stack: {n} of {len(rep['components'])} components working")
    return lines


def secrets_file_checks(path: Path) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    try:
        result = subprocess.run(
            ["git", "check-ignore", "-q", "--", str(path)],
            cwd=path.parent,
            capture_output=True,
            check=False,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        checks.append(
            {
                "check": "secrets file git-ignored",
                "ok": True,
                "detail": "skipped: git unavailable",
                "fix": "",
            }
        )
    else:
        if result.returncode == 0:
            checks.append(
                {
                    "check": "secrets file git-ignored",
                    "ok": True,
                    "detail": f"{path} is git-ignored",
                    "fix": "",
                }
            )
        elif result.returncode == 1:
            checks.append(
                {
                    "check": "secrets file git-ignored",
                    "ok": False,
                    "detail": f"WARNING: {path} is not git-ignored",
                    "fix": "add it to .gitignore",
                }
            )
        else:
            checks.append(
                {
                    "check": "secrets file git-ignored",
                    "ok": True,
                    "detail": "skipped: not inside a git work tree",
                    "fix": "",
                }
            )
    if sys.platform == "win32":
        checks.append(
            {
                "check": "secrets file permissions",
                "ok": True,
                "detail": "skipped on Windows",
                "fix": "",
            }
        )
    else:
        mode = stat.S_IMODE(path.stat().st_mode)
        too_open = bool(mode & 0o077)
        checks.append(
            {
                "check": "secrets file permissions",
                "ok": not too_open,
                "detail": f"{path} mode {mode:04o}",
                "fix": f"chmod 600 {path}" if too_open else "",
            }
        )
    return checks


def run_doctor(
    config: str | Path | None = None,
    *,
    connect: bool = False,
    inject: dict[str, Any] | None = None,
    stack: bool = False,
) -> dict[str, Any]:
    """Check the install and a config. ``connect`` also talks to gateways and exchanges
    (read-only calls): the IB gateway, and crypto key permissions. ``stack`` adds the
    status of every component ``shadowdesk setup`` installs (offline checks)."""
    inject = inject or {}
    checks: list[dict[str, Any]] = []

    def add(name: str, ok: bool, detail: str, fix: str = "") -> None:
        checks.append({"check": name, "ok": ok, "detail": detail, "fix": fix})

    add(
        "python",
        sys.version_info >= (3, 11),
        sys.version.split()[0],
        "install Python 3.11 or newer",
    )
    add("shadowdesk", True, __version__)
    add(
        "mcp sdk",
        importlib.util.find_spec("mcp") is not None,
        "official MCP Python SDK 2.x",
        "uv sync",
    )
    venues = load_venues()
    bad = {name: forbidden_methods(cls) for name, cls in {**ADAPTERS, **venues}.items()}
    add(
        "read-only data adapters",
        not any(bad.values()),
        f"{len(venues)} venue adapters, none with an order method"
        if not any(bad.values())
        else str(bad),
    )
    out: dict[str, Any] = {"version": __version__, "checks": checks}
    if stack:
        out["stack"] = stack_report()
    if config is not None:
        try:
            cfg = load_config(config)
        except Exception as exc:
            add("config", False, f"{type(exc).__name__}: {exc}", "fix the YAML and rerun")
            out["ok"] = False
            return out
        add(
            "config",
            True,
            f"{cfg.name}: {len(cfg.symbols)} symbols, data from {cfg.data['source']}",
        )
        add(
            "orders per second",
            cfg.risk.max_orders_per_second <= 5,
            f"cap {cfg.risk.max_orders_per_second:g} (hard ceiling 5)",
        )
        src = cfg.data["source"]
        secrets_path = cfg.resolve(cfg.data.get("secrets_file", ".shadowdesk.secrets"))
        if secrets_path.is_file():
            checks.extend(secrets_file_checks(secrets_path))
        if src in ("csv", "parquet"):
            p = cfg.resolve(cfg.data.get("path", ""))
            add("data file", p.is_file(), str(p), "run: shadowdesk sample-data")
        if src == "ccxt":
            add(
                "ccxt",
                importlib.util.find_spec("ccxt") is not None,
                "crypto data",
                "uv sync --extra crypto",
            )
        if src == "kite":
            ack = kite_acknowledged(cfg)
            add(
                "kite terms acknowledged",
                ack,
                "kite.acknowledge_terms is true" if ack else "Kite is off by default",
                "read docs/regulatory.md, then set kite.acknowledge_terms: true",
            )
            add(
                "kiteconnect",
                importlib.util.find_spec("kiteconnect") is not None,
                "Kite Connect client",
                "uv sync --extra kite",
            )
            store = SecretStore(cfg.resolve(cfg.data.get("secrets_file", ".shadowdesk.secrets")))
            present = store.names_present(
                ["SHADOWDESK_KITE_API_KEY", "SHADOWDESK_KITE_ACCESS_TOKEN"]
            )
            add(
                "kite keys present",
                all(present.values()),
                ", ".join(f"{k}={'set' if v else 'missing'}" for k, v in present.items()),
                "put them in the environment or .shadowdesk.secrets (never in the config)",
            )
        if src == "ibkr" or cfg.execution.get("venue") == "ibkr":
            confirmed = bool(cfg.data.get("read_only_api_confirmed"))
            add(
                "IB Read-Only API",
                True,
                "confirmed in config"
                if confirmed
                else "WARNING: tick Configure > API > Settings > Read-Only API in the TWS or IB "
                "Gateway you use for data, then set data.read_only_api_confirmed: true "
                "(the API cannot report this setting)",
            )
            if connect:
                try:
                    from shadowdesk.data.ibkr import IbkrMarketData

                    ib = inject.get("ib")
                    feed = IbkrMarketData(
                        host=str(cfg.data.get("host", "127.0.0.1")),
                        port=int(cfg.data.get("port", 7497)),
                        client_id=int(cfg.data.get("client_id", 17)),
                        ib=ib,
                        contract_factory=inject.get("contract"),
                    )
                    accts = feed.managed_accounts()
                    add("IB gateway", True, f"connected; accounts {accts}")
                    if feed.order_data_readable():
                        add(
                            "IB Read-Only API (observed)",
                            True,
                            "WARNING: order data was readable over the API, which suggests "
                            "Read-Only API is off",
                            "tick Configure > API > Settings > Read-Only API",
                        )
                except Exception as exc:
                    add(
                        "IB gateway",
                        False,
                        f"{type(exc).__name__}: {exc}",
                        "start TWS or IB Gateway, enable the API and check host and port",
                    )
        if connect and (src == "ccxt" or cfg.execution.get("venue") == "ccxt"):
            from shadowdesk.keycheck import check_ccxt_key

            store = SecretStore(cfg.resolve(cfg.data.get("secrets_file", ".shadowdesk.secrets")))
            exid: Any
            for purpose, exid, prefix in (
                ("data", cfg.data.get("exchange"), "SHADOWDESK_CCXT_{}_"),
                ("trade", cfg.execution.get("exchange"), "SHADOWDESK_CCXT_{}_TESTNET_"),
            ):
                if not exid:
                    continue
                pfx = prefix.format(str(exid).upper())
                key, sec = store.get(pfx + "API_KEY"), store.get(pfx + "API_SECRET")
                if not (key and sec):
                    continue
                try:
                    ex = inject.get("exchange")
                    if ex is None:
                        import ccxt

                        ex = getattr(ccxt, str(exid))(
                            {
                                "apiKey": key.reveal(),
                                "secret": sec.reveal(),
                                "enableRateLimit": True,
                            }
                        )
                        if purpose == "trade":
                            ex.set_sandbox_mode(True)
                    kc = check_ccxt_key(str(exid), ex, purpose=purpose)
                except Exception as exc:
                    add(f"{exid} {purpose} key", False, f"could not check: {type(exc).__name__}")
                    continue
                detail = "; ".join(kc.errors + kc.warnings) or "withdrawals off, IP allowlist on"
                add(
                    f"{exid} {purpose} key",
                    kc.ok,
                    detail,
                    "create a new key: withdrawals off, IP allowlist on",
                )
        out["integrations"] = integration_status(cfg)
        out["next_steps"] = {
            name: next_steps(load_config(config, name)) for name in strategy_names(config)
        } or {cfg.name: next_steps(cfg)}
    out["ok"] = all(c["ok"] for c in checks)
    return out


def _have(mod: str) -> bool:
    return importlib.util.find_spec(mod) is not None


def next_steps(cfg: DeskConfig) -> dict[str, list[str]]:
    """What is missing for shadow on real data and for paper, in plain words."""
    store = SecretStore(cfg.resolve(cfg.data.get("secrets_file", ".shadowdesk.secrets")))
    venues = {s.venue for s in cfg.symbols.values()}
    options = cfg.strategy.get("kind") == "options"
    shadow: list[str] = []
    paper: list[str] = []
    if not cfg.country:
        shadow.append(
            "set desk.country (your country of residence) so venue residency limits can be checked"
        )
    if options:
        shadow.append(
            "options shadow on real chains is planned (v0.2); v0.1 simulates "
            "options on a synthetic chain"
        )
        paper.append("options paper trading is planned (v0.2)")
    if "crypto" in venues:
        if cfg.data.get("source") != "ccxt":
            shadow.append(
                "set data.source: ccxt and data.exchange (e.g. binance) for public "
                "exchange data; no keys needed"
            )
        if not _have("ccxt"):
            shadow.append(
                "install the crypto extra: uv tool install "
                "'shadowdesk[crypto] @ git+https://github.com/esploro-group/shadowdesk'"
            )
        ex = str(cfg.execution.get("exchange") or "binance").upper()
        if not all(
            store.names_present(
                [
                    f"SHADOWDESK_CCXT_{ex}_TESTNET_API_KEY",
                    f"SHADOWDESK_CCXT_{ex}_TESTNET_API_SECRET",
                ]
            ).values()
        ):
            paper.append(
                f"testnet keys SHADOWDESK_CCXT_{ex}_TESTNET_API_KEY and _API_SECRET "
                "(separate from any real keys; withdrawals off)"
            )
    if "us" in venues:
        if not all(
            store.names_present(
                ["SHADOWDESK_ALPACA_API_KEY", "SHADOWDESK_ALPACA_API_SECRET"]
            ).values()
        ):
            shadow.append(
                "Alpaca data: SHADOWDESK_ALPACA_API_KEY and _API_SECRET (free "
                "account), or IBKR: the ibkr extra plus TWS/IB Gateway on port 7497 "
                "with Read-Only API on"
            )
        if not all(
            store.names_present(
                ["SHADOWDESK_ALPACA_PAPER_API_KEY", "SHADOWDESK_ALPACA_PAPER_API_SECRET"]
            ).values()
        ):
            paper.append(
                "Alpaca paper keys SHADOWDESK_ALPACA_PAPER_API_KEY and _API_SECRET, "
                "or an IB paper account (DU...) on port 7497"
            )
    if venues & {"nse", "bse"}:
        if not kite_acknowledged(cfg):
            shadow.append(
                "Kite Connect is off: read docs/regulatory.md, then record the terms "
                "(kite.acknowledge_terms: true). It is a paid subscription."
            )
        if not _have("kiteconnect"):
            shadow.append("install the kite extra")
        paper.append("there is no Indian paper venue in v0.1; NSE strategies stop at shadow")
    if not cfg.execution.get("venue") and not options:
        paper.append("set execution.venue (alpaca, ccxt or ibkr) in the config")
    card = cfg.knowledge.get("strategy_card")
    if card:
        try:
            from shadowdesk.knowledge import KnowledgeBase

            item = KnowledgeBase(cfg.knowledge_dir()).get(str(card))
            if item.status != "reviewed":
                paper.append(
                    f"review the strategy card: shadowdesk review <config> {card} "
                    "--as <you> (--solo when working alone)"
                )
            if item.meta.get("stage") not in ("paper", "live"):
                paper.append(f"promote it: shadowdesk promote <config> {card} --to paper")
        except Exception as exc:
            paper.append(f"strategy card {card}: {exc}")
    return {"shadow on real data": shadow, "paper": paper}
