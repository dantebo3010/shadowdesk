# Options

v0.1 handles options in **simulation only**, on a **synthetic chain**. Options
shadow on real chains and options paper trading are planned for v0.2.

Every options run prints a risk disclosure and records its SHA-256 in the
journal's `session` record, with whether you acknowledged it
(`strategy.disclosure_acknowledged: true`). The disclosure cites SEBI's
studies (93% of individual F&O traders lost money over FY22 to FY24; 87.7% in
FY26), OCC's options disclosure document and FCA PS20/10. Results are
hypothetical.

## Contracts and structures

- `OptionContract`: underlying, expiry, strike, call or put, multiplier,
  European or American, cash or physical settlement, currency, and whether it
  is inverse (priced in coin, as on Deribit). Its symbol is
  `UNDERLYING-YYYYMMDD-STRIKE-C|P`.
- `Leg`: a contract and a signed quantity.
- `Structure`: legs plus any stock, with its payoff at expiry.

Templates (`options/strategies.py`): `covered_call`, `cash_secured_put`,
`bull_put`, `bear_call`, `bull_call`, `bear_put` (verticals), `iron_condor`,
`protective_put`. Strikes are chosen by delta or by strike, from the first
expiry between `min_dte` and `max_dte`.

## Pricing

Pure Python, no SciPy.

| Model | Use |
|---|---|
| Black-Scholes | Stock and index options on spot, with a dividend yield |
| Black-76 | Options on futures or forwards |
| Inverse Black-76 | Coin-margined options (Deribit): price in coin = USD price / forward; delta is premium-adjusted |
| Implied volatility | Bisection then Newton; raises `ImpliedVolError` when no volatility matches |
| Greeks | Delta, gamma, vega (per vol point), theta (per day), rho |

Tests check known textbook values, put-call parity (including inverse
parity) and the implied-volatility round trip.

## The synthetic chain

`ChainSpec` (under `strategy.chain`) generates a chain from the underlying's
price: strikes every `strike_step`, weekly and monthly expiries on
`expiry_weekday`, and a volatility smile
`atm_vol + skew * m + 0.1 * curvature * m^2`, where `m = ln(K/F) / sqrt(t)`.
Bid and ask widen away from the money, and open interest falls. The chain is
generated, not observed, and reports say so.

## The options gate

`options_risk:` in the mandate. Checks run in this order, each with a reason
code (see [risk-config.md](risk-config.md)):

1. every underlying on the symbol allowlist;
2. a usable quote for each leg (`NO_QUOTE`);
3. the structure within `broker_options_level` (`OPTIONS_LEVEL`): 1 covered
   calls and cash-secured puts, 2 adds long options, 3 adds spreads, 4 is naked
   selling and is never reached while `defined_risk_only` is true;
4. underlying value (strike times multiplier times contracts) within
   `max_contract_value` (`CONTRACT_VALUE_LIMIT`): size is checked by contract
   value, not lot count;
5. no new position on expiry day (`EXPIRY_DAY`) and none within
   `min_days_to_expiry` (`MIN_DAYS_TO_EXPIRY`);
6. spread within `max_spread_pct` of mid and open interest at least
   `min_open_interest` (`ILLIQUID_OPTION`);
7. no naked short leg (`NAKED_SHORT_OPTION`): a short call needs a long call or
   stock; a short put needs a long put or cash at the strike;
8. bounded loss (`UNDEFINED_RISK`);
9. worst case at expiry, premium and fees included, within
   `max_loss_per_structure` (for a vertical: width times multiplier minus credit);
10. net premium paid within `max_premium_at_risk`;
11. book delta and vega after the trade within `max_portfolio_delta` and
    `max_portfolio_vega`.

Indian contracts (venue `nse` or `bse`) use limit orders only, in the sim too:
every leg fill is recorded with `order_type: limit` and its limit price.

## The options simulator

For each day of underlying bars:

1. **Expiry.** Legs expiring today settle at the close. Cash-settled legs pay
   intrinsic value. Physically settled legs in the money are exercised or
   assigned at the strike. Inverse legs pay intrinsic divided by the price, in coin.
2. **Early assignment (American only).** A short American leg in the money
   whose time value (mid minus intrinsic) is below
   `early_assignment_time_value` (default 0.05 per unit) is assigned at the
   close. This is a simple rule, not a model of real assignment behaviour.
3. **Stock from exercise or assignment** that the structure did not hold is
   flattened at the same close, with the stock fee.
4. **Exits.** An open structure closes at `take_profit` of its credit, at
   `stop_loss` times its credit lost, or `exit_days_to_expiry` before expiry.
5. **Entry.** With nothing open, every `entry_every_days` the template builds a
   structure and the gate decides.

Fills are at mid plus `slippage_spread_fraction` of the bid/ask spread against
you, plus `fee_per_contract`. Implied volatility moves with realised
volatility (`iv_follows_realised`). The journal records `option_fill`,
`option_event` (`expired_worthless`, `cash_settled`, `exercised`, `assigned`,
`early_assignment`, `stock_flattened`, `closed`) and daily `mark` records with
the book's greeks.

## Planned

- Read-only chains from Deribit, IBKR, Alpaca and Kite NFO.
- Options paper trading on Alpaca, IB paper and Deribit test.
- Options shadow on real chains.

**Not investment advice. Trading can lose money. shadowdesk is software you run yourself; it is not a fund, adviser or broker. You are responsible for your venue's terms and the rules where you live.**
