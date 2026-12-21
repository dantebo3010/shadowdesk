"""Wiring shared by sim, shadow, paper and the MCP server."""

from __future__ import annotations

import importlib.util
from datetime import datetime
from pathlib import Path
from typing import Any

from shadowdesk.config import DeskConfig
from shadowdesk.data.base import MarketData
from shadowdesk.data.kite import KITE_TERMS_NOTICE, KiteTermsNotAcknowledged
from shadowdesk.execution.base import (
    LIVE_NOT_AVAILABLE,
    Execution,
    LiveModeNotAvailable,
    NotPaperEndpoint,
)
from shadowdesk.fx import Converter, StaticFx, build_fx
from shadowdesk.integrations.closegate import SignoffGate
from shadowdesk.integrations.eventindex import (
    EventIndexReader,
    EventMapping,
    EventRiskPolicy,
    events_from_eventindex,
    load_calendar,
)
from shadowdesk.integrations.regulog import ProofRecorder
from shadowdesk.knowledge import KnowledgeBase
from shadowdesk.models import Mode
from shadowdesk.secrets import SecretStore
from shadowdesk.terms import (
    TermsNotAcknowledged,
    acknowledgement,
    check_residency,
    check_terms,
    venue_key,
)
from shadowdesk.venue_types import VenueContext

CAVEATS = [
    "Not investment advice. shadowdesk is software you run yourself for your own account; "
    "it is not a fund, adviser or broker.",
    "Costs and slippage are modelled, not measured. Real fills can be worse.",
    "Simulated and shadow fills are hypothetical: no order was sent, and a real order could "
    "have moved the price or not filled at all. Paper fills come from test accounts.",
    "Past and simulated results do not predict live results. No performance is promised.",
    "This report is a local file for you alone. shadowdesk never uploads or shares it; do not "
    "publish it as a performance claim.",
]

#: Journals are kept at least this long and never deleted by shadowdesk.
#: Kite Connect's terms (section 5) ask users to keep compliance records for at
#: least 5 years; see docs/regulatory.md.
RETENTION_YEARS = 5


def kite_acknowledged(cfg: DeskConfig, flag: bool = False) -> bool:
    kite = cfg.raw.get("kite") or {}
    return bool(flag or (isinstance(kite, dict) and kite.get("acknowledge_terms") is True))


def terms_acknowledged(cfg: DeskConfig, source: str, flag: bool = False) -> bool:
    return bool(flag or acknowledgement(cfg.raw, venue_key(source, cfg.data)))


def terms_records(cfg: DeskConfig) -> list[dict[str, Any]]:
    """Every venue-terms acknowledgement in the config, for the session record."""
    keys = {venue_key(str(cfg.data.get("source", "")), cfg.data), "kite"}
    keys |= {str(k) for k in (cfg.raw.get("terms") or {})}
    return [r for k in sorted(keys) if (r := acknowledgement(cfg.raw, k))]


def secrets_for(cfg: DeskConfig) -> SecretStore:
    return SecretStore(cfg.resolve(cfg.data.get("secrets_file", ".shadowdesk.secrets")))


def build_feed(
    cfg: DeskConfig,
    *,
    secrets: SecretStore | None = None,
    offline: bool = False,
    kite_terms_ack: bool = False,
) -> MarketData:
    """The data adapter for a desk, found through the venue registry."""
    from shadowdesk.venues import load_venues

    data = dict(cfg.data)
    source = str(data["source"])
    if offline:
        path = data.get("offline_path") or (
            data.get("path") if source in ("csv", "parquet") else None
        )
        if not path:
            raise ValueError("--offline needs data.offline_path (local bars)")
        source = "parquet" if str(path).endswith((".parquet", ".pq")) else "csv"
        data = {"source": source, "path": path}
    venues = load_venues()
    cls = venues.get(source)
    if cls is None:
        raise ValueError(f"no venue adapter {source!r} installed; see: shadowdesk venues")
    caps = cls.capabilities  # type: ignore[attr-defined]
    # Terms and residency are checked before any key is read, so nothing is
    # loaded when a venue is off.
    key = venue_key(source, data)
    ack = terms_acknowledged(cfg, source, kite_terms_ack if source == "kite" else False)
    if caps.requires_user_terms_ack and not ack:
        raise (
            KiteTermsNotAcknowledged(KITE_TERMS_NOTICE)
            if source == "kite"
            else TermsNotAcknowledged(f"{key}: record its terms first (docs/venue-terms.md)")
        )
    check_terms(cfg.raw, key, flag=kite_terms_ack and source == "kite")
    if source == "ccxt":
        check_residency(str(data.get("exchange", "")), cfg.country)
    ctx = VenueContext(
        data=data,
        resolve=lambda p: cfg.resolve(p),
        secrets=secrets or secrets_for(cfg),
        terms_acknowledged=ack,
    )
    if len(cfg.symbols) > caps.max_symbols:
        raise ValueError(
            f"{source} allows at most {caps.max_symbols} symbols per desk; this desk has "
            f"{len(cfg.symbols)} (no market-wide sweeps; see docs/venue-terms.md)"
        )
    feed: MarketData = cls.from_config(ctx)  # type: ignore[attr-defined]
    return feed


def build_converter(cfg: DeskConfig) -> Converter:
    source = build_fx(cfg.fx, cfg.resolve) if cfg.fx else StaticFx()
    return Converter(cfg.base_currency, source, cfg.currency_of())


def to_base(
    cfg: DeskConfig, conv: Converter, prices: dict[str, float], at: datetime
) -> tuple[dict[str, float], dict[str, float]]:
    return conv.to_base(prices, at)


def build_execution(
    cfg: DeskConfig, mode: Mode, *, secrets: SecretStore | None = None, **inject: Any
) -> Execution | None:
    """The execution adapter for ``paper``; ``None`` for sim and shadow; refuses ``live``."""
    if mode is Mode.LIVE:
        raise LiveModeNotAvailable(LIVE_NOT_AVAILABLE)
    if mode is not Mode.PAPER:
        return None
    ex = cfg.execution
    venue = str(ex.get("venue", ""))
    store = secrets or secrets_for(cfg)
    if venue == "alpaca":
        from shadowdesk.execution.alpaca import AlpacaPaperExecution

        key, secret = (
            store.get("SHADOWDESK_ALPACA_PAPER_API_KEY"),
            store.get("SHADOWDESK_ALPACA_PAPER_API_SECRET"),
        )
        if not (key and secret):
            raise RuntimeError(
                "Alpaca paper needs SHADOWDESK_ALPACA_PAPER_API_KEY and "
                "SHADOWDESK_ALPACA_PAPER_API_SECRET"
            )
        return AlpacaPaperExecution(key, secret, transport=inject.get("transport"))
    if venue == "ccxt":
        from shadowdesk.execution.ccxt_testnet import CcxtTestnetExecution

        exid = str(ex["exchange"])
        p = f"SHADOWDESK_CCXT_{exid.upper()}_TESTNET_"
        return CcxtTestnetExecution(
            exid,
            store.get(p + "API_KEY"),
            store.get(p + "API_SECRET"),
            store.get(p + "PASSWORD"),
            exchange=inject.get("exchange"),
        )
    if venue == "ibkr":
        from shadowdesk.execution.ibkr import IbkrPaperExecution

        return IbkrPaperExecution(
            str(ex.get("account", "")),
            host=str(ex.get("host", "127.0.0.1")),
            port=int(ex.get("port", 7497)),
            client_id=int(ex.get("client_id", 18)),
            contracts=ex.get("contracts") or cfg.data.get("contracts"),
            ib=inject.get("ib"),
            factories=inject.get("factories"),
        )
    raise NotPaperEndpoint(
        f"execution.venue must be alpaca, ccxt or ibkr for paper mode "
        f"(got {venue!r}); Kite has no execution adapter"
    )


def build_events(
    cfg: DeskConfig, *, reader: EventIndexReader | None = None
) -> EventRiskPolicy | None:
    ev = cfg.events
    if not ev:
        return None
    events = []
    if ev.get("calendar"):
        events.extend(load_calendar(cfg.resolve(ev["calendar"])))
    ei = ev.get("eventindex")
    if ei:
        rdr = reader or EventIndexReader(str(ei.get("base_url", "http://127.0.0.1:8080")))
        mappings = [
            EventMapping(
                str(m["match"]),
                tuple(m.get("affects", ["*"])),
                str(m.get("impact", "high")).lower(),
            )
            for m in ei.get("map", [])
        ]
        events.extend(events_from_eventindex(rdr, mappings, ei.get("hedger_id")))
    return EventRiskPolicy(
        block_hours=float(ev.get("block_hours", 6)),
        reduce_hours=float(ev.get("reduce_hours", 24)),
        reduce_factor=float(ev.get("reduce_factor", 0.5)),
        events=events,
    )


def build_signoff(cfg: DeskConfig) -> SignoffGate | None:
    return SignoffGate(cfg.signoff) if cfg.signoff is not None else None


def build_proofs(cfg: DeskConfig, run_dir: Path) -> ProofRecorder | None:
    return ProofRecorder(run_dir / "proofs") if cfg.proofs else None


def citations(cfg: DeskConfig, extra_ids: list[str] | None = None) -> list[dict[str, Any]]:
    ids = cfg.cited_ids() + list(extra_ids or [])
    if not ids:
        return []
    return KnowledgeBase(cfg.knowledge_dir()).cite(ids)


def integration_status(cfg: DeskConfig | None = None) -> dict[str, Any]:
    """Which engine each integration will use. No network calls."""

    from shadowdesk.stack import which

    def have(mod: str) -> bool:
        return importlib.util.find_spec(mod) is not None

    return {
        "sigc": "pysigc"
        if have("pysigc")
        else ("sigc-cli" if which("sigc") else "not installed (reference evaluator only)"),
        "autoxgb": "installed" if have("autoxgb") else "not installed",
        "eventindex": "installed" if have("eventindex_client") else "not installed",
        "closegate": "closegate_policy" if have("closegate_policy") else "shadowdesk-local",
        "regulog": "regulog_core" if have("regulog_core") else "shadowdesk-local",
        "ccxt": "installed" if have("ccxt") else "not installed",
        "kiteconnect": "installed" if have("kiteconnect") else "not installed",
        "ib_async": "installed" if have("ib_async") else "not installed",
    }


def venue_lock(cfg: DeskConfig, data_caps: Any, execution: Any) -> str | None:
    """Why orders must be refused because data and execution venues differ, or None."""
    if execution is None or not getattr(data_caps, "data_execution_same_venue", False):
        return None
    data_venue = str(cfg.data.get("source", ""))
    exec_venue = str(getattr(getattr(execution, "capabilities", None), "id", ""))
    if exec_venue.split(":")[0] == data_venue.split(":")[0]:
        return None
    return (
        f"{data_venue}'s terms tie its data to orders on {data_venue}; execution venue is "
        f"{exec_venue or 'unknown'}"
    )
