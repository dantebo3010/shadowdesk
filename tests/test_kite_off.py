import pytest
import yaml

from shadowdesk.config import load_config
from shadowdesk.data.kite import KiteMarketData, KiteTermsNotAcknowledged
from shadowdesk.runtime import build_feed


def kite_desk(tmp_path, ack=None):
    raw = {
        "symbols": {"NSE:INFY": {"venue": "nse", "currency": "INR"}},
        "data": {"source": "kite"},
        "risk": {"symbol_allowlist": ["NSE:INFY"]},
    }
    if ack is not None:
        raw["kite"] = {"acknowledge_terms": ack}
    p = tmp_path / "d.yaml"
    p.write_text(yaml.safe_dump(raw))
    return load_config(p)


def test_kite_is_off_by_default(tmp_path):
    with pytest.raises(KiteTermsNotAcknowledged):
        build_feed(kite_desk(tmp_path))
    with pytest.raises(KiteTermsNotAcknowledged):
        build_feed(kite_desk(tmp_path, ack=False))


def test_kite_constructor_refuses_without_acknowledgement():
    with pytest.raises(KiteTermsNotAcknowledged):
        KiteMarketData()


def test_kite_paces_quotes(tmp_path):
    slept: list[float] = []

    class FakeKite:
        def ltp(self, keys):
            return {k: {"last_price": 100.0} for k in keys}

    k = KiteMarketData(acknowledge_terms=True, client=FakeKite(), sleep=slept.append)
    k._quote_pace._clock = lambda: 0.0
    k.get_last_price("NSE:INFY")
    k.get_last_price("NSE:INFY")
    assert slept, "a second quote inside one second must wait"
