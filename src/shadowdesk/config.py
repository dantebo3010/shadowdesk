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
STRATEGIES = ("momentum", "sigc", "recorded", "none")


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


def load_config(path: str | Path) -> DeskConfig:
    p = Path(path).resolve()
    if not p.is_file():
        raise ConfigError(f"config file not found: {p}")
    raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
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
    strategy = dict(raw.get("strategy") or {"kind": "momentum"})
    if strategy.get("kind", "momentum") not in STRATEGIES:
        raise ConfigError(f"strategy.kind must be one of {STRATEGIES}")
    risk_raw = raw.get("risk")
    if isinstance(risk_raw, str):
        risk = RiskConfig.load((p.parent / risk_raw).resolve())
        risk_effective: Any = risk.to_dict()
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
        strategy=strategy,
        events=raw.get("events"),
        signoff=SignoffConfig.from_dict(signoff_raw) if signoff_raw is not None else None,
        proofs=bool(raw.get("proofs", True)),
        raw=effective,
        fx=raw.get("fx"),
        knowledge=dict(raw.get("knowledge") or {}),
        execution=dict(raw.get("execution") or {}),
        team_file=raw.get("team"),
    )
