"""Event-risk overlay: cut or block new exposure ahead of scheduled events.

Events come from two places:

* a local YAML calendar (offline; the bundled sample is illustrative, not the
  real RBI or FOMC calendar), and
* eventindex (https://github.com/esploro-group/eventindex) through its
  Python SDK, ``eventindex_client.EventIndexClient``. shadowdesk reads
  ``list_surfaces()`` (dated events with a category and an
  ``expected_resolution`` time) and, for a hedger id you name,
  ``get_exposures()`` (unhedged exposures with a ``risk_date`` and
  ``priority``) and ``get_positions()`` (hedge ratios) for the hedge check.

The SDK client also has ``submit_order`` and ``cancel_order``. shadowdesk
never calls them: :class:`EventIndexReader` keeps the client private and
exposes read methods only, and a test fails if this module mentions them as
calls.

Rule, per order that would *increase* exposure in an affected symbol:

* within ``block_hours`` before a high-impact event: reject,
  ``EVENT_RISK_BLOCK``;
* within ``reduce_hours`` before it: cut the quantity by ``reduce_factor``,
  ``EVENT_RISK_REDUCED``.

Orders that only reduce a position always pass this overlay.
"""

from __future__ import annotations

import fnmatch
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import yaml

from shadowdesk.models import iso, parse_ts

HIGH_IMPACT = {"high", "critical"}


@dataclass(frozen=True)
class Event:
    event_id: str
    name: str
    at: datetime
    impact: str  # low | medium | high | critical
    affects: tuple[str, ...]  # glob patterns over symbols, e.g. "NSE:*"
    source: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "name": self.name,
            "at": iso(self.at),
            "impact": self.impact,
            "affects": list(self.affects),
            "source": self.source,
        }

    def touches(self, symbol: str) -> bool:
        return any(fnmatch.fnmatchcase(symbol, pat) for pat in self.affects)


def load_calendar(path: str | Path) -> list[Event]:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    out = []
    for i, e in enumerate(raw.get("events", [])):
        out.append(
            Event(
                event_id=str(e.get("id", f"evt-{i}")),
                name=str(e["name"]),
                at=parse_ts(str(e["at"])),
                impact=str(e.get("impact", "high")).lower(),
                affects=tuple(str(a) for a in e.get("affects", ["*"])),
                source=str(raw.get("source", f"calendar:{Path(path).name}")),
            )
        )
    return out


class EventIndexReader:
    """Read-only view of an eventindex server. Only GET endpoints are reachable."""

    def __init__(self, base_url: str, *, client: Any = None, token: str | None = None) -> None:
        if client is None:
            try:
                from eventindex_client import EventIndexClient
            except ImportError as exc:
                raise RuntimeError(
                    "the eventindex integration needs eventindex-client: uv sync --extra eventindex"
                ) from exc
            client = EventIndexClient(base_url, token=token)
        self._client = client

    def surfaces(self) -> list[Any]:
        return list(self._client.list_surfaces())

    def exposures(self, hedger_id: str) -> list[Any]:
        return list(self._client.get_exposures(hedger_id))

    def positions(self, hedger_id: str) -> list[Any]:
        return list(self._client.get_positions(hedger_id))


@dataclass
class EventMapping:
    """Which eventindex surfaces matter to which symbols."""

    match: str  # glob over the surface name or id, case-insensitive
    affects: tuple[str, ...]
    impact: str = "high"


def events_from_eventindex(
    reader: EventIndexReader, mappings: list[EventMapping], hedger_id: str | None = None
) -> list[Event]:
    out: list[Event] = []
    for s in reader.surfaces():
        when = getattr(s, "expected_resolution", None)
        if when is None:
            continue
        for m in mappings:
            label = f"{s.surface_id} {s.name}".lower()
            if fnmatch.fnmatch(label, f"*{m.match.lower()}*"):
                out.append(
                    Event(
                        str(s.surface_id),
                        str(s.name),
                        parse_ts(when),
                        m.impact,
                        m.affects,
                        "eventindex:surface",
                    )
                )
    if hedger_id:
        for x in reader.exposures(hedger_id):
            when = getattr(x, "risk_date", None)
            if when is None:
                continue
            for m in mappings:
                label = f"{x.exposure_id} {x.description}".lower()
                if fnmatch.fnmatch(label, f"*{m.match.lower()}*"):
                    out.append(
                        Event(
                            str(x.exposure_id),
                            str(x.description),
                            parse_ts(when),
                            str(x.priority).lower(),
                            m.affects,
                            "eventindex:exposure",
                        )
                    )
    return out


def hedge_check(reader: EventIndexReader, hedger_id: str) -> dict[str, Any]:
    """Summarise hedge coverage for a hedger: read-only, for briefs and reviews."""
    positions = reader.positions(hedger_id)
    exposures = reader.exposures(hedger_id)
    unhedged = [
        {
            "exposure_id": x.exposure_id,
            "description": x.description,
            "risk_date": iso(parse_ts(x.risk_date)) if x.risk_date else None,
            "priority": x.priority,
            "estimated_impact": x.estimated_impact,
        }
        for x in exposures
    ]
    hedged = [
        {
            "surface_id": p.surface_id,
            "name": p.surface_name,
            "hedge_ratio": p.hedge_ratio,
            "net_position": p.net_position,
        }
        for p in positions
    ]
    return {
        "hedger_id": hedger_id,
        "hedged": hedged,
        "unhedged": unhedged,
        "unhedged_count": len(unhedged),
    }


@dataclass
class EventRiskPolicy:
    block_hours: float = 6.0
    reduce_hours: float = 24.0
    reduce_factor: float = 0.5
    events: list[Event] = field(default_factory=list)

    def upcoming(self, now: datetime, horizon_hours: float | None = None) -> list[Event]:
        horizon = timedelta(
            hours=horizon_hours
            if horizon_hours is not None
            else max(self.reduce_hours, self.block_hours)
        )
        return sorted(
            (e for e in self.events if now <= e.at <= now + horizon),
            key=lambda e: (e.at, e.event_id),
        )

    def assess(self, symbol: str, now: datetime) -> tuple[str, Event | None]:
        """``("block" | "reduce" | "clear", event)`` for a new-exposure order."""
        nearest: tuple[str, Event | None] = ("clear", None)
        for e in self.upcoming(now):
            if e.impact not in HIGH_IMPACT or not e.touches(symbol):
                continue
            hours = (e.at - now).total_seconds() / 3600
            if hours <= self.block_hours:
                return "block", e
            if hours <= self.reduce_hours and nearest[0] == "clear":
                nearest = ("reduce", e)
        return nearest
