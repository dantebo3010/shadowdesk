"""API key hygiene for crypto exchanges: trade-only keys, withdrawals off, IP allowlist.

Where the exchange reports a key's permissions through its API, ``doctor``
**refuses** a key that can withdraw and **warns** when the key has no IP
allowlist. Where it does not, ``doctor`` says it could not check.

Supported today: Binance (``GET /sapi/v1/account/apiRestrictions``), Deribit
(``public/auth`` scopes: any ``:read_write`` scope is refused for shadow),
Bybit (``/v5/user/query-api``: shadow needs ``readOnly`` = 1) and OKX
(``/api/v5/account/config`` ``perm``: shadow needs Read only), all through
ccxt's implicit methods. Paper mode uses separate testnet keys. Other
exchanges are reported as unchecked.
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


def _scope_check(exchange_id: str, exchange: Any, purpose: str) -> KeyCheck | None:
    """Deribit, Bybit and OKX: shadow (``data``) keys must be read-only."""
    if exchange_id == "deribit":
        r = exchange.public_get_auth(
            {
                "grant_type": "client_credentials",
                "client_id": exchange.apiKey,
                "client_secret": exchange.secret,
            }
        )
        scope = str((r.get("result") or {}).get("scope", ""))
        rw = [s for s in scope.split() if s.endswith(":read_write")]
        if purpose == "data" and rw:
            return KeyCheck(
                True,
                False,
                trading=True,
                errors=[f"Deribit key has read_write scopes {rw}; shadow needs read-only scopes"],
            )
        return KeyCheck(True, True, trading=bool(rw))
    if exchange_id == "bybit":
        r = exchange.private_get_v5_user_query_api()
        ro = str((r.get("result") or {}).get("readOnly"))
        if purpose == "data" and ro != "1":
            return KeyCheck(
                True,
                False,
                trading=True,
                errors=["Bybit key is not read-only (readOnly != 1); shadow needs a read-only key"],
            )
        return KeyCheck(True, True, trading=ro != "1")
    if exchange_id == "okx":
        r = exchange.private_get_account_config()
        perm = str(((r.get("data") or [{}])[0]).get("perm", ""))
        perms = {p.strip() for p in perm.split(",") if p.strip()}
        errors = []
        if "withdraw" in perms:
            errors.append("OKX key can withdraw; create a key without withdrawal")
        if purpose == "data" and perms - {"read_only"}:
            errors.append(f"OKX key has {sorted(perms)}; shadow needs Read only")
        return KeyCheck(
            True,
            not errors,
            withdrawals="withdraw" in perms,
            trading="trade" in perms,
            errors=errors,
        )
    return None


def check_ccxt_key(exchange_id: str, exchange: Any, *, purpose: str = "data") -> KeyCheck:
    """``purpose``: ``data`` (shadow: should be read-only) or ``trade`` (paper/live)."""
    scoped = _scope_check(exchange_id, exchange, purpose)
    if scoped is not None:
        return scoped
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
