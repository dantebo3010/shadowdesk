"""Team roles and segregation of duties.

``desk/team.yaml``::

    people:
      alice: [researcher]
      bob: [risk, approver]
      carol: [admin]

Roles: ``researcher`` (writes strategy cards and notes), ``risk`` and
``approver`` (review and approve), ``admin`` (everything). With no file the
desk is in **single-user mode** (also ``mode: solo`` in the file): one person
holds every role.

Whoever proposed a strategy promotion or a mandate change cannot approve it.
Approvals follow closegate's approval design, implemented locally (closegate
itself cannot sign mandates yet; see docs/ecosystem.md):

* an approval is tied to a **fingerprint** of the exact request (what is
  approved, the item's id and SHA-256, and the fields being changed), so it
  cannot be reused for a changed request;
* it is **single-use**: a fingerprint already approved in the journal is
  refused;
* it must be given by **someone other than the requester**.

In single-user mode, self-approval is allowed only with an explicit
``--solo`` acknowledgement, which is recorded in the journal.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from shadowdesk.journal import canonical, sha256_text

ROLES = ("researcher", "risk", "approver", "admin")
APPROVER_ROLES = frozenset({"risk", "approver", "admin"})
SOLO_ID = "solo"


class TeamError(ValueError):
    pass


@dataclass(frozen=True)
class Team:
    people: dict[str, frozenset[str]]
    single_user: bool

    @classmethod
    def load(cls, path: str | Path | None) -> Team:
        p = Path(path) if path else None
        if p is None or not p.is_file():
            return cls({SOLO_ID: frozenset(ROLES)}, True)
        raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        if raw.get("mode") == "solo":
            return cls({SOLO_ID: frozenset(ROLES)}, True)
        people: dict[str, frozenset[str]] = {}
        for pid, roles in (raw.get("people") or {}).items():
            bad = set(roles) - set(ROLES)
            if bad:
                raise TeamError(f"{pid}: unknown roles {sorted(bad)}; use {ROLES}")
            people[str(pid)] = frozenset(roles)
        if not people:
            raise TeamError(f"{p} lists no people")
        return cls(people, False)

    def actor(self, person: str | None) -> str:
        pid = person or (SOLO_ID if self.single_user else "")
        if self.single_user and pid not in self.people:
            pid = person if person else SOLO_ID
            return f"human:{pid}"
        if pid not in self.people:
            raise TeamError(f"{pid!r} is not in team.yaml")
        return f"human:{pid}"

    def roles_of(self, actor: str) -> frozenset[str]:
        pid = actor.split(":", 1)[-1]
        if self.single_user:
            return frozenset(ROLES)
        return self.people.get(pid, frozenset())


@dataclass(frozen=True)
class Approval:
    ok: bool
    reason: str
    engine: str
    solo: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "reason": self.reason, "engine": self.engine, "solo": self.solo}


ENGINE = "shadowdesk-local (closegate approval design)"


def request_fingerprint(what: str, item: dict[str, Any], fields: dict[str, Any]) -> str:
    """SHA-256 of the exact request being approved."""
    return sha256_text(canonical({"what": what, "item": item, "fields": fields}))


def check_approval(
    team: Team,
    *,
    proposer: str,
    approver: str,
    solo: bool = False,
    fingerprint: str | None = None,
    used: frozenset[str] = frozenset(),
) -> Approval:
    """May ``approver`` approve the request ``fingerprint`` that ``proposer`` made?"""
    if not team.roles_of(approver) & APPROVER_ROLES:
        return Approval(False, f"{approver} has no approver, risk or admin role", "team.yaml")
    if fingerprint is not None and fingerprint in used:
        return Approval(False, "SINGLE_USE: this exact request was already approved", ENGINE)
    if proposer != approver:
        return Approval(True, "segregation of duties satisfied", ENGINE)
    if team.single_user and solo:
        return Approval(
            True, "self-approval in single-user mode, acknowledged with --solo", ENGINE, solo=True
        )
    hint = (
        " (single-user mode: pass --solo to acknowledge self-approval)" if team.single_user else ""
    )
    return Approval(
        False, f"SOD_SAME_ACTOR: the requester cannot approve their own request{hint}", ENGINE
    )
