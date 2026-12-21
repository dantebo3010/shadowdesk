"""The ``Execution`` interface, separate from market data, and the paper-only guards.

A venue opts into execution by shipping a class that implements
:class:`Execution` (``submit``, ``cancel``, ``replace``, plus reads for
reconciliation). In v0.1 the only mode that uses it is ``paper``, and every
execution adapter must prove, before each request, that it is talking to a
broker paper account or an exchange testnet:

* HTTP adapters route every request through :class:`HostGuard`, which
  refuses any host that is not one of the adapter's declared paper hosts;
* the IB adapter refuses any account that is not a paper account (``DU...``).

``live`` mode exists as a code path and refuses to start in v0.1; see
docs/automation.md. The agent never reaches this module: its only way to act
is the MCP ``propose_orders`` tool, which goes through the risk gate and the
order manager.
"""

from __future__ import annotations

import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from shadowdesk.http import HttpRequest, HttpResponse, Transport

LIVE_NOT_AVAILABLE = "live mode lands in v0.2; see docs/automation.md"


class NotPaperEndpoint(PermissionError):
    """A request was about to leave for a host or account that is not paper/testnet."""


class LiveModeNotAvailable(RuntimeError):
    pass


@dataclass(frozen=True)
class ExecutionCapabilities:
    id: str
    name: str
    paper_hosts: tuple[str, ...] = ()
    account_rule: str = ""  # human-readable paper-account rule, e.g. "account id starts DU"
    order_types: tuple[str, ...] = ("market", "limit")
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "paper_hosts": list(self.paper_hosts),
            "account_rule": self.account_rule,
            "order_types": list(self.order_types),
            "notes": self.notes,
        }


@dataclass(frozen=True)
class VenueOrder:
    client_order_id: str
    symbol: str
    side: str  # buy | sell
    quantity: float
    order_type: str = "limit"
    limit_price: float | None = None
    time_in_force: str = "day"


@dataclass(frozen=True)
class VenueOrderStatus:
    client_order_id: str
    venue_order_id: str | None
    state: str  # an OrderState value
    filled_qty: float = 0.0
    avg_price: float | None = None
    detail: str = ""
    raw: dict[str, Any] = field(default_factory=dict, compare=False)


@runtime_checkable
class Execution(Protocol):
    capabilities: ExecutionCapabilities

    def assert_paper(self) -> None:
        """Raise :class:`NotPaperEndpoint` unless this adapter targets paper/testnet."""
        ...

    def submit(self, order: VenueOrder) -> VenueOrderStatus: ...

    def cancel(self, client_order_id: str) -> VenueOrderStatus: ...

    def replace(
        self, client_order_id: str, quantity: float | None = None, limit_price: float | None = None
    ) -> VenueOrderStatus: ...

    def get_order(self, client_order_id: str) -> VenueOrderStatus: ...

    def open_orders(self) -> list[VenueOrderStatus]: ...

    def positions(self) -> dict[str, float]: ...


def host_of(url: str) -> str:
    return (urllib.parse.urlsplit(url).hostname or "").lower()


class HostGuard:
    """Wraps a transport; only declared paper/testnet hosts get through."""

    def __init__(
        self,
        allowed: tuple[str, ...],
        inner: Transport,
        extra_check: Callable[[HttpRequest], None] | None = None,
    ) -> None:
        self.allowed = tuple(h.lower() for h in allowed)
        self.inner = inner
        self.extra_check = extra_check

    def check(self, url: str) -> None:
        host = host_of(url)
        if host not in self.allowed:
            raise NotPaperEndpoint(
                f"refused a request to {host!r}: paper mode may only reach {list(self.allowed)}"
            )

    def __call__(self, req: HttpRequest) -> HttpResponse:
        self.check(req.url)
        if self.extra_check is not None:
            self.extra_check(req)
        return self.inner(req)
