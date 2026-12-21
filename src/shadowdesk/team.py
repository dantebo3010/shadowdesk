"""Team roles and segregation of duties.

``desk/team.yaml``::

    people:
      alice: [researcher]
      bob: [risk, approver]
      carol: [admin]

Roles: ``researcher`` (writes strategy cards and notes), ``risk`` and
``approver`` (review and approve), ``admin`` (everything). With no file the
desk is in **single-user mode**: one person holds every role.

Whoever proposed a strategy promotion or a mandate change cannot approve it.
The check uses closegate's real gate (``closegate_policy.gate.evaluate``, the
proposer-is-not-confirmer rule) when closegate is installed, and the same rule
locally otherwise. In single-user mode, self-approval is allowed only with an
explicit ``--solo`` acknowledgement, which is recorded in the journal.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from shadowdesk.integrations.closegate import SignoffConfig, SignoffGate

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


def check_approval(
    team: Team, *, proposer: str, approver: str, solo: bool = False, gate: SignoffGate | None = None
) -> Approval:
    """May ``approver`` approve something ``proposer`` proposed?"""
    if not team.roles_of(approver) & APPROVER_ROLES:
        return Approval(False, f"{approver} has no approver, risk or admin role", "team.yaml")
    g = gate or SignoffGate(
        SignoffConfig(materiality=1e18, confirmer_id=approver, apply_in=frozenset({"approval"}))
    )
    res = g.evaluate(
        order_ref="approval", proposer=proposer, notional=0.0, symbol="-", rationale="approval"
    )
    if res.outcome == "allow":
        return Approval(True, "segregation of duties satisfied", res.engine)
    if res.reason == "SOD_SAME_ACTOR" and team.single_user and solo:
        return Approval(
            True,
            "self-approval in single-user mode, acknowledged with --solo",
            res.engine,
            solo=True,
        )
    hint = (
        " (single-user mode: pass --solo to acknowledge self-approval)" if team.single_user else ""
    )
    return Approval(False, f"{res.reason}: {res.rule_text}{hint}", res.engine)
