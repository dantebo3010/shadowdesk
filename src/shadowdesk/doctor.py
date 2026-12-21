"""``shadowdesk doctor``: check the install and a desk config, without sending anything."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

from shadowdesk import __version__
from shadowdesk.config import load_config
from shadowdesk.data.base import ADAPTERS, forbidden_methods
from shadowdesk.runtime import integration_status, kite_acknowledged
from shadowdesk.secrets import SecretStore
from shadowdesk.venues import load_venues


def run_doctor(
    config: str | Path | None = None, *, connect: bool = False, inject: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Check the install and a config. ``connect`` also talks to gateways and exchanges
    (read-only calls): the IB gateway, and crypto key permissions."""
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
    out["ok"] = all(c["ok"] for c in checks)
    return out
