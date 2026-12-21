"""API key hygiene for crypto exchanges: trade-only keys, withdrawals off, IP allowlist.

Where the exchange reports a key's permissions through its API, ``doctor``
**refuses** a key that can withdraw and **warns** when the key has no IP
allowlist. Where it does not, ``doctor`` says it could not check.

Supported today: Binance (``GET /sapi/v1/account/apiRestrictions``, through
ccxt's implicit ``sapi_get_account_apirestrictions``). Other exchanges are
reported as unchecked; adding them is a good first issue.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class KeyCheck:
    checked: bool
    ok: bool
    withdrawals: bool | None = None
    ip_restricted: bool | None = None
    trading: bool | None = None
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "checked": self.checked,
            "ok": self.ok,
            "withdrawals": self.withdrawals,
            "ip_restricted": self.ip_restricted,
            "trading": self.trading,
            "warnings": self.warnings,
            "errors": self.errors,
        }


def check_ccxt_key(exchange_id: str, exchange: Any, *, purpose: str = "data") -> KeyCheck:
    """``purpose``: ``data`` (shadow: should be read-only) or ``trade`` (paper/live)."""
    if exchange_id not in ("binance", "binanceusdm", "binancecoinm"):
        return KeyCheck(
            False,
            True,
            warnings=[
                f"{exchange_id}: shadowdesk cannot read key permissions here. Check by hand: "
                "withdrawals off, IP allowlist on" + (", trading off" if purpose == "data" else "")
            ],
        )
    r = exchange.sapi_get_account_apirestrictions()
    withdrawals = bool(r.get("enableWithdrawals"))
    ip = bool(r.get("ipRestrict"))
    trading = bool(r.get("enableSpotAndMarginTrading") or r.get("enableFutures"))
    errors, warnings = [], []
    if withdrawals:
        errors.append("this key can withdraw funds; create a key with withdrawals off")
    if not ip:
        warnings.append("this key has no IP allowlist; restrict it to your machine's IP")
    if purpose == "data" and trading:
        warnings.append("this key can trade; shadow mode only needs a read-only key")
    return KeyCheck(True, not errors, withdrawals, ip, trading, warnings, errors)
