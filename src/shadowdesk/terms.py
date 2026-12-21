"""Venue terms: acknowledgement, venues to avoid, and residency limits.

From docs/venue-terms.md, section 18:

* A venue whose terms verdict is "needs acknowledgement" is **off** until you
  record that you read its terms, in the desk config::

      terms:
        okx: {url: "https://www.okx.com/help/terms-of-service", read_on: 2026-12-20}

  The record (venue, URL, date) goes into the journal with every session.
  Kite keeps its older switch, ``kite.acknowledge_terms: true``, as well.
* IG, Fyers and kabu STATION get no adapter: their terms appear to bar this
  kind of software.
* Crypto venues that restrict your country of residence (``desk.country``)
  are refused.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any


@dataclass(frozen=True)
class VenueTerms:
    venue: str
    verdict: str  # "fine" | "needs acknowledgement" | "avoid"
    terms_url: str
    note: str = ""


TERMS: dict[str, VenueTerms] = {
    "kite": VenueTerms(
        "kite",
        "needs acknowledgement",
        "https://kite.trade/disclaimer",
        "Paid subscription; read docs/regulatory.md first.",
    ),
    "ibkr": VenueTerms(
        "ibkr",
        "fine",
        "https://www.interactivebrokers.com/en/trading/ib-api.php",
        "Keep the Read-Only API setting on.",
    ),
    "alpaca": VenueTerms("alpaca", "fine", "https://alpaca.markets/disclosures"),
    "ccxt:deribit": VenueTerms(
        "ccxt:deribit",
        "fine",
        "https://www.deribit.com/kb/terms-of-service",
        "Outside its restricted countries only.",
    ),
    "ccxt:okx": VenueTerms(
        "ccxt:okx",
        "needs acknowledgement",
        "https://www.okx.com/help/terms-of-service",
        "Personal use; ties AI-agent use to your AI provider's terms.",
    ),
    "ccxt:bybit": VenueTerms(
        "ccxt:bybit",
        "needs acknowledgement",
        "https://www.bybit.com/en/terms-service/",
        "API data terms not verified.",
    ),
}

AVOID: dict[str, str] = {
    "ig": "IG's API terms require software 'developed by you and not a third party'.",
    "fyers": "Fyers' terms bar using exchange data for paper or virtual trading.",
    "kabu": "kabu STATION prohibits programs 'created by third parties', paid or free.",
}

#: ISO country codes each venue's own terms restrict (refuse) or flag (warn).
RESIDENCY: dict[str, dict[str, dict[str, str]]] = {
    "deribit": {
        "refuse": {"US": "restricted", "CA": "restricted", "JP": "restricted"},
        "warn": {"GB": "Deribit does not accept UK retail clients"},
    },
    "okx": {
        "refuse": {
            "IN": "restricted location",
            "CA": "restricted",
            "JP": "restricted",
            "HK": "restricted",
            "US": "restricted (OKX US is a separate venue)",
        },
        "warn": {"GB": "OKX restricts derivatives for UK users"},
    },
    "bybit": {
        "refuse": {"US": "excluded", "CA": "excluded", "HK": "excluded", "SG": "excluded"},
        "warn": {"GB": "some Bybit entities exclude UK users"},
    },
}


class TermsNotAcknowledged(PermissionError):
    pass


class ResidencyRestricted(PermissionError):
    pass


def venue_key(source: str, data: dict[str, Any]) -> str:
    if source == "ccxt":
        return f"ccxt:{str(data.get('exchange', '')).lower()}"
    return source


def acknowledgement(raw: dict[str, Any], key: str) -> dict[str, Any] | None:
    """The user's recorded acknowledgement for a venue, if any."""
    terms = raw.get("terms") or {}
    short = key.split(":", 1)[-1]
    rec = terms.get(key) or terms.get(short)
    if isinstance(rec, dict) and rec.get("url") and rec.get("read_on"):
        read_on = rec["read_on"]
        return {
            "venue": key,
            "url": str(rec["url"]),
            "read_on": read_on.isoformat() if isinstance(read_on, date) else str(read_on),
        }
    if key == "kite":
        kite = raw.get("kite") or {}
        if isinstance(kite, dict) and kite.get("acknowledge_terms") is True:
            return {
                "venue": "kite",
                "url": TERMS["kite"].terms_url,
                "read_on": str(kite.get("read_on", "not recorded")),
            }
    return None


def check_terms(raw: dict[str, Any], key: str, *, flag: bool = False) -> dict[str, Any] | None:
    """Raise unless a venue that needs acknowledgement has one. Returns the record."""
    short = key.split(":", 1)[-1]
    if short in AVOID:
        raise TermsNotAcknowledged(f"{short}: not supported. {AVOID[short]}")
    t = TERMS.get(key)
    rec = acknowledgement(raw, key)
    if flag and rec is None:
        rec = {"venue": key, "url": t.terms_url if t else "", "read_on": "command-line flag"}
    if t is not None and t.verdict == "needs acknowledgement" and rec is None:
        raise TermsNotAcknowledged(
            f"{key} is off until you record that you read its terms: add to the desk config\n"
            f'  terms:\n    {short}: {{url: "{t.terms_url}", read_on: YYYY-MM-DD}}\n'
            "See docs/venue-terms.md."
        )
    return rec


def check_residency(exchange_id: str, country: str | None) -> list[str]:
    """Raise if the venue restricts ``country``; return warnings otherwise."""
    rules = RESIDENCY.get(exchange_id.lower())
    if not rules:
        return []
    if not country:
        return [
            f"{exchange_id}: set desk.country so shadowdesk can check {exchange_id}'s "
            "residency restrictions"
        ]
    c = country.upper()
    if c in rules["refuse"]:
        raise ResidencyRestricted(
            f"{exchange_id} {rules['refuse'][c]} for residents of {c} under its own terms; "
            "shadowdesk will not use it for you (docs/venue-terms.md)"
        )
    return [rules["warn"][c]] if c in rules["warn"] else []
