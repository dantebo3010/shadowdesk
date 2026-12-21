from datetime import UTC, datetime

import pytest

from shadowdesk.execution.alpaca import AlpacaPaperExecution
from shadowdesk.execution.base import LIVE_NOT_AVAILABLE, LiveModeNotAvailable, NotPaperEndpoint
from shadowdesk.execution.ccxt_testnet import CcxtTestnetExecution
from shadowdesk.execution.ibkr import IbkrPaperExecution
from shadowdesk.http import HttpResponse
from shadowdesk.journal import Journal, read_journal
from shadowdesk.models import Mode, OrderProposal, OrderType, Side
from shadowdesk.oms import OrderManager, OrderState, OrderStateError, client_order_id
from shadowdesk.secrets import Secret

NOW = datetime(2024, 1, 2, tzinfo=UTC)


def test_alpaca_paper_refuses_the_live_host():
    sent = []

    def transport(req):
        sent.append(req.url)
        return HttpResponse(200, b"{}")

    with pytest.raises(NotPaperEndpoint):
        AlpacaPaperExecution(
            Secret("k"), Secret("s"), base_url="https://api.alpaca.markets", transport=transport
        )
    ex = AlpacaPaperExecution(Secret("k"), Secret("s"), transport=transport)
    with pytest.raises(NotPaperEndpoint):
        ex.guard.check("https://api.alpaca.markets/v2/orders")
    assert sent == []


def test_ccxt_guard_refuses_production_hosts_with_real_ccxt():
    ex = CcxtTestnetExecution("binance", Secret("k"), Secret("s"))
    ex.assert_paper()  # sandbox mode points every API URL at the testnet
    with pytest.raises(NotPaperEndpoint):
        ex._guarded_fetch("https://api.binance.com/api/v3/order", "POST")
    with pytest.raises(NotPaperEndpoint):
        CcxtTestnetExecution("kraken", Secret("k"), Secret("s"))


def test_okx_demo_needs_the_simulated_trading_header():
    class FakeOkx:
        urls = {"api": {"rest": "https://www.okx.com"}}

        def set_sandbox_mode(self, on):
            self.sandbox = on

        def fetch(self, url, method="GET", headers=None, body=None):
            return {}

    ex = CcxtTestnetExecution("okx", exchange=FakeOkx())
    with pytest.raises(NotPaperEndpoint):
        ex.check("https://www.okx.com/api/v5/trade/order", {})
    ex.check("https://www.okx.com/api/v5/trade/order", {"x-simulated-trading": "1"})


class FakeIB:
    def __init__(self, accounts):
        self.accounts = accounts

    def managedAccounts(self):
        return self.accounts


def test_ib_paper_needs_a_du_account_and_a_paper_port():
    with pytest.raises(NotPaperEndpoint):
        IbkrPaperExecution("U1234567", ib=FakeIB(["U1234567"]))
    with pytest.raises(NotPaperEndpoint):
        IbkrPaperExecution("DU1234567", port=7496)
    with pytest.raises(NotPaperEndpoint):
        IbkrPaperExecution("DU1234567", ib=FakeIB(["DU7654321"]))
    IbkrPaperExecution("DU1234567", ib=FakeIB(["DU1234567"]))


def test_live_mode_refuses(desk, tmp_path):
    from shadowdesk.config import load_config
    from shadowdesk.gate import DeskGate
    from shadowdesk.runtime import build_execution

    cfg = load_config(desk)
    assert "v0.2" in LIVE_NOT_AVAILABLE
    with pytest.raises(LiveModeNotAvailable):
        build_execution(cfg, Mode.LIVE)
    with pytest.raises(LiveModeNotAvailable):
        DeskGate(cfg, Mode.LIVE, Journal(tmp_path / "j.jsonl"))


class FakeExec:
    def __init__(self):
        self.orders = {}
        self.pos = {}

    def assert_paper(self):
        pass

    def submit(self, o):
        from shadowdesk.execution.base import VenueOrderStatus

        self.orders[o.client_order_id] = o
        return VenueOrderStatus(o.client_order_id, "v1", "acknowledged", 0.0, None, "new")

    def open_orders(self):
        return []

    def positions(self):
        return self.pos


def test_oms_ids_are_idempotent_and_state_changes_are_journalled(tmp_path):
    j = Journal(tmp_path / "j.jsonl")
    oms = OrderManager(j, Mode.PAPER, execution=FakeExec())
    coid = client_order_id("run", 3, 0)
    assert coid == client_order_id("run", 3, 0) and len(coid) <= 24
    o, created = oms.new(
        OrderProposal("SPY", Side.BUY, 1, order_type=OrderType.LIMIT, limit_price=10), coid, NOW
    )
    again, created2 = oms.new(OrderProposal("SPY", Side.BUY, 1), coid, NOW)
    assert created and not created2 and again is o
    oms.submit(o, NOW)
    assert o.state == OrderState.ACKNOWLEDGED
    with pytest.raises(OrderStateError):
        oms._transition(o, OrderState.NEW, NOW, "back")
    # A restart rebuilds the same state from the journal.
    assert OrderManager(j, Mode.PAPER).orders[coid].state == OrderState.ACKNOWLEDGED


def test_reconcile_mismatch_halts_trading(tmp_path):
    ex = FakeExec()
    ex.pos = {"SPY": 5.0}
    oms = OrderManager(Journal(tmp_path / "j.jsonl"), Mode.PAPER, execution=ex)
    res = oms.reconcile({"SPY": 0.0}, NOW, symbols=["SPY"])
    assert not res.ok and oms.halted
    o, _ = oms.new(OrderProposal("SPY", Side.BUY, 1), "sd-x", NOW)
    assert oms.submit(o, NOW) is None and o.state == OrderState.REJECTED
    kinds = [r.kind for r in read_journal(tmp_path / "j.jsonl")]
    assert "reconcile" in kinds
