"""Append-only, hash-chained journal (JSON Lines).

Every line is one record::

    {"seq": 0, "ts": "...", "kind": "session", "actor": "human:alice",
     "data": {...}, "prev": "000...0", "hash": "<sha256>"}

``actor`` says who or what acted: a person id from ``desk/team.yaml``
(``human:<id>``), an agent (``agent:<name>``) or the desk itself
(``system:shadowdesk``).

``hash`` is ``sha256(prev + "|" + canonical_json(event))`` where ``event`` is
``{seq, ts, kind, actor, data}`` and ``prev`` is the previous record's hash
(64 zeros for the first record). This is the chain form regulus and
bondfoundry use, so their verifiers can check a shadowdesk journal too.
Changing, removing or reordering any line breaks the chain, and
:func:`verify_journal` reports the first line where it breaks.

The canonical JSON is the RFC 8785 (JCS) form for the values shadowdesk
writes: object keys sorted, no whitespace, UTF-8 without escaping, floats
rounded to 10 decimal places with integral floats written as integers,
NaN and infinity written as null. See docs/architecture.md.

The journal never rewrites a line. Payloads are passed through
:func:`shadowdesk.secrets.redact` before they are written, so secret-named
fields and registered secret values never reach the file.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from shadowdesk.models import iso
from shadowdesk.secrets import redact

GENESIS = "0" * 64
SYSTEM_ACTOR = "system:shadowdesk"

#: Record kinds the desk writes. Anything else is rejected, so a typo cannot
#: create a record that reports and verification silently ignore.
KINDS = frozenset(
    {
        "session",  # a sim or shadow session starts or ends
        "snapshot",  # reference to the market data an agent saw
        "proposal",  # what an agent proposed
        "decision",  # the gate's answer for one order
        "fill",  # a simulated (sim) or hypothetical (shadow) fill
        "proof",  # reference to the proof record for one proposal
        "order",  # an order-state change (order manager)
        "reconcile",  # positions and orders checked against a venue
        "approval",  # a person reviewed or approved something (with SoD result)
        "knowledge",  # a knowledge item was written or changed
        "mark",  # a shadow book marked to a later real price
        "kill_switch",  # the drawdown kill switch tripped
        "kill_switch_reset",  # a person reset it
        "note",  # free-form operator note
        "option_fill",  # fills of the legs of an options structure
        "option_event",  # expiry, exercise, assignment, early assignment
        "compliance",  # an advisory rule check (carveout), never a gate decision
    }
)

FLOAT_DIGITS = 10


def _normalise(obj: Any) -> Any:
    if isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return None
        r = round(obj, FLOAT_DIGITS)
        if r == int(r) and abs(r) < 1e15:
            return int(r)
        return r
    if isinstance(obj, dict):
        return {str(k): _normalise(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [_normalise(v) for v in obj]
    if isinstance(obj, datetime):
        return iso(obj)
    return obj


def canonical(obj: Any) -> str:
    """Deterministic JSON: sorted keys, no spaces, floats rounded."""
    return json.dumps(_normalise(obj), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def record_hash(seq: int, ts: str, kind: str, actor: str, data: Any, prev: str) -> str:
    """``sha256(prev + "|" + canonical_json(event))``: the regulus and bondfoundry
    chain form, so their verifiers can check a shadowdesk journal independently.
    ``event`` is the record without ``prev`` and ``hash``."""
    event = {"seq": seq, "ts": ts, "kind": kind, "actor": actor, "data": data}
    return sha256_text(prev + "|" + canonical(event))


@dataclass(frozen=True)
class JournalRecord:
    seq: int
    ts: str
    kind: str
    actor: str
    data: dict[str, Any]
    prev: str
    hash: str

    def to_json(self) -> str:
        return canonical(
            {
                "seq": self.seq,
                "ts": self.ts,
                "kind": self.kind,
                "actor": self.actor,
                "data": self.data,
                "prev": self.prev,
                "hash": self.hash,
            }
        )


class JournalError(RuntimeError):
    pass


class Journal:
    """Append records to a JSONL file, chaining each to the one before."""

    def __init__(self, path: str | Path, *, fsync: bool = False) -> None:
        self.path = Path(path)
        self.fsync = fsync
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._seq, self._prev = self._tail()

    def _tail(self) -> tuple[int, str]:
        if not self.path.exists() or self.path.stat().st_size == 0:
            return 0, GENESIS
        result = verify_journal(self.path)
        if not result.ok:
            raise JournalError(
                f"refusing to append to a broken journal ({self.path}): {result.error}"
            )
        return result.records, result.head

    @property
    def head(self) -> str:
        return self._prev

    @property
    def next_seq(self) -> int:
        return self._seq

    def append(
        self, kind: str, data: dict[str, Any], ts: datetime | str, *, actor: str = SYSTEM_ACTOR
    ) -> JournalRecord:
        if kind not in KINDS:
            raise JournalError(f"unknown journal record kind {kind!r}")
        if ":" not in actor:
            raise JournalError(
                f"actor {actor!r} must look like human:<id>, agent:<name> or system:<name>"
            )
        ts_s = ts if isinstance(ts, str) else iso(ts)
        clean = _normalise(redact(data))
        h = record_hash(self._seq, ts_s, kind, actor, clean, self._prev)
        rec = JournalRecord(self._seq, ts_s, kind, actor, clean, self._prev, h)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(rec.to_json() + "\n")
            if self.fsync:
                f.flush()
                os.fsync(f.fileno())
        self._seq += 1
        self._prev = h
        return rec


def read_journal(path: str | Path) -> Iterator[JournalRecord]:
    p = Path(path)
    if not p.exists():
        return
    with p.open(encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            d = json.loads(line)
            yield JournalRecord(
                d["seq"], d["ts"], d["kind"], d.get("actor", ""), d["data"], d["prev"], d["hash"]
            )


@dataclass(frozen=True)
class VerifyResult:
    ok: bool
    records: int
    head: str
    error: str | None = None
    line: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "records": self.records,
            "head": self.head,
            "error": self.error,
            "line": self.line,
        }


def verify_journal(path: str | Path) -> VerifyResult:
    """Check every line's hash and link. Stops at the first problem."""
    p = Path(path)
    if not p.exists():
        return VerifyResult(False, 0, GENESIS, f"{p} does not exist")
    prev = GENESIS
    count = 0
    with p.open(encoding="utf-8") as f:
        for lineno, line in enumerate(f, start=1):
            if not line.strip():
                return VerifyResult(False, count, prev, "blank line in journal", lineno)
            try:
                d = json.loads(line)
                seq, ts, kind, actor, data, rprev, rhash = (
                    d["seq"],
                    d["ts"],
                    d["kind"],
                    d["actor"],
                    d["data"],
                    d["prev"],
                    d["hash"],
                )
            except (ValueError, KeyError) as exc:
                return VerifyResult(False, count, prev, f"unreadable record: {exc}", lineno)
            if seq != count:
                return VerifyResult(False, count, prev, f"seq {seq}, expected {count}", lineno)
            if rprev != prev:
                return VerifyResult(
                    False, count, prev, "prev does not match the line before", lineno
                )
            if kind not in KINDS:
                return VerifyResult(False, count, prev, f"unknown kind {kind!r}", lineno)
            if record_hash(seq, ts, kind, actor, data, rprev) != rhash:
                return VerifyResult(False, count, prev, "hash does not match the content", lineno)
            prev = rhash
            count += 1
    return VerifyResult(True, count, prev)
