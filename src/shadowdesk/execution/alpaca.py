"""Alpaca paper trading. Every request goes through a guard that allows only
``paper-api.alpaca.markets``; live keys or the live host are refused."""

from __future__ import annotations

from typing import Any

from shadowdesk.execution.base import (
    ExecutionCapabilities,
    HostGuard,
    NotPaperEndpoint,
    VenueOrder,
    VenueOrderStatus,
)
from shadowdesk.http import JsonClient, Transport, urllib_transport
from shadowdesk.secrets import Secret

PAPER_HOST = "paper-api.alpaca.markets"

_STATES = {
    "new": "acknowledged",
    "accepted": "acknowledged",
    "pending_new": "acknowledged",
    "accepted_for_bidding": "acknowledged",
    "pending_replace": "acknowledged",
    "pending_cancel": "acknowledged",
    "calculated": "acknowledged",
    "partially_filled": "partially_filled",
    "filled": "filled",
    "canceled": "cancelled",
    "replaced": "cancelled",
    "stopped": "acknowledged",
    "rejected": "rejected",
    "suspended": "rejected",
    "expired": "expired",
    "done_for_day": "expired",
}


class AlpacaPaperExecution:
    capabilities = ExecutionCapabilities(
        "alpaca",
        "Alpaca paper trading",
        paper_hosts=(PAPER_HOST,),
        account_rule="paper keys; host paper-api.alpaca.markets",
        order_types=("market", "limit"),
        notes="US stocks and crypto. Client order ids are passed through for idempotency.",
    )

    def __init__(
        self,
        api_key: Secret,
        api_secret: Secret,
        *,
        base_url: str | None = None,
        transport: Transport | None = None,
    ) -> None:
        url = base_url or f"https://{PAPER_HOST}"
        self.guard = HostGuard(self.capabilities.paper_hosts, transport or urllib_transport)
        self.guard.check(url)  # refuse a live base URL before anything is sent
        self._http = JsonClient(
            url,
            {"APCA-API-KEY-ID": api_key.reveal(), "APCA-API-SECRET-KEY": api_secret.reveal()},
            self.guard,
        )
        self._ids: dict[str, str] = {}

    def assert_paper(self) -> None:
        self.guard.check(self._http.base_url)

    @staticmethod
    def _status(d: dict[str, Any]) -> VenueOrderStatus:
        avg = d.get("filled_avg_price")
        return VenueOrderStatus(
            client_order_id=str(d.get("client_order_id")),
            venue_order_id=str(d.get("id")),
            state=_STATES.get(str(d.get("status")), "acknowledged"),
            filled_qty=float(d.get("filled_qty") or 0.0),
            avg_price=float(avg) if avg not in (None, "") else None,
            detail=str(d.get("status")),
        )

    def _venue_id(self, coid: str) -> str:
        if coid not in self._ids:
            d = self._http.get("/v2/orders:by_client_order_id", client_order_id=coid)
            self._ids[coid] = str(d["id"])
        return self._ids[coid]

    def submit(self, order: VenueOrder) -> VenueOrderStatus:
        self.assert_paper()
        body: dict[str, Any] = {
            "symbol": order.symbol.replace("/", "") if "/" not in order.symbol else order.symbol,
            "qty": f"{order.quantity:g}",
            "side": order.side,
            "type": order.order_type,
            "time_in_force": "gtc" if "/" in order.symbol else order.time_in_force,
            "client_order_id": order.client_order_id,
        }
        if order.order_type == "limit":
            if order.limit_price is None:
                raise ValueError("a limit order needs a limit price")
            body["limit_price"] = f"{order.limit_price:g}"
        d = self._http.request("POST", "/v2/orders", payload=body)
        st = self._status(d)
        if st.venue_order_id:
            self._ids[order.client_order_id] = st.venue_order_id
        return st

    def get_order(self, client_order_id: str) -> VenueOrderStatus:
        d = self._http.get("/v2/orders:by_client_order_id", client_order_id=client_order_id)
        return self._status(d)

    def cancel(self, client_order_id: str) -> VenueOrderStatus:
        self.assert_paper()
        self._http.request("DELETE", f"/v2/orders/{self._venue_id(client_order_id)}")
        return self.get_order(client_order_id)

    def replace(
        self, client_order_id: str, quantity: float | None = None, limit_price: float | None = None
    ) -> VenueOrderStatus:
        self.assert_paper()
        body: dict[str, Any] = {}
        if quantity is not None:
            body["qty"] = f"{quantity:g}"
        if limit_price is not None:
            body["limit_price"] = f"{limit_price:g}"
        d = self._http.request(
            "PATCH", f"/v2/orders/{self._venue_id(client_order_id)}", payload=body
        )
        return self._status(d)

    def open_orders(self) -> list[VenueOrderStatus]:
        return [self._status(d) for d in self._http.get("/v2/orders", status="open")]

    def positions(self) -> dict[str, float]:
        out: dict[str, float] = {}
        for p in self._http.get("/v2/positions"):
            sym = str(p["symbol"])
            if p.get("asset_class") == "crypto" and "/" not in sym and sym.endswith("USD"):
                sym = sym[:-3] + "/USD"
            out[sym] = float(p["qty"])
        return out


__all__ = ["PAPER_HOST", "AlpacaPaperExecution", "NotPaperEndpoint"]
