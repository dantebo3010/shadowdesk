"""Interactive Brokers paper trading through ``ib_async``.

Orders go only to a paper account: the account id must start with ``DU`` and
be one of the gateway's managed accounts, checked before every request. Run
a separate TWS or IB Gateway logged in to your paper account for this (with
Read-Only API off, since it places paper orders), and keep the read-only
gateway for data.
"""

from __future__ import annotations

from typing import Any

from shadowdesk.execution.base import (
    ExecutionCapabilities,
    NotPaperEndpoint,
    VenueOrder,
    VenueOrderStatus,
)

PAPER_PREFIX = "DU"

_STATES = {
    "PendingSubmit": "new",
    "ApiPending": "new",
    "PreSubmitted": "acknowledged",
    "Submitted": "acknowledged",
    "Filled": "filled",
    "Cancelled": "cancelled",
    "ApiCancelled": "cancelled",
    "PendingCancel": "acknowledged",
    "Inactive": "rejected",
}


def is_paper_account(account: str) -> bool:
    return account.upper().startswith(PAPER_PREFIX)


PAPER_PORTS = (7497, 4002)


class IbkrPaperExecution:
    capabilities = ExecutionCapabilities(
        "ibkr",
        "Interactive Brokers paper account",
        account_rule="account id starts with DU and is managed by the connected gateway",
        notes="Uses orderRef as the client order id.",
    )

    def __init__(
        self,
        account: str,
        *,
        host: str = "127.0.0.1",
        port: int = 7497,
        client_id: int = 18,
        contracts: dict[str, dict[str, Any]] | None = None,
        ib: Any = None,
        factories: dict[str, Any] | None = None,
    ) -> None:
        if not is_paper_account(account):
            raise NotPaperEndpoint(f"{account!r} is not an IB paper account (ids start DU)")
        self.account = account
        self.contracts_cfg = contracts or {}
        if ib is None and port not in PAPER_PORTS:
            raise NotPaperEndpoint(
                f"port {port} is not an IB paper port {PAPER_PORTS} (TWS paper 7497, "
                "IB Gateway paper 4002)"
            )
        if ib is None:
            try:
                from ib_async import IB, Contract, LimitOrder, MarketOrder
            except ImportError as exc:  # pragma: no cover - depends on the extra
                raise RuntimeError("needs the ibkr extra: uv sync --extra ibkr") from exc
            ib = IB()
            ib.connect(host, port, clientId=client_id, timeout=10)
            factories = {"Contract": Contract, "LimitOrder": LimitOrder, "MarketOrder": MarketOrder}
        self._ib = ib
        self._f = factories or {}
        self._trades: dict[str, Any] = {}
        self.assert_paper()

    def assert_paper(self) -> None:
        managed = [str(a) for a in self._ib.managedAccounts()]
        if self.account not in managed:
            raise NotPaperEndpoint(f"{self.account} is not managed by this gateway ({managed})")
        if not is_paper_account(self.account):
            raise NotPaperEndpoint(f"{self.account} is not a paper account")

    def _contract(self, symbol: str) -> Any:
        spec = self.contracts_cfg.get(symbol) or {
            "secType": "STK",
            "symbol": symbol,
            "exchange": "SMART",
            "currency": "USD",
        }
        (c,) = self._ib.qualifyContracts(self._f["Contract"](**spec))
        return c

    def _status(self, coid: str, trade: Any) -> VenueOrderStatus:
        st = trade.orderStatus
        state = _STATES.get(str(st.status), "acknowledged")
        filled = float(st.filled or 0.0)
        if state == "acknowledged" and filled > 0:
            state = "partially_filled"
        avg = float(st.avgFillPrice) if st.avgFillPrice else None
        return VenueOrderStatus(coid, str(trade.order.orderId), state, filled, avg, st.status)

    def submit(self, order: VenueOrder) -> VenueOrderStatus:
        self.assert_paper()
        action = "BUY" if order.side == "buy" else "SELL"
        if order.order_type == "limit":
            o = self._f["LimitOrder"](action, order.quantity, order.limit_price)
        else:
            o = self._f["MarketOrder"](action, order.quantity)
        o.account = self.account
        o.orderRef = order.client_order_id
        o.tif = "DAY" if order.time_in_force == "day" else "GTC"
        trade = self._ib.placeOrder(self._contract(order.symbol), o)
        self._trades[order.client_order_id] = trade
        return self._status(order.client_order_id, trade)

    def _find(self, coid: str) -> Any:
        if coid in self._trades:
            return self._trades[coid]
        for t in self._ib.trades():
            if getattr(t.order, "orderRef", "") == coid:
                self._trades[coid] = t
                return t
        raise KeyError(coid)

    def get_order(self, client_order_id: str) -> VenueOrderStatus:
        return self._status(client_order_id, self._find(client_order_id))

    def cancel(self, client_order_id: str) -> VenueOrderStatus:
        self.assert_paper()
        t = self._find(client_order_id)
        self._ib.cancelOrder(t.order)
        return self._status(client_order_id, t)

    def replace(
        self, client_order_id: str, quantity: float | None = None, limit_price: float | None = None
    ) -> VenueOrderStatus:
        self.assert_paper()
        t = self._find(client_order_id)
        if quantity is not None:
            t.order.totalQuantity = quantity
        if limit_price is not None:
            t.order.lmtPrice = limit_price
        self._ib.placeOrder(t.contract, t.order)
        return self._status(client_order_id, t)

    def open_orders(self) -> list[VenueOrderStatus]:
        return [
            self._status(str(getattr(t.order, "orderRef", "")), t)
            for t in self._ib.openTrades()
            if t.order.account == self.account
        ]

    def positions(self) -> dict[str, float]:
        out: dict[str, float] = {}
        for p in self._ib.positions(self.account):
            sym = str(getattr(p.contract, "symbol", ""))
            out[sym] = out.get(sym, 0.0) + float(p.position)
        return out
