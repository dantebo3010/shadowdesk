"""``shadowdesk init``: write a ready-to-run desk with safe, commented defaults.

Layout::

    desk/config.yaml        shared settings and three strategies
    desk/mandate.yaml       the default mandate: risk limits every order must pass
    desk/team.yaml          single-user (solo) mode
    desk/data/              SYNTHETIC data pack (not real prices), FX and events
    desk/knowledge/         strategy cards and the mandate's knowledge item

Nothing here reaches a broker. Paper and live need explicit config.
"""

from __future__ import annotations

import hashlib
from datetime import date
from pathlib import Path

from shadowdesk.data.synthetic import write_sample

CONFIG_YAML = """\
# shadowdesk desk config, written by `shadowdesk init`.
# Every default here is the safe one. Read docs/risk-config.md before changing any.
#
# This file holds settings shared by all strategies, then one entry per
# strategy under `strategies:`. Commands take `--strategy NAME`; `sim` runs
# them all when you leave it out.

desk:
  name: starter
  # All money figures in reports and limits are in this currency.
  base_currency: USD
  # A small paper book. The sim starts every strategy with this much cash.
  starting_cash: 10000
  timeframe: 1d
  # Your country of residence (ISO code). Unset until you say: `shadowdesk doctor`
  # reminds you. Crypto venues that restrict your country are refused.
  country: null

# The mandate holds every risk limit (and the symbol allowlist). It is its own
# file so a change to it can be reviewed and approved on its own.
risk: mandate.yaml

# Single-user mode. Add people and roles to switch on segregation of duties.
team: team.yaml

# FX for reporting in the base currency. A fixed, dated table: offline and
# reproducible. The rates are illustrative, not market data.
fx:
  path: data/fx_static.yaml

# A local calendar of scheduled events. New exposure is blocked a few hours
# before a high-impact event and cut in size a day before. The dates in the
# sample file are illustrative.
events:
  calendar: data/events.yaml
  block_hours: 6
  reduce_hours: 24
  reduce_factor: 0.5

knowledge:
  dir: knowledge
  mandate: mandate-default

costs:
  # 10 basis points fee and 5 slippage on stock and crypto fills: on the
  # cautious side of what retail venues charge, so results are not flattered.
  fee_bps: 10
  slippage_bps: 5

# Kite Connect (Zerodha) stays off unless you have read its terms and set this
# to true yourself. See docs/regulatory.md.
kite:
  acknowledge_terms: false

# Which strategy shadow, paper and mcp use when you give no --strategy.
default_strategy: crypto-momentum

strategies:
  crypto-momentum:
    desk: {bars_per_year: 365}
    symbols:
      BTC/USDT: {venue: crypto, qty_step: 0.0001, currency: USDT}
      ETH/USDT: {venue: crypto, qty_step: 0.001, currency: USDT}
    data:
      # Synthetic daily bars. For shadow on real public data switch to
      #   source: ccxt, exchange: binance   (and keep offline_path for --offline)
      source: csv
      path: data/synthetic_crypto_daily.csv
      offline_path: data/synthetic_crypto_daily.csv
    strategy:
      kind: momentum
      # Hold a coin while its 20-day return is positive.
      lookback: 20
      # At most 20% of equity per coin, well inside the mandate's position cap.
      max_weight: 0.2
      # Ignore drifts smaller than 5% of equity, to keep turnover down.
      rebalance_band: 0.05
    knowledge: {strategy_card: strategy-crypto-momentum}

  equity-trend:
    desk: {bars_per_year: 252}
    symbols:
      SPY: {venue: us, qty_step: 1, currency: USD}
    data:
      source: csv
      path: data/synthetic_us_daily.csv
      offline_path: data/synthetic_us_daily.csv
    strategy:
      kind: momentum
      # Hold the index fund while its 50-day return is positive.
      lookback: 50
      max_weight: 0.2
      rebalance_band: 0.05
      # Limit orders a little through the last price, never market orders.
      order_type: limit
      limit_offset_bps: 25
    knowledge: {strategy_card: strategy-equity-trend}

  nifty-put-spread:
    desk: {bars_per_year: 252}
    symbols:
      NIFTY: {venue: nse, qty_step: 1, currency: INR}
    data:
      source: csv
      path: data/synthetic_india_daily.csv
      offline_path: data/synthetic_india_daily.csv
    strategy:
      kind: options
      underlying: NIFTY
      # A put credit spread: sell a put about 20 delta, buy one 100 points
      # lower. The most it can lose is the width less the credit: defined risk.
      template: bull_put
      params: {short_delta: 0.2, width: 100, contracts: 1, min_dte: 14, max_dte: 45}
      # Open at most one spread a week, and only with none open.
      entry_every_days: 7
      # Close at half the credit, at twice the credit lost, or 2 days before expiry.
      take_profit: 0.5
      stop_loss: 2.0
      exit_days_to_expiry: 2
      # Fills at mid, a quarter of the bid/ask spread against you, plus a fee.
      slippage_spread_fraction: 0.25
      fee_per_contract: 20        # INR per contract, illustrative
      chain:
        # A synthetic chain: generated, not observed.
        strike_step: 50
        # Units of the index per contract. Exchange lot sizes change: check
        # the current NSE lot size before using this for anything real.
        multiplier: 75
        style: european
        settlement: cash
        currency: INR
        model: black_scholes
        atm_vol: 0.14
        skew: -0.25
        curvature: 0.6
        rate: 0.065
        expiry_weekday: 1           # check the exchange's current expiry day
        tick: 0.05
    knowledge: {strategy_card: strategy-nifty-put-spread}
"""

MANDATE_YAML = """\
# The default mandate, written by `shadowdesk init`.
#
# A mandate is the set of limits every order must pass. The risk gate is fixed
# code: an agent can propose anything, and the gate decides. Each rejection
# carries a reason code (see docs/risk-config.md).
#
# Changing this file changes its SHA-256, which every journal entry records.
# On a team desk the change must be approved by someone other than its author
# (`shadowdesk review`), and v0.2 will refuse live mode on an unapproved mandate.

id: mandate-default
title: Starter mandate (small, defined-risk)
version: 1

risk:
  # Only these symbols. Everything else is rejected (SYMBOL_NOT_ALLOWED).
  symbol_allowlist: [BTC/USDT, ETH/USDT, SPY, NIFTY]

  # Small notional: no single order over 1,000 USD, no position over 2,500,
  # and no more than 6,000 deployed in total, on a 10,000 book.
  max_order_notional: 1000
  max_position_notional: {default: 2500}
  max_gross_exposure: 6000
  max_net_exposure: 6000
  # Orders worth less than this are not worth their fees.
  min_order_notional: 20

  # No borrowing and no short selling: the most you can lose on a stock or
  # coin position is what you paid.
  max_leverage: 1.0
  allow_short: false

  # Stop for the day after a 2% loss; stop for good (until a person resets
  # it) after a 10% fall from the peak. Orders that only reduce still pass.
  daily_loss_limit: 0.02
  max_drawdown: 0.10

  # Orders per second. 2 is the default; code caps any config at 5.
  max_orders_per_second: 2

  # NSE and BSE: limit orders only (always; config cannot remove these).
  limit_only_venues: [nse, bse]

  trading_hours:
    crypto: always
    us: {timezone: America/New_York, days: [mon, tue, wed, thu, fri], windows: [["09:30", "16:00"]]}
    nse: {timezone: Asia/Kolkata, days: [mon, tue, wed, thu, fri], windows: [["09:15", "15:30"]]}

options_risk:
  # Defined risk only: a short option must be covered by a long option of the
  # same expiry, by stock (covered call) or by cash at the strike (cash-secured
  # put). Naked short options are rejected (NAKED_SHORT_OPTION).
  defined_risk_only: true
  # The worst case of one structure at expiry, premium and fees included.
  max_loss_per_structure: 150
  # Premium paid for long options across the book.
  max_premium_at_risk: 200
  # Book delta as base-currency notional, and vega per volatility point.
  max_portfolio_delta: 3000
  max_portfolio_vega: 50
  # No new positions within a week of expiry, and none on expiry day.
  min_days_to_expiry: 7
  no_new_positions_on_expiry_day: true
  # Skip options whose spread is over 25% of mid or with open interest under 100.
  max_spread_pct: 0.25
  min_open_interest: 100
  # The options approval level your broker gave you: 1 covered calls and
  # cash-secured puts, 2 adds buying calls and puts, 3 adds spreads. The gate
  # never allows more than this. Set it to your real level.
  broker_options_level: 3
  # Size by contract value (strike x lot), not lot count. One NIFTY lot is
  # worth roughly 15-20 lakh rupees, about 20,000 USD.
  max_contract_value: 25000
"""

TEAM_YAML = """\
# Single-user mode: you hold every role. Self-approval of a review or a
# promotion then needs an explicit --solo, which the journal records.
#
# For a team, replace this with people and roles, for example:
#   people:
#     alice: [researcher]
#     bob: [risk, approver]
# Then whoever proposes a promotion or a mandate change cannot approve it.
mode: solo
"""

FX_YAML = """\
# Illustrative FX rates for offline reports. NOT market data.
source: illustrative static table (shadowdesk init)
rates:
  USDINR: 83.0
series:
  USDINR:
    2024-01-01: 83.2
    2024-07-01: 83.5
"""

EVENTS_YAML = """\
# Illustrative scheduled events. The dates and names are examples, not a real
# calendar. eventindex will be able to feed this later (docs/integrations.md).
source: illustrative calendar (shadowdesk init)
events:
  - {id: ev-us-rates-1, name: "US rate decision (illustrative)", at: "2024-03-20T18:00:00Z", impact: high, affects: [SPY, BTC/USDT, ETH/USDT]}
  - {id: ev-in-rates-1, name: "India rate decision (illustrative)", at: "2024-04-05T04:30:00Z", impact: high, affects: [NIFTY]}
  - {id: ev-us-rates-2, name: "US rate decision (illustrative)", at: "2024-09-18T18:00:00Z", impact: high, affects: [SPY, BTC/USDT, ETH/USDT]}
"""


def _card(cid: str, title: str, created: str, body: str, links: list[str]) -> str:
    return (
        f"---\nid: {cid}\nkind: strategy-card\ntitle: {title}\nstatus: draft\n"
        f"author: human:solo\ncreated: {created}\nstage: shadow\n"
        f"links: [{', '.join(links)}]\n---\n{body}"
    )


CARDS = {
    "strategy-crypto-momentum": (
        "Crypto momentum (BTC, ETH)",
        """
## Idea
Hold a coin while its 20-day return is positive; hold cash otherwise.

## Rules
- Target 20% of equity per coin when the 20-day return is above zero, else 0.
- Rebalance only when the position is more than 5% of equity off target.
- Orders are sized to the mandate's per-order limit and step toward the target.

## What would make us stop
- A drawdown kill switch (10% from peak) or two weeks of losses beyond the
  daily limit.
- Evidence that the rule only worked on the synthetic sample.

## Status
Draft. Runs in sim and shadow. Needs a review before paper.
""",
    ),
    "strategy-equity-trend": (
        "Equity index trend (SPY)",
        """
## Idea
Hold the index fund while its 50-day return is positive.

## Rules
- Target 20% of equity when the 50-day return is above zero, else 0.
- Limit orders 25 bp through the last price, during US market hours only.

## Status
Draft. Runs in sim and shadow. Needs a review before paper.
""",
    ),
    "strategy-nifty-put-spread": (
        "NIFTY put credit spread (defined risk)",
        """
## Idea
Sell a weekly-ish put spread on the index: sell a put near 20 delta and buy one
100 points lower, 14 to 45 days out. Collect the credit; the long put caps the
loss.

## Rules
- At most one spread open; a new one at most once a week.
- Close at 50% of the credit captured, at a loss of twice the credit, or two
  days before expiry.
- The options gate must pass: defined risk, max loss per structure, greeks
  limits, days to expiry and liquidity (see docs/options.md).

## Risks in plain words
A sharp fall through both strikes loses the full width less the credit. The
chain in the sim is synthetic, so fills and volatility are modelled, not seen.

## Status
Draft. Sim only in v0.1 (options shadow and paper are planned).
""",
    ),
}


def mandate_item(sha: str, created: str) -> str:
    return (
        "---\nid: mandate-default\nkind: mandate\ntitle: Starter mandate (small, defined-risk)\n"
        f"status: draft\nauthor: human:solo\ncreated: {created}\n"
        f"artefact: {{type: file, path: ../mandate.yaml, sha256: {sha}}}\n---\n"
        "The default mandate written by `shadowdesk init`. Its limits live in\n"
        "`desk/mandate.yaml`; this item pins the file's SHA-256 so every decision\n"
        "that cites it can be checked later (`shadowdesk verify`).\n"
    )


def init_desk(
    target: Path, *, force: bool = False, today: date | None = None, country: str | None = None
) -> list[Path]:
    """Write a starter desk under ``target/desk``. Refuses to overwrite unless ``force``."""
    desk = target / "desk"
    if desk.exists() and any(desk.iterdir()) and not force:
        raise FileExistsError(f"{desk} already exists; pass --force to overwrite the starter files")
    created = (today or date.today()).isoformat()
    files: dict[str, str] = {
        "config.yaml": CONFIG_YAML.replace(
            "  country: null", f"  country: {country.upper()}" if country else "  country: null"
        ),
        "mandate.yaml": MANDATE_YAML,
        "team.yaml": TEAM_YAML,
        "data/fx_static.yaml": FX_YAML,
        "data/events.yaml": EVENTS_YAML,
    }
    out = []
    for rel, text in files.items():
        p = desk / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        out.append(p)
    for kind in ("crypto", "us", "india"):
        out.append(write_sample(kind, desk / "data" / f"synthetic_{kind}_daily.csv"))
    sha = hashlib.sha256((desk / "mandate.yaml").read_bytes()).hexdigest()
    kdir = desk / "knowledge"
    kdir.mkdir(parents=True, exist_ok=True)
    (kdir / "mandate-default.md").write_text(mandate_item(sha, created), encoding="utf-8")
    out.append(kdir / "mandate-default.md")
    for cid, (title, body) in CARDS.items():
        p = kdir / f"{cid}.md"
        p.write_text(_card(cid, title, created, body, ["mandate-default"]), encoding="utf-8")
        out.append(p)
    (desk / "README.md").write_text(
        "# Your desk\n\nWritten by `shadowdesk init`. The data under `data/` is SYNTHETIC.\n\n"
        "- `shadowdesk sim desk/config.yaml` runs all three strategies.\n"
        "- `shadowdesk shadow desk/config.yaml --offline --cycles 5` rehearses shadow mode.\n"
        "- `shadowdesk doctor desk/config.yaml` lists what each next step needs.\n\n"
        "Not investment advice. Trading can lose money.\n",
        encoding="utf-8",
    )
    out.append(desk / "README.md")
    return out
