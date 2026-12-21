"""Desk configuration (YAML). Relative paths are resolved from the config file."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from shadowdesk.integrations.closegate import SignoffConfig
from shadowdesk.journal import canonical, sha256_text
from shadowdesk.paper import CostModel
from shadowdesk.risk import ConfigError, RiskConfig

DATA_SOURCES = ("csv", "parquet", "ccxt", "kite", "ibkr", "alpaca")
STRATEGIES = ("momentum", "sigc", "recorded", "options", "none")


@dataclass(frozen=True)
class SymbolSpec:
    symbol: str
    venue: str
    qty_step: float = 1.0
    currency: str = ""

    def round_qty(self, qty: float) -> float:
        if self.qty_step <= 0:
            return qty
        steps = math.floor(abs(qty) / self.qty_step + 1e-9)
        return round(steps * self.qty_step, 10)


@dataclass
class DeskConfig:
    path: Path
    name: str
    base_currency: str
    starting_cash: float
    timeframe: str
    bars_per_year: float
    symbols: dict[str, SymbolSpec]
    data: dict[str, Any]
    costs: CostModel
    risk: RiskConfig
    strategy: dict[str, Any]
    events: dict[str, Any] | None
    signoff: SignoffConfig | None
    proofs: bool = True
    raw: dict[str, Any] = field(default_factory=dict)
    fx: dict[str, Any] | None = None
    knowledge: dict[str, Any] = field(default_factory=dict)
    execution: dict[str, Any] = field(default_factory=dict)
    team_file: str | None = None
    desk_name: str = ""
    strategy_name: str | None = None
    options_risk: dict[str, Any] = field(default_factory=dict)
    mandate: dict[str, Any] = field(default_factory=dict)

    @property
    def root(self) -> Path:
        return self.path.parent

    def resolve(self, p: str | Path) -> Path:
        q = Path(p).expanduser()
        return q if q.is_absolute() else (self.root / q).resolve()

    def venue_of(self) -> dict[str, str]:
        return {s: spec.venue for s, spec in self.symbols.items()}

    def digest(self) -> str:
        """Hash of the effective config, recorded with every session."""
        return sha256_text(canonical(self.raw))

    def risk_digest(self) -> str:
        return sha256_text(canonical(self.risk.to_dict()))

    def default_run_dir(self, mode: str) -> Path:
        return Path.cwd() / "runs" / f"{self.name}-{mode}"

    @property
    def country(self) -> str | None:
        c = (self.raw.get("desk") or {}).get("country")
        return str(c).upper() if c else None

    def desk_journal_path(self) -> Path:
        """Desk-level journal (reviews, promotions, knowledge writes)."""
        return Path.cwd() / "runs" / f"{self.desk_name or self.name}-desk" / "journal.jsonl"

    def currency_of(self) -> dict[str, str]:
        return {s: (spec.currency or self.base_currency) for s, spec in self.symbols.items()}

    def knowledge_dir(self) -> Path:
        return self.resolve(self.knowledge.get("dir", "desk/knowledge"))

    def team_path(self) -> Path | None:
        return self.resolve(self.team_file) if self.team_file else None

    def cited_ids(self) -> list[str]:
        """Knowledge items every decision of this desk cites."""
        k = self.knowledge
        ids = [k.get("strategy_card"), k.get("mandate"), *k.get("cite", [])]
        return [str(i) for i in ids if i]


MERGED_SECTIONS = ("desk", "data", "costs", "knowledge", "execution", "events", "kite")


def strategy_names(path: str | Path) -> list[str]:
    """Names under ``strategies:`` in a multi-strategy desk config (empty if none)."""
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    return [str(k) for k in (raw.get("strategies") or {})]


def _merge(base: dict[str, Any], over: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for k, v in over.items():
        if k in MERGED_SECTIONS and isinstance(out.get(k), dict) and isinstance(v, dict):
            out[k] = {**out[k], **v}
        else:
            out[k] = v
    return out


def load_config(path: str | Path, strategy: str | None = None) -> DeskConfig:
    """Load a desk config. A desk with a ``strategies:`` section (what
    ``shadowdesk init`` writes) holds shared settings at the top and one entry
    per strategy; pass ``strategy`` to get that strategy's effective config."""
    p = Path(path).resolve()
    if not p.is_file():
        raise ConfigError(f"config file not found: {p}")
    raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    sel: str | None = strategy
    strategies = raw.pop("strategies", None) or {}
    desk_name = str((raw.get("desk") or {}).get("name", p.stem))
    if strategies:
        if sel is None:
            sel = str(raw.get("default_strategy") or next(iter(strategies)))
        if sel not in strategies:
            raise ConfigError(f"no strategy {sel!r} in {p.name}; have {sorted(strategies)}")
        raw = _merge(raw, dict(strategies[sel] or {}))
        raw["desk"] = {**dict(raw.get("desk") or {}), "name": f"{desk_name}-{sel}"}
    elif sel is not None:
        raise ConfigError(f"{p.name} has no strategies section")
    desk = raw.get("desk") or {}
    name = str(desk.get("name") or p.stem)
    symbols_raw = raw.get("symbols") or {}
    if not symbols_raw:
        raise ConfigError("the config needs a 'symbols' section")
    symbols = {
        str(s): SymbolSpec(
            str(s),
            str((v or {}).get("venue", "default")),
            float((v or {}).get("qty_step", 1.0)),
            str((v or {}).get("currency", desk.get("base_currency", "USD"))),
        )
        for s, v in symbols_raw.items()
    }
    data = dict(raw.get("data") or {})
    if data.get("source") not in DATA_SOURCES:
        raise ConfigError(f"data.source must be one of {DATA_SOURCES}")
    strat = dict(raw.get("strategy") or {"kind": "momentum"})
    if strat.get("kind", "momentum") not in STRATEGIES:
        raise ConfigError(f"strategy.kind must be one of {STRATEGIES}")
    risk_raw = raw.get("risk")
    options_risk = dict(raw.get("options_risk") or {})
    mandate: dict[str, Any] = {}
    if isinstance(risk_raw, str):
        rpath = (p.parent / risk_raw).resolve()
        risk = RiskConfig.load(rpath)
        risk_effective: Any = risk.to_dict()
        rdoc = yaml.safe_load(rpath.read_text(encoding="utf-8")) or {}
        if isinstance(rdoc, dict) and isinstance(rdoc.get("risk"), dict):
            mandate = {k: v for k, v in rdoc.items() if k not in ("risk", "options_risk")}
            mandate["sha256"] = sha256_text(rpath.read_text(encoding="utf-8"))
            mandate["file"] = rpath.name
            options_risk = {**dict(rdoc.get("options_risk") or {}), **options_risk}
    elif isinstance(risk_raw, dict):
        risk = RiskConfig.from_dict(risk_raw)
        risk_effective = risk_raw
    else:
        raise ConfigError("the config needs a 'risk' section, inline or a path to a risk YAML")
    missing = sorted(set(symbols) - set(risk.symbol_allowlist))
    if missing:
        raise ConfigError(f"symbols not on the risk allowlist: {missing}")
    signoff_raw = raw.get("signoff")
    effective = dict(raw)
    effective["risk"] = risk_effective
    effective["options_risk"] = options_risk
    return DeskConfig(
        path=p,
        name=name,
        base_currency=str(desk.get("base_currency", "USD")),
        starting_cash=float(desk.get("starting_cash", 10_000.0)),
        timeframe=str(desk.get("timeframe", "1d")),
        bars_per_year=float(desk.get("bars_per_year", 252)),
        symbols=symbols,
        data=data,
        costs=CostModel.from_dict(raw.get("costs")),
        risk=risk,
        strategy=strat,
        events=raw.get("events"),
        signoff=SignoffConfig.from_dict(signoff_raw) if signoff_raw is not None else None,
        proofs=bool(raw.get("proofs", True)),
        raw=effective,
        fx=raw.get("fx"),
        knowledge=dict(raw.get("knowledge") or {}),
        execution=dict(raw.get("execution") or {}),
        team_file=raw.get("team"),
        desk_name=desk_name,
        strategy_name=sel,
        options_risk=options_risk,
        mandate=mandate,
    )
