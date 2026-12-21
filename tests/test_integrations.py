import json
import math
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from shadowdesk.data.alpaca import AlpacaMarketData
from shadowdesk.data.crypto import CcxtMarketData
from shadowdesk.data.ibkr import IbkrMarketData
from shadowdesk.data.ratelimit import SourceBackoff
from shadowdesk.http import HttpResponse
from shadowdesk.integrations.autoxgb import AutoxgbScorer
from shadowdesk.integrations.carveout import CarveoutAdvisor, desk_facts
from shadowdesk.integrations.closegate import SignoffConfig, local_evaluate
from shadowdesk.integrations.eventindex import Event, EventRiskPolicy
from shadowdesk.integrations.lexcore import EMPTY_SHA256, LexcoreError, pin_provision
from shadowdesk.integrations.regulog import ProofRecorder
from shadowdesk.integrations.sigc import (
    ReferenceEvaluator,
    compile_check,
    load_sig,
    weights_from_signal,
)
from shadowdesk.keycheck import check_ccxt_key
from shadowdesk.secrets import Secret

ROOT = Path(__file__).resolve().parent.parent
SIG = ROOT / "examples" / "signals" / "trend.sig"


def test_sigc_reference_evaluator_and_long_only_weights():
    prog = load_sig(SIG)
    closes = {"A": [100 * 1.01**i for i in range(40)], "B": [100 * 0.99**i for i in range(40)]}
    panel = ReferenceEvaluator(prog).run(closes)
    assert panel["A"][-1] > 0 and panel["B"][-1] == 0
    w = weights_from_signal({"A": panel["A"][-1], "B": panel["B"][-1]}, 0.4)
    assert w == {"A": 0.4, "B": 0.0}


def test_sigc_compile_check_uses_the_real_compiler_when_present():
    res = compile_check(load_sig(SIG), sigc_bin=shutil.which("sigc"))
    if shutil.which("sigc") is None:
        assert res["checked"] is False
    else:
        assert res["ok"] is True


class FakeWorkspace:
    def get_model(self, model_id):
        return {"model_id": model_id}

    def predict(self, model_id, records):
        return [0.7 for _ in records]


def test_autoxgb_scorer_with_a_fake_workspace(tmp_path):
    folder = tmp_path / "models" / "m1"
    folder.mkdir(parents=True)
    (folder / "model_card.md").write_text("# card\n")
    s = AutoxgbScorer(tmp_path, "m1", workspace=FakeWorkspace())
    assert len(s.card["card_sha256"]) == 64
    assert s.evidence()["model_id"] == "m1"


def test_event_policy_blocks_then_reduces():
    t = datetime(2024, 3, 20, 18, tzinfo=UTC)
    pol = EventRiskPolicy(events=[Event("e1", "rates", t, "high", ("SPY",), "test")])
    assert pol.assess("SPY", t - timedelta(hours=2))[0] == "block"
    assert pol.assess("SPY", t - timedelta(hours=12))[0] == "reduce"
    assert pol.assess("BTC/USDT", t - timedelta(hours=2))[0] == "clear"


def test_closegate_style_signoff_locally():
    cfg = SignoffConfig(materiality=1000, confirmer_id="human:bob")
    r = local_evaluate(
        order_ref="1", proposer="human:bob", notional=10, symbol="X", rationale="r", cfg=cfg
    )
    assert r.outcome == "deny" and r.reason == "SOD_SAME_ACTOR"


def test_regulog_proof_record_is_deterministic(tmp_path):
    rec = ProofRecorder(tmp_path, regulog=None)
    a = rec.record(
        inputs={"x": 1}, verdict={"ok": True}, rules_digest="d", evaluated_at="2024-01-01T00:00:00Z"
    )
    b = rec.record(
        inputs={"x": 1}, verdict={"ok": True}, rules_digest="d", evaluated_at="2024-01-01T00:00:00Z"
    )
    assert a["proof_id"] == b["proof_id"] and a["sha256"] == b["sha256"]
    assert (tmp_path / a["path"]).is_file() or Path(a["path"]).is_file()


class FakeDecision:
    def to_record(self):
        return {
            "pack": "eu-mica-market-abuse",
            "pack_digest": "p",
            "verdict": "escalate",
            "decision_id": "d" * 64,
            "findings": [],
        }


class FakeCarveout:
    def __init__(self):
        self.seen = None

    def load_pack(self, pack):
        return pack

    def check(self, pack, facts, *, require_approved, decided_at):
        self.seen = (facts, require_approved)
        return FakeDecision()


def test_carveout_advice_is_advisory_and_states_only_desk_facts():
    mod = FakeCarveout()
    out = CarveoutAdvisor(module=mod).check(decided_at="2024-01-01T00:00:00Z")
    assert out["advisory"] and out["decision_id"] == "d" * 64 and len(out["record_sha256"]) == 64
    facts, require_approved = mod.seen
    assert require_approved is False
    assert facts["person"]["possesses_information"] is False
    assert desk_facts(self_trade=True)["conduct"]["false_or_misleading_signal"] is True


def test_lexcore_pin_refuses_container_rows():
    def runner(pid):
        sha = EMPTY_SHA256 if pid.endswith("art89") else "a" * 64
        return {
            "id": pid,
            "sha256": sha,
            "as_of": "2026-01-01",
            "store_text": True,
            "text": "Persons shall not...",
            "licence": "EUPL",
            "source_url": "https://x",
        }

    with pytest.raises(LexcoreError):
        pin_provision("eurlex:32023R1114:art89", runner=runner)
    pin = pin_provision("eurlex:32023R1114:art89(1)", runner=runner)
    assert pin["meta"]["artefact"]["upstream_hash"] == "lexcore-sha256:" + "a" * 64
    assert pin["meta"]["id"] == "lexcore-eurlex-32023r1114-art89-1"


class RateLimited(Exception):
    pass


class FakeExchange:
    def __init__(self, exc=None):
        self.exc = exc
        self.calls = 0

    def fetch_ohlcv(self, symbol, timeframe="1d", limit=200):
        self.calls += 1
        if self.exc:
            raise self.exc
        return [[1704067200000, 1, 2, 0.5, 1.5, 10]]


def test_ccxt_stops_on_429_and_does_not_retry():
    ex = FakeExchange(RateLimited("binance 429 Too Many Requests"))
    md = CcxtMarketData("binance", exchange=ex)
    with pytest.raises(SourceBackoff):
        md.get_bars("BTC/USDT")
    with pytest.raises(SourceBackoff):
        md.get_bars("BTC/USDT")
    assert ex.calls == 1


def test_venue_specific_stops():
    md = CcxtMarketData("deribit", exchange=FakeExchange(RuntimeError("error 10028 too_many")))
    with pytest.raises(SourceBackoff, match="10028"):
        md.get_bars("BTC/USD")
    md = CcxtMarketData("bybit", exchange=FakeExchange(RuntimeError("bybit 403 Forbidden")))
    with pytest.raises(SourceBackoff, match="10 minutes"):
        md.get_bars("BTC/USDT")


def test_alpaca_reads_bars_over_fake_http():
    seen = []

    def transport(req):
        seen.append(req)
        bars = {
            "bars": [{"t": "2024-01-02T05:00:00Z", "o": 1, "h": 2, "l": 0.5, "c": 1.5, "v": 100}],
            "next_page_token": None,
        }
        return HttpResponse(200, json.dumps(bars).encode())

    md = AlpacaMarketData(Secret("k"), Secret("s"), transport=transport, sleep=lambda s: None)
    bars = md.get_bars("SPY")
    assert bars[-1].close == 1.5
    assert all(r.method == "GET" for r in seen)
    assert "data.alpaca.markets" in seen[0].url


class FakeIB:
    def __init__(self):
        self.read_only_flag = None

    def reqAllOpenOrders(self):
        return []

    def managedAccounts(self):
        return ["DU1"]


def test_ibkr_reports_readable_order_data():
    md = IbkrMarketData(ib=FakeIB(), contract_factory=lambda **kw: kw)
    assert md.order_data_readable() is True
    assert md.managed_accounts() == ["DU1"]


class FakeKeyEx:
    apiKey = "k"
    secret = "s"

    def public_get_auth(self, params):
        return {"result": {"scope": "account:read trade:read_write"}}

    def private_get_v5_user_query_api(self):
        return {"result": {"readOnly": 0}}

    def private_get_account_config(self):
        return {"data": [{"perm": "read_only,trade"}]}


@pytest.mark.parametrize("ex", ["deribit", "bybit", "okx"])
def test_shadow_keys_must_be_read_only(ex):
    kc = check_ccxt_key(ex, FakeKeyEx(), purpose="data")
    assert kc.checked and not kc.ok


def test_nan_safe_weights():
    assert weights_from_signal({"A": math.nan}, 0.5) == {"A": 0.0}
