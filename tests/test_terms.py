import pytest
import yaml

from shadowdesk.config import load_config
from shadowdesk.runtime import build_feed
from shadowdesk.terms import (
    ResidencyRestricted,
    TermsNotAcknowledged,
    check_residency,
    check_terms,
)


def test_venues_needing_acknowledgement_are_off_until_recorded():
    with pytest.raises(TermsNotAcknowledged):
        check_terms({}, "ccxt:okx")
    rec = check_terms({"terms": {"okx": {"url": "https://x", "read_on": "2026-12-20"}}}, "ccxt:okx")
    assert rec == {"venue": "ccxt:okx", "url": "https://x", "read_on": "2026-12-20"}
    assert check_terms({}, "ccxt:binance") is None


def test_avoided_venues_are_refused():
    for v in ("ig", "fyers", "kabu"):
        with pytest.raises(TermsNotAcknowledged):
            check_terms({}, v)


def test_residency_limits():
    with pytest.raises(ResidencyRestricted):
        check_residency("deribit", "US")
    with pytest.raises(ResidencyRestricted):
        check_residency("okx", "IN")
    assert check_residency("deribit", "GB")  # a warning, not a refusal
    assert check_residency("binance", "IN") == []


def test_build_feed_applies_terms_before_reading_keys(tmp_path):
    raw = {
        "desk": {"country": "IN"},
        "symbols": {"BTC/USDT": {"venue": "crypto"}},
        "data": {"source": "ccxt", "exchange": "okx"},
        "risk": {"symbol_allowlist": ["BTC/USDT"]},
    }
    p = tmp_path / "d.yaml"
    p.write_text(yaml.safe_dump(raw))
    with pytest.raises(TermsNotAcknowledged):
        build_feed(load_config(p))
    raw["terms"] = {"okx": {"url": "https://x", "read_on": "2026-12-20"}}
    p.write_text(yaml.safe_dump(raw))
    with pytest.raises(ResidencyRestricted):
        build_feed(load_config(p))


def test_symbol_cap(tmp_path):
    syms = {f"S{i}": {"venue": "us"} for i in range(60)}
    raw = {"symbols": syms, "data": {"source": "alpaca"}, "risk": {"symbol_allowlist": list(syms)}}
    p = tmp_path / "d.yaml"
    p.write_text(yaml.safe_dump(raw))
    with pytest.raises(ValueError, match="at most"):
        build_feed(load_config(p))
