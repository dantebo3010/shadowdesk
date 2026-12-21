"""Crypto exchange testnets through ccxt: Binance spot/futures testnet, Bybit testnet,
OKX demo trading and Deribit test.

The exchange is put in ccxt's sandbox mode, and its low-level ``fetch`` (the
one function every ccxt REST call goes through) is replaced on the instance by
a guard: a request to any host outside the exchange's declared testnet hosts
raises :class:`NotPaperEndpoint` before it is sent. For OKX, whose demo
trading shares the production host, the guard also requires the
``x-simulated-trading: 1`` header that ccxt's sandbox mode adds.

Use testnet keys (created on the testnet site); they are separate from your
real keys.
"""

from __future__ import annotations

from typing import Any

from shadowdesk.execution.base import (
    ExecutionCapabilities,
    NotPaperEndpoint,
    VenueOrder,
    VenueOrderStatus,
    host_of,
)
from shadowdesk.secrets import Secret

#: Testnet hosts per ccxt exchange id. Anything else is refused in paper mode.
TESTNET_HOSTS: dict[str, tuple[str, ...]] = {
    "binance": ("testnet.binance.vision", "testnet.binancefuture.com"),
    "binanceusdm": ("testnet.binancefuture.com",),
    "binancecoinm": ("testnet.binancefuture.com",),
    "bybit": ("api-testnet.bybit.com",),
    "okx": ("www.okx.com", "aws.okx.com"),  # demo trading: same host, header required
    "deribit": ("test.deribit.com",),
}
HEADER_REQUIRED: dict[str, tuple[str, str]] = {"okx": ("x-simulated-trading", "1")}

_STATES = {
    "open": "acknowledged",
    "closed": "filled",
    "canceled": "cancelled",
    "cancelled": "cancelled",
    "expired": "expired",
    "rejected": "rejected",
}


class CcxtTestnetExecution:
    capabilities = ExecutionCapabilities(
        "ccxt-testnet",
        "Crypto exchange testnets via ccxt",
        paper_hosts=tuple(sorted({h for hs in TESTNET_HOSTS.values() for h in hs})),
        account_rule="ccxt sandbox mode; testnet hosts only (OKX: demo header)",
        notes="binance, binanceusdm, binancecoinm, bybit, okx (demo), deribit (test)",
    )

    def __init__(
        self,
        exchange_id: str,
        api_key: Secret | None = None,
        api_secret: Secret | None = None,
        password: Secret | None = None,
        *,
        exchange: Any = None,
    ) -> None:
        if exchange_id not in TESTNET_HOSTS:
            raise NotPaperEndpoint(
                f"no known testnet for {exchange_id!r}; paper mode supports {sorted(TESTNET_HOSTS)}"
            )
        self.exchange_id = exchange_id
        self.allowed = TESTNET_HOSTS[exchange_id]
        if exchange is None:
            try:
                import ccxt
            except ImportError as exc:  # pragma: no cover - depends on the extra
                raise RuntimeError("needs the crypto extra: uv sync --extra crypto") from exc
            params: dict[str, Any] = {"enableRateLimit": True}
            if api_key and api_secret:
                params.update(apiKey=api_key.reveal(), secret=api_secret.reveal())
                if password:
                    params["password"] = password.reveal()
            exchange = getattr(ccxt, exchange_id)(params)
        exchange.set_sandbox_mode(True)
        self._inner_fetch = exchange.fetch
        exchange.fetch = self._guarded_fetch  # every REST call passes through here
        self._ex = exchange
        self._ids: dict[str, tuple[str, str]] = {}

    def _guarded_fetch(
        self, url: str, method: str = "GET", headers: Any = None, body: Any = None
    ) -> Any:
        self.check(url, headers)
        return self._inner_fetch(url, method, headers, body)

    def check(self, url: str, headers: Any = None) -> None:
        host = host_of(url)
        if host not in self.allowed:
            raise NotPaperEndpoint(
                f"refused {host!r}: {self.exchange_id} paper mode may only "
                f"reach {list(self.allowed)}"
            )
        need = HEADER_REQUIRED.get(self.exchange_id)
        if need:
            got = {str(k).lower(): str(v) for k, v in (headers or {}).items()}
            if got.get(need[0]) != need[1]:
                raise NotPaperEndpoint(
                    f"refused: {self.exchange_id} demo trading needs header {need[0]}: {need[1]}"
                )

    def assert_paper(self) -> None:
        urls = self._ex.urls.get("api")
        flat = [urls] if isinstance(urls, str) else list((urls or {}).values())
        for u in flat:
            if isinstance(u, str) and u.startswith("http") and host_of(u) not in self.allowed:
                raise NotPaperEndpoint(f"{self.exchange_id} API URL {u} is not a testnet host")

    def _status(self, d: dict[str, Any]) -> VenueOrderStatus:
        state = _STATES.get(str(d.get("status")), "acknowledged")
        filled = float(d.get("filled") or 0.0)
        if state == "acknowledged" and filled > 0:
            state = "partially_filled"
        return VenueOrderStatus(
            str(d.get("clientOrderId") or ""),
            str(d.get("id")),
            state,
            filled,
            d.get("average"),
            str(d.get("status")),
        )

    def submit(self, order: VenueOrder) -> VenueOrderStatus:
        self.assert_paper()
        d = self._ex.create_order(
            order.symbol,
            order.order_type,
            order.side,
            order.quantity,
            order.limit_price,
            {"clientOrderId": order.client_order_id},
        )
        self._ids[order.client_order_id] = (str(d["id"]), order.symbol)
        st = self._status(d)
        return VenueOrderStatus(
            order.client_order_id,
            st.venue_order_id,
            st.state,
            st.filled_qty,
            st.avg_price,
            st.detail,
        )

    def get_order(self, client_order_id: str) -> VenueOrderStatus:
        vid, sym = self._ids[client_order_id]
        st = self._status(self._ex.fetch_order(vid, sym))
        return VenueOrderStatus(
            client_order_id, vid, st.state, st.filled_qty, st.avg_price, st.detail
        )

    def cancel(self, client_order_id: str) -> VenueOrderStatus:
        self.assert_paper()
        vid, sym = self._ids[client_order_id]
        self._ex.cancel_order(vid, sym)
        return self.get_order(client_order_id)

    def replace(
        self, client_order_id: str, quantity: float | None = None, limit_price: float | None = None
    ) -> VenueOrderStatus:
        self.assert_paper()
        vid, sym = self._ids[client_order_id]
        cur = self._ex.fetch_order(vid, sym)
        d = self._ex.edit_order(
            vid,
            sym,
            cur.get("type", "limit"),
            cur.get("side"),
            quantity if quantity is not None else cur.get("amount"),
            limit_price if limit_price is not None else cur.get("price"),
        )
        self._ids[client_order_id] = (str(d["id"]), sym)
        return self.get_order(client_order_id)

    def open_orders(self) -> list[VenueOrderStatus]:
        return [self._status(d) for d in self._ex.fetch_open_orders()]

    def positions(self) -> dict[str, float]:
        bal = self._ex.fetch_balance()
        return {k: float(v) for k, v in sorted((bal.get("total") or {}).items()) if v}
