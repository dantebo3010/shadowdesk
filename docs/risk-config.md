# Risk limits

The mandate holds every limit. `shadowdesk init` writes `desk/mandate.yaml`
with small, commented defaults; the desk config points to it with
`risk: mandate.yaml`. Every journal record of a run carries the mandate's
SHA-256, so a changed mandate is visible.

The gate is fixed code. An agent can propose anything; the gate checks each
order in a fixed order and returns the first failing reason code. Orders that
only reduce a position pass the loss and drawdown checks.

## Stock and crypto limits (`risk:`)

| Key | Default in `init` | Meaning |
|---|---|---|
| `symbol_allowlist` | `[BTC/USDT, ETH/USDT, SPY, NIFTY]` | Only these symbols. Empty means no allowlist |
| `max_order_notional` | 1000 | Largest single order, in the base currency |
| `max_position_notional` | `{default: 2500}` | Largest position per symbol; per-symbol keys override `default` |
| `max_gross_exposure` | 6000 | Sum of absolute position values, in currency (not a fraction) |
| `max_net_exposure` | 6000 | Long minus short value, in currency |
| `min_order_notional` | 20 | Smaller orders are dropped |
| `max_leverage` | 1.0 | Gross exposure over equity |
| `allow_short` | false | Shorting off |
| `daily_loss_limit` | 0.02 | Fraction of the day's starting equity |
| `max_drawdown` | 0.10 | Fraction from the peak. Trips a kill switch that stays on until a person runs `shadowdesk reset-kill-switch` |
| `max_orders_per_second` | 2 | Default 2. Code caps any value at 5 |
| `limit_only_venues` | `[nse, bse]` | Market orders rejected. NSE and BSE are always limit-only, whatever the config says |
| `trading_hours` | per venue | Time zone, days and windows; `always` for crypto |

## Options limits (`options_risk:`)

See [options.md](options.md) for how each is measured.

| Key | Default in `init` |
|---|---|
| `defined_risk_only` | true |
| `max_loss_per_structure` | 150 |
| `max_premium_at_risk` | 200 |
| `max_portfolio_delta` | 3000 |
| `max_portfolio_vega` | 50 |
| `min_days_to_expiry` | 7 |
| `no_new_positions_on_expiry_day` | true |
| `max_spread_pct` | 0.25 |
| `min_open_interest` | 100 |
| `broker_options_level` | 3 |
| `max_contract_value` | 25000 |

## Event risk (`events:`)

A local YAML calendar (`data/events.yaml`). New exposure is blocked within
`block_hours` of a high-impact event that affects the symbol, and orders are cut
by `reduce_factor` within `reduce_hours`. The sample dates are illustrative.

## Reason codes

| Code | Meaning |
|---|---|
| `OK` | Within every limit. |
| `INVALID_ORDER` | The order has no usable quantity or price. |
| `LIMIT_ORDERS_ONLY` | This venue takes limit orders only from algos; market orders are rejected. |
| `LIMIT_NOT_REACHED` | The limit price was not reached, so the order did not fill. |
| `SYMBOL_NOT_ALLOWED` | The symbol is not on the allowlist. |
| `OUTSIDE_TRADING_HOURS` | The venue's trading window is closed. |
| `KILL_SWITCH_DRAWDOWN` | The drawdown kill switch has tripped; only reducing orders pass. |
| `DAILY_LOSS_LIMIT` | Today's loss is over the daily limit; only reducing orders pass. |
| `ORDER_RATE_LIMIT` | Too many orders in one second. |
| `SHORTING_DISABLED` | Shorting is disabled; the order would leave a short position. |
| `ORDER_NOTIONAL_LIMIT` | The order's value is over the per-order limit. |
| `POSITION_LIMIT` | The position after this order would be over its limit. |
| `GROSS_EXPOSURE_LIMIT` | Gross exposure after this order would be over its limit. |
| `NET_EXPOSURE_LIMIT` | Net exposure after this order would be over its limit. |
| `LEVERAGE_LIMIT` | Leverage after this order would be over its limit. |
| `EVENT_RISK_BLOCK` | A scheduled high-impact event is too close; new exposure is blocked. |
| `EVENT_RISK_REDUCED` | A scheduled high-impact event is near; the order was cut. |
| `HUMAN_SIGNOFF_REQUIRED` | The order needs a person's sign-off before it could go ahead. |
| `SIGNOFF_DENIED` | The sign-off gate refused the order. |
| `BELOW_MIN_NOTIONAL` | The order is too small to be worth placing. |
| `NAKED_SHORT_OPTION` | A short option leg is not covered by a long option, stock or reserved cash. |
| `UNDEFINED_RISK` | The structure's loss is not bounded. |
| `MAX_LOSS_PER_STRUCTURE` | The structure's worst-case loss is over the limit. |
| `PREMIUM_AT_RISK_LIMIT` | Premium paid for options would be over the limit. |
| `PORTFOLIO_DELTA_LIMIT` | Portfolio delta after this trade would be over its limit. |
| `PORTFOLIO_VEGA_LIMIT` | Portfolio vega after this trade would be over its limit. |
| `MIN_DAYS_TO_EXPIRY` | The option expires too soon for a new position. |
| `EXPIRY_DAY` | No new option positions on expiry day. |
| `ILLIQUID_OPTION` | The option's spread is too wide or its open interest too low. |
| `NO_QUOTE` | There is no usable quote for a leg. |
| `OPTIONS_LEVEL` | The structure needs a higher broker options approval level. |
| `CONTRACT_VALUE_LIMIT` | The contracts' underlying value is over the limit. |
| `DATA_VENUE_MISMATCH` | The data venue's terms require orders to go to the same venue. |

The MCP tool `propose_orders` returns the same codes, so an agent can explain a
rejection in plain words.

**Not investment advice. Trading can lose money. shadowdesk is software you run yourself; it is not a fund, adviser or broker. You are responsible for your venue's terms and the rules where you live.**
