"""Sign-off gate in the closegate style: segregation of duties and materiality.

closegate (https://github.com/esploro-group/closegate) is a policy gate for
finance agents. Its ``closegate_policy.gate.evaluate`` is a pure function,
so shadowdesk calls it as a library when ``closegate-policy`` is installed
(Python 3.12+). A proposed order is mapped onto closegate's vocabulary:

=====================  ==========================================
closegate              shadowdesk
=====================  ==========================================
``MatchContext``       the proposed order
``match_id``           the order reference
``proposed_by``        the agent id (``llm:<agent>``)
``source``             ``"llm"`` (or ``"engine"`` for built-in rules)
``match_type``         ``"order"``
``amount_usd``         order notional in the desk's base currency
``account codes``      ``{symbol}``
``ActorContext``       the desk's auto-confirm actor (``engine:shadowdesk``)
``Action.CONFIRM``     "may this order go ahead without a person?"
=====================  ==========================================

closegate answers ``Allow``, ``RequireHumanApproval`` (over materiality, or a
symbol on the always-human list) or ``Deny`` (for example, the proposer
confirming its own order). In v0.1 there is no live mode, so an order that
needs a person is recorded as ``HUMAN_SIGNOFF_REQUIRED`` and not filled,
even in shadow. When closegate is not installed, :func:`local_evaluate`
applies the same rules, and the evidence says which engine decided.

The materiality threshold is compared with the notional in the desk's base
currency (closegate's field is named ``amount_usd``; it is just a number).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

POLICY_SOURCE = "shadowdesk desk config#/signoff"

TEXT = {
    "SOD_SAME_ACTOR": "The actor that proposed an order may not also approve it.",
    "MATERIALITY_OVER_THRESHOLD": (
        "Orders above the materiality threshold need a person's sign-off; "
        "an engine or an AI agent may not approve them."
    ),
    "ACCOUNT_FORCED_HUMAN": "Orders in symbols on the always-human list need a person's sign-off.",
    "STATE_INVALID": "Only a proposed order can be approved.",
    "STRATEGY_REQUIRES_HUMAN": "This order type always needs a person's sign-off.",
    "MISSING_RATIONALE": "An order above materiality needs a written rationale.",
}


@dataclass(frozen=True)
class SignoffConfig:
    materiality: float = 5_000.0
    always_human_symbols: frozenset[str] = field(default_factory=frozenset)
    confirmer_id: str = "engine:shadowdesk"
    apply_in: frozenset[str] = frozenset({"shadow"})

    @classmethod
    def from_dict(cls, raw: dict[str, Any] | None) -> SignoffConfig:
        raw = raw or {}
        return cls(
            materiality=float(raw.get("materiality", 5_000.0)),
            always_human_symbols=frozenset(str(s) for s in raw.get("always_human_symbols", [])),
            confirmer_id=str(raw.get("confirmer_id", "engine:shadowdesk")),
            apply_in=frozenset(str(m) for m in raw.get("apply_in", ["shadow"])),
        )


@dataclass(frozen=True)
class SignoffResult:
    outcome: str  # allow | human | deny
    reason: str | None
    rule_text: str | None
    rule_source: str | None
    engine: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "outcome": self.outcome,
            "reason": self.reason,
            "rule_text": self.rule_text,
            "rule_source": self.rule_source,
            "engine": self.engine,
        }


def _kind(actor_id: str) -> str:
    return actor_id.split(":", 1)[0] if ":" in actor_id else "llm"


def local_evaluate(
    *,
    order_ref: str,
    proposer: str,
    notional: float,
    symbol: str,
    rationale: str,
    cfg: SignoffConfig,
) -> SignoffResult:
    """closegate's CONFIRM decision matrix, for when closegate is not installed."""
    del order_ref
    actor = cfg.confirmer_id
    kind = _kind(actor)
    source = _kind(proposer)

    def res(outcome: str, reason: str) -> SignoffResult:
        return SignoffResult(
            outcome, reason, TEXT[reason], f"{POLICY_SOURCE}/{reason}", "shadowdesk-local"
        )

    if proposer == actor:
        return res("deny", "SOD_SAME_ACTOR")
    if symbol in cfg.always_human_symbols and kind != "human":
        return res("human", "ACCOUNT_FORCED_HUMAN")
    if kind != "human" and notional > cfg.materiality:
        return res("human", "MATERIALITY_OVER_THRESHOLD")
    if source == "llm" and kind == "llm":
        return res("deny", "SOD_SAME_ACTOR")
    if notional > cfg.materiality and not rationale.strip():
        return res("deny", "MISSING_RATIONALE")
    return SignoffResult("allow", None, None, None, "shadowdesk-local")


class SignoffGate:
    """Uses closegate's real ``evaluate`` when importable, else :func:`local_evaluate`."""

    def __init__(
        self, cfg: SignoffConfig, *, closegate_gate: Any = None, closegate_clauses: Any = None
    ) -> None:
        self.cfg = cfg
        self._gate = closegate_gate
        self._clauses = closegate_clauses
        if self._gate is None:
            try:
                from closegate_policy import clauses as cg_clauses
                from closegate_policy import gate as cg_gate

                self._gate, self._clauses = cg_gate, cg_clauses
            except ImportError:
                self._gate = None
        self._config = self._build_config() if self._gate is not None else None

    @property
    def engine(self) -> str:
        return "closegate_policy" if self._gate is not None else "shadowdesk-local"

    def _build_config(self) -> Any:
        assert self._gate is not None and self._clauses is not None
        reason_enum = self._clauses.PolicyReason
        clause_cls = self._clauses.PolicyClause
        clauses = {
            reason_enum(r): clause_cls(
                reason=reason_enum(r), rule_text=t, rule_source=f"{POLICY_SOURCE}/{r}"
            )
            for r, t in TEXT.items()
        }
        return self._gate.PolicyConfig(
            materiality_threshold_usd=Decimal(str(self.cfg.materiality)),
            always_human_accounts=frozenset(self.cfg.always_human_symbols),
            no_auto_confirm_match_types=frozenset(),
            clauses=clauses,
            strategy_clauses_by_match_type={},
        )

    def evaluate(
        self, *, order_ref: str, proposer: str, notional: float, symbol: str, rationale: str
    ) -> SignoffResult:
        if self._gate is None:
            return local_evaluate(
                order_ref=order_ref,
                proposer=proposer,
                notional=notional,
                symbol=symbol,
                rationale=rationale,
                cfg=self.cfg,
            )
        g = self._gate
        decision = g.evaluate(
            action=g.Action.CONFIRM,
            match=g.MatchContext(
                match_id=order_ref,
                state="PROPOSED_MATCH",
                proposed_by=proposer,
                source=_kind(proposer),
                match_type="order",
                amount_usd=Decimal(str(round(notional, 8))),
                entity_id=None,
            ),
            actor=g.ActorContext(id=self.cfg.confirmer_id, kind=_kind(self.cfg.confirmer_id)),
            match_account_codes={symbol},
            rationale=rationale or None,
            config=self._config,
        )
        if isinstance(decision, g.Allow):
            return SignoffResult("allow", None, None, None, "closegate_policy")
        outcome = "human" if isinstance(decision, g.RequireHumanApproval) else "deny"
        clause = decision.clause
        return SignoffResult(
            outcome,
            str(clause.reason.value),
            clause.rule_text,
            clause.rule_source,
            "closegate_policy",
        )
