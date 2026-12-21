from datetime import UTC, datetime

import pytest

from shadowdesk.models import OrderProposal, OrderType, Side
from shadowdesk.risk import HARD_MAX_OPS, BookView, ConfigError, Reason, RiskConfig, RiskEngine

NOW = datetime(2024, 1, 2, 5, 0, tzinfo=UTC)  # 10:30 IST, a Tuesday


def cfg(**kw):
    base = {
        "symbol_allowlist": ["BTC/USDT", "NSE:INFY"],
        "max_order_notional": 1000,
        "max_position_notional": {"default": 2000},
    }
    base.update(kw)
    return RiskConfig.from_dict(base)


def book(**pos):
    prices = {"BTC/USDT": 100.0, "NSE:INFY": 10.0, "ETH/USDT": 10.0}
    return BookView(10_000, dict(pos), prices, 10_000, 10_000)


def check(order, c=None, b=None, now=NOW):
    eng = RiskEngine(c or cfg(), {"BTC/USDT": "crypto", "NSE:INFY": "nse"})
    return eng.check(order, b or book(), now)


def test_default_ops_is_two_and_ceiling_is_five():
    assert cfg().max_orders_per_second == 2
    assert HARD_MAX_OPS == 5
    with pytest.raises(ConfigError):
        cfg(max_orders_per_second=6)


def test_ops_limit_rejects_the_third_order_in_a_second():
    eng = RiskEngine(cfg(), {"BTC/USDT": "crypto"})
    o = OrderProposal("BTC/USDT", Side.BUY, 1)
    reasons = [eng.check(o, book(), NOW).reason for _ in range(3)]
    assert reasons[-1] == Reason.ORDER_RATE_LIMIT


def test_reason_codes():
    assert check(OrderProposal("ETH/USDT", Side.BUY, 1)).reason == Reason.SYMBOL_NOT_ALLOWED
    assert check(OrderProposal("BTC/USDT", Side.BUY, 50)).reason == Reason.ORDER_NOTIONAL_LIMIT
    assert check(OrderProposal("BTC/USDT", Side.SELL, 1)).reason == Reason.SHORTING_DISABLED
    assert check(OrderProposal("BTC/USDT", Side.BUY, 0)).reason == Reason.INVALID_ORDER
    big = book(**{"BTC/USDT": 15.0})
    assert check(OrderProposal("BTC/USDT", Side.BUY, 6), b=big).reason == Reason.POSITION_LIMIT
    assert check(OrderProposal("BTC/USDT", Side.BUY, 1)).accepted


def test_nse_market_orders_are_rejected_limit_only():
    r = check(OrderProposal("NSE:INFY", Side.BUY, 1))
    assert r.reason == Reason.LIMIT_ORDERS_ONLY
    ok = check(OrderProposal("NSE:INFY", Side.BUY, 1, order_type=OrderType.LIMIT, limit_price=10))
    assert ok.accepted


def test_config_cannot_drop_nse_from_limit_only():
    with pytest.raises(ConfigError):
        cfg(limit_only_venues=["bse"])


def test_drawdown_kill_switch_lets_reducing_orders_through():
    eng = RiskEngine(cfg(max_drawdown=0.1), {"BTC/USDT": "crypto"})
    b = BookView(8_000, {"BTC/USDT": 5.0}, {"BTC/USDT": 100.0}, 8_000, 10_000)
    assert eng.update_kill_switch(b)
    buy = eng.check(OrderProposal("BTC/USDT", Side.BUY, 1), b, NOW)
    assert buy.reason == Reason.KILL_SWITCH_DRAWDOWN
    assert eng.check(OrderProposal("BTC/USDT", Side.SELL, 1, reduce_only=True), b, NOW).accepted
