"""Bars from local CSV or Parquet files, for offline use.

Long format, one row per bar::

    timestamp,symbol,open,high,low,close,volume,source
    2024-01-01T00:00:00Z,BTC/USDT,42000.0,...,synthetic

``timestamp`` is the bar's open time (UTC unless it carries an offset).
``source`` is optional; when it says ``synthetic`` every report says so.
"""

from __future__ import annotations

import csv
import hashlib
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from shadowdesk.data.base import register_adapter
from shadowdesk.models import Bar, parse_ts
from shadowdesk.venue_types import VenueCapabilities, VenueContext

REQUIRED = ("timestamp", "symbol", "open", "high", "low", "close")


def file_sha256(path: str | Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def _rows_from_csv(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _rows_from_parquet(path: Path) -> list[dict[str, Any]]:
    try:
        import pyarrow.parquet as pq
    except ImportError as exc:  # pragma: no cover - depends on the extra
        raise RuntimeError(
            "reading Parquet needs the parquet extra: uv sync --extra parquet"
        ) from exc
    rows: list[dict[str, Any]] = pq.read_table(path).to_pylist()
    return rows


def load_bars(path: str | Path) -> dict[str, list[Bar]]:
    p = Path(path)
    rows = _rows_from_parquet(p) if p.suffix.lower() in (".parquet", ".pq") else _rows_from_csv(p)
    if rows:
        missing = [c for c in REQUIRED if c not in rows[0]]
        if missing:
            raise ValueError(f"{p}: missing columns {missing}")
    by_symbol: dict[str, list[Bar]] = defaultdict(list)
    for r in rows:
        ts = r["timestamp"]
        bar = Bar(
            ts=parse_ts(ts if isinstance(ts, str | datetime) else str(ts)),
            symbol=str(r["symbol"]),
            open=float(r["open"]),
            high=float(r["high"]),
            low=float(r["low"]),
            close=float(r["close"]),
            volume=float(r.get("volume") or 0.0),
            source=str(r.get("source") or ""),
        )
        by_symbol[bar.symbol].append(bar)
    for bars in by_symbol.values():
        bars.sort(key=lambda b: b.ts)
    return dict(by_symbol)


@register_adapter("csv")
class LocalBars:
    """Read-only bars from a file. ``cursor`` limits what is visible (for step-by-step runs)."""

    name = "csv"
    capabilities = VenueCapabilities(
        "csv",
        "Local CSV bars",
        region=("any",),
        asset_classes=("any",),
        markets=("file",),
        data_kinds=("bars",),
        currency="per symbol",
        calendar="from the file",
        notes="Offline. Long format: timestamp,symbol,open,high,low,close,volume[,source].",
    )

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.bars = load_bars(self.path)
        self.sha256 = file_sha256(self.path)
        self.cursor: datetime | None = None

    @property
    def synthetic(self) -> bool:
        return any(b.source == "synthetic" for bars in self.bars.values() for b in bars[:1])

    def symbols(self) -> list[str]:
        return sorted(self.bars)

    def timeline(self) -> list[datetime]:
        return sorted({b.ts for bars in self.bars.values() for b in bars})

    def _visible(self, symbol: str) -> list[Bar]:
        bars = self.bars.get(symbol, [])
        if self.cursor is None:
            return bars
        return [b for b in bars if b.ts <= self.cursor]

    def get_bars(self, symbol: str, timeframe: str = "1d", limit: int = 200) -> list[Bar]:
        return self._visible(symbol)[-limit:]

    def get_last_price(self, symbol: str) -> float:
        bars = self._visible(symbol)
        if not bars:
            raise KeyError(f"no bars for {symbol}")
        return bars[-1].close

    def get_holdings(self) -> dict[str, Any] | None:
        return None

    @classmethod
    def from_config(cls, ctx: VenueContext) -> LocalBars:
        path = ctx.data.get("path") or ctx.data.get("offline_path")
        if not path:
            raise ValueError("local bars need data.path")
        return cls(ctx.resolve(str(path)))


@register_adapter("parquet")
class ParquetBars(LocalBars):
    """The same as :class:`LocalBars`, for Parquet files (needs the parquet extra)."""

    name = "parquet"
    capabilities = VenueCapabilities(
        "parquet",
        "Local Parquet bars",
        region=("any",),
        asset_classes=("any",),
        markets=("file",),
        data_kinds=("bars",),
        currency="per symbol",
        calendar="from the file",
        extra="parquet",
        notes="Same columns as the CSV adapter.",
    )
