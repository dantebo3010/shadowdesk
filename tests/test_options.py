import math
from datetime import date

import pytest

from shadowdesk.config import load_config
from shadowdesk.options.chain import ChainSpec, synthetic_chain
from shadowdesk.options.contracts import Leg, OptionContract, Structure
from shadowdesk.options.pricing import (
    black76,
    black_scholes,
    implied_vol,
    inverse_black76,
)
from shadowdesk.options.risk import BookGreeks, OptionsRiskConfig, check_structure, options_level
from shadowdesk.options.strategies import build
from shadowdesk.risk import Reason
from shadowdesk.sim import run_sim
from shadowdesk.verify import verify_run

TODAY = date(2024, 3, 4)


def test_black_scholes_known_values():
    g = black_scholes("c", 100, 100, 1, 0.2, 0.05)
    assert g.price == pytest.approx(10.4506, abs=1e-4)
    assert g.delta == pytest.approx(0.6368, abs=1e-4)
    assert black_scholes("p", 100, 100, 1, 0.2, 0.05).price == pytest.approx(5.5735, abs=1e-4)
    # Hull, Options Futures and Other Derivatives: S=42, K=40, r=10%, vol 20%, 6 months.
    assert black_scholes("c", 42, 40, 0.5, 0.2, 0.1).price == pytest.approx(4.76, abs=0.01)
    assert black_scholes("p", 42, 40, 0.5, 0.2, 0.1).price == pytest.approx(0.81, abs=0.01)


def test_black76_known_value_and_parity():
    # Hull: futures put, F=K=20, r=9%, vol 25%, 4 months -> 1.12
    assert black76("p", 20, 20, 4 / 12, 0.25, 0.09).price == pytest.approx(1.12, abs=0.01)
    c, p = black76("c", 105, 100, 0.5, 0.3, 0.03), black76("p", 105, 100, 0.5, 0.3, 0.03)
    assert c.price - p.price == pytest.approx(math.exp(-0.015) * 5, abs=1e-9)


def test_inverse_options_are_priced_in_coin_with_coin_parity():
    f, k, t = 60_000.0, 65_000.0, 30 / 365
    c, p = inverse_black76("c", f, k, t, 0.6), inverse_black76("p", f, k, t, 0.6)
    assert c.price - p.price == pytest.approx((f - k) / f, abs=1e-9)
    assert c.delta == pytest.approx(black76("c", f, k, t, 0.6).delta - c.price)


@pytest.mark.parametrize(
    "model,right,s,k",
    [
        ("black_scholes", "c", 100, 110),
        ("black76", "p", 50, 45),
        ("inverse_black76", "c", 3000, 3200),
    ],
)
def test_implied_vol_round_trip(model, right, s, k):
    from shadowdesk.options.pricing import price_option

    px = price_option(model, right, s, k, 0.25, 0.37, 0.02).price
    assert implied_vol(px, model, right, s, k, 0.25, 0.02) == pytest.approx(0.37, abs=1e-6)


def nifty_chain():
    spec = ChainSpec(
        "NIFTY", 50, multiplier=75, currency="INR", atm_vol=0.14, skew=-0.25, expiry_weekday=1
    )
    return spec, synthetic_chain(spec, 22_000, TODAY)


def test_synthetic_chain_has_a_put_skew():
    spec, chain = nifty_chain()
    exp = sorted({q.contract.expiry for q in chain})[2]
    puts = sorted(
        (q for q in chain if q.contract.expiry == exp and q.contract.right == "put"),
        key=lambda q: q.contract.strike,
    )
    assert puts[0].iv > puts[len(puts) // 2].iv  # lower strikes, higher vol
    assert all(q.ask >= q.bid >= 0 for q in chain)


LOOSE = OptionsRiskConfig(
    max_loss_per_structure=1e12,
    max_contract_value=1e12,
    max_portfolio_delta=1e12,
    max_portfolio_vega=1e12,
    max_premium_at_risk=1e12,
)


def quotes(s, chain):
    by = {q.contract.symbol: q for q in chain}
    return {lg.contract.symbol: by[lg.contract.symbol] for lg in s.legs}


def gate(s, chain, cfg=None, today=TODAY):
    return check_structure(
        cfg or LOOSE, s, quotes(s, chain), today, BookGreeks(), ("NIFTY",), fx=1.0
    )


def test_defined_risk_spread_passes_and_naked_short_is_rejected():
    _, chain = nifty_chain()
    spread = build("bull_put", chain, TODAY, {"short_delta": 0.2, "width": 100, "min_dte": 7})
    assert gate(spread, chain).ok
    naked = Structure("naked_put", (spread.legs[0],))
    d = gate(naked, chain)
    assert not d.ok and d.reason == Reason.NAKED_SHORT_OPTION
    call = build("bear_call", chain, TODAY, {"short_delta": 0.2, "width": 100, "min_dte": 7})
    assert gate(Structure("naked_call", (call.legs[0],)), chain).reason == Reason.NAKED_SHORT_OPTION


def test_options_level_caps_strategies():
    _, chain = nifty_chain()
    condor = build("iron_condor", chain, TODAY, {"short_delta": 0.2, "width": 100, "min_dte": 7})
    assert options_level(condor) == 3
    from dataclasses import replace

    cfg = replace(LOOSE, broker_options_level=2)
    assert gate(condor, chain, cfg).reason == Reason.OPTIONS_LEVEL


def test_expiry_day_dte_and_loss_limits():
    _, chain = nifty_chain()
    spread = build("bull_put", chain, TODAY, {"short_delta": 0.2, "width": 100, "min_dte": 7})
    exp = spread.expiry
    assert gate(spread, chain, today=exp).reason == Reason.EXPIRY_DAY
    near = date.fromordinal(exp.toordinal() - 3)
    assert gate(spread, chain, today=near).reason == Reason.MIN_DAYS_TO_EXPIRY
    from dataclasses import replace

    tight = replace(LOOSE, max_loss_per_structure=10)
    assert gate(spread, chain, tight).reason == Reason.MAX_LOSS_PER_STRUCTURE
    small = replace(LOOSE, max_contract_value=1000)
    assert gate(spread, chain, small).reason == Reason.CONTRACT_VALUE_LIMIT


def test_max_loss_of_a_put_spread_is_width_less_credit():
    _, chain = nifty_chain()
    s = build("bull_put", chain, TODAY, {"short_delta": 0.2, "width": 100, "min_dte": 7})
    m = gate(s, chain).metrics
    credit = -m["entry_cost"]
    assert m["max_loss"] == pytest.approx(100 * 75 - credit, rel=1e-6)


def test_covered_call_and_cash_secured_put_are_defined_risk():
    _, chain = nifty_chain()
    cc = build("covered_call", chain, TODAY, {"short_delta": 0.25, "min_dte": 7})
    csp = build("cash_secured_put", chain, TODAY, {"short_delta": 0.25, "min_dte": 7})
    assert options_level(cc) == 1 and options_level(csp) == 1
    assert gate(cc, chain).ok and gate(csp, chain).ok


def test_payoff_and_physical_contract_fields():
    c = OptionContract("SPY", date(2024, 6, 21), 500, "call", "american", 100, "physical")
    s = Structure("long_call", (Leg(c, 1),))
    assert s.payoff(510) == pytest.approx(1000)
    assert c.symbol == "SPY-20240621-500-C"


def test_options_sim_is_deterministic_and_journals_the_disclosure(desk, tmp_path):
    cfg = load_config(desk, "nifty-put-spread")
    a, b = run_sim(cfg, tmp_path / "a"), run_sim(cfg, tmp_path / "b")
    assert a.head == b.head and a.fills > 0
    assert verify_run(tmp_path / "a")["ok"]
    first = (tmp_path / "a" / "journal.jsonl").read_text().splitlines()[0]
    assert '"risk_disclosure"' in first
    assert '"order_type":"limit"' in (tmp_path / "a" / "journal.jsonl").read_text()


def test_american_short_deep_itm_is_assigned_early(tmp_path):
    import yaml

    from shadowdesk.data.synthetic import write_sample

    write_sample("us", tmp_path / "us.csv")
    raw = {
        "desk": {"name": "aa", "base_currency": "USD", "starting_cash": 100000},
        "symbols": {"SPY": {"venue": "us"}},
        "data": {"source": "csv", "path": "us.csv"},
        "risk": {"symbol_allowlist": ["SPY"]},
        "options_risk": {
            "max_loss_per_structure": 1e9,
            "max_contract_value": 1e9,
            "max_portfolio_delta": 1e9,
            "max_portfolio_vega": 1e9,
            "max_premium_at_risk": 1e9,
            "min_open_interest": 0,
            "max_spread_pct": 5,
        },
        "strategy": {
            "kind": "options",
            "underlying": "SPY",
            "template": "covered_call",
            "params": {"short_delta": 0.9, "min_dte": 20, "max_dte": 60},
            "take_profit": 99,
            "stop_loss": 99,
            "exit_days_to_expiry": 0,
            "early_assignment_time_value": 5.0,
            "chain": {
                "strike_step": 5,
                "multiplier": 100,
                "style": "american",
                "settlement": "physical",
                "atm_vol": 0.15,
            },
        },
    }
    (tmp_path / "d.yaml").write_text(yaml.safe_dump(raw))
    cfg = load_config(tmp_path / "d.yaml")
    run_sim(cfg, tmp_path / "run")
    text = (tmp_path / "run" / "journal.jsonl").read_text()
    assert '"early_assignment"' in text
    assert verify_run(tmp_path / "run")["ok"]
