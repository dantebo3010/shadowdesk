import re
from pathlib import Path

import pytest

from shadowdesk.data.base import ADAPTERS, FORBIDDEN_METHOD, ReadOnlyViolation, forbidden_methods
from shadowdesk.venues import check_adapter, load_venues

SRC = Path(__file__).resolve().parent.parent / "src" / "shadowdesk"


def test_no_data_or_account_adapter_has_an_order_method():
    venues = load_venues()
    assert {"csv", "parquet", "ccxt", "kite", "ibkr", "alpaca"} <= set(venues)
    for name, cls in {**ADAPTERS, **venues}.items():
        assert forbidden_methods(cls) == [], name


def test_registry_refuses_an_adapter_with_an_order_method():
    class Bad:
        capabilities = next(iter(load_venues().values())).capabilities

        @classmethod
        def from_config(cls, ctx):
            return cls()

        def place_order(self):
            pass

    with pytest.raises(ReadOnlyViolation):
        check_adapter(Bad)


def test_forbidden_pattern_covers_order_words():
    for name in ("place_order", "createOrder", "submit", "cancel_all", "withdraw", "edit_order"):
        assert FORBIDDEN_METHOD.search(name), name


def test_only_execution_code_calls_order_methods():
    calls = re.compile(r"\.(create_order|place_order|placeOrder|submit_order|cancel_order)\(")
    offenders = [
        str(p.relative_to(SRC))
        for p in SRC.rglob("*.py")
        if "execution" not in p.parts and calls.search(p.read_text(encoding="utf-8"))
    ]
    assert offenders == []
