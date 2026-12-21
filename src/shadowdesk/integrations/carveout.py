"""Advisory market-abuse checks with carveout (optional extra ``carveout``).

For crypto proposals, shadowdesk runs carveout's ``eu-mica-market-abuse``
pack in-process (``carveout.check(pack, facts, require_approved=False)``)
and journals the full decision record (``Decision.to_record()``), cited by
its ``decision_id`` plus shadowdesk's own SHA-256 of the canonical record.

**Advisory only.** Every rule in the pack is still a draft, and the facts are
the desk's own assertions, so a blocking gate would escalate everything.
The verdict never changes the risk gate's answer; reports show it as
advisory. See docs/integrations.md.

Facts the desk can state for its own-account orders: it acts on public
market data only (no inside information), it is not an issuer, offeror or
applicant, it disseminates no information, and whether the order would trade
against the desk's own resting order. Everything else is left unknown, which
carveout reports as ``escalate``.
"""

from __future__ import annotations

import importlib
from typing import Any

from shadowdesk.journal import canonical, sha256_text

DEFAULT_PACK = "eu-mica-market-abuse"


def desk_facts(*, self_trade: bool = False) -> dict[str, Any]:
    """What shadowdesk can honestly assert about one own-account order."""
    return {
        # BTC and ETH style coins listed on an exchange: in MiCA's market-abuse scope.
        "product": {
            "admitted_or_admission_requested": True,
            "kind": "crypto_asset_other",
            "unique_non_fungible": False,
        },
        "actor": {"is_issuer_offeror_or_applicant": False, "excluded_by_art2_2": False},
        "person": {"possesses_information": False},
        "conduct": {
            "trade_order_or_behaviour": True,
            "disseminated_information": False,
            "voiced_opinion_via_media": False,
            "fictitious_device_or_deception": False,
            # Would the order trade against the desk's own resting order?
            "false_or_misleading_signal": self_trade,
        },
    }


class CarveoutAdvisor:
    """Runs one pack per order, advisory only."""

    def __init__(self, pack: str = DEFAULT_PACK, *, module: Any = None) -> None:
        mod = module or importlib.import_module("carveout")
        self._mod = mod
        self.pack_id = pack
        self._pack = mod.load_pack(pack)

    def check(self, *, decided_at: str, self_trade: bool = False) -> dict[str, Any]:
        facts = desk_facts(self_trade=self_trade)
        decision = self._mod.check(self._pack, facts, require_approved=False, decided_at=decided_at)
        rec = decision.to_record()
        return {
            "advisory": True,
            "engine": "carveout",
            "pack": rec.get("pack", self.pack_id),
            "pack_digest": rec.get("pack_digest"),
            "verdict": rec.get("verdict"),
            "decision_id": rec.get("decision_id"),
            "record_sha256": sha256_text(canonical(rec)),
            "record": rec,
            "note": "advisory: carveout rules are drafts and the facts are the desk's own "
            "assertions; this never changes the risk gate's decision",
        }


def build_advisor(raw: dict[str, Any]) -> CarveoutAdvisor | None:
    sec = raw.get("carveout") or {}
    if not isinstance(sec, dict) or not sec.get("enabled"):
        return None
    try:
        return CarveoutAdvisor(str(sec.get("pack", DEFAULT_PACK)))
    except ImportError as exc:
        raise RuntimeError(
            "carveout.enabled is true but carveout is not installed: add the carveout extra"
        ) from exc
