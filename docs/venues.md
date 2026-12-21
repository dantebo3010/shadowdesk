# Venues

A **venue** is where prices come from (a data adapter) and, in paper mode,
where orders go (an execution adapter). Data adapters are read-only: shadowdesk
refuses to load one with any method that places, changes or cancels orders.
`shadowdesk venues` lists what is installed.

## Built

| Venue | Id | Data | Paper | Terms | Extra |
|---|---|---|---|---|---|
| Local CSV | `csv` | Bars | | | |
| Local Parquet | `parquet` | Bars | | | `parquet` |
| Crypto exchanges via ccxt | `ccxt` | Bars, quotes, holdings | Binance, Bybit and Deribit testnets; OKX demo | OKX and Bybit need acknowledgement; Deribit residency check | `crypto` |
| Zerodha Kite Connect | `kite` | Bars, quotes, holdings, positions | None (no Indian paper venue) | **Off by default**: needs `kite.acknowledge_terms: true` or `--i-have-checked-kite-terms` | `kite` |
| Interactive Brokers | `ibkr` | Bars, quotes, positions, account | IB paper accounts (`DU...`) on port 7497 or 4002 | Keep "Read-Only API" on for data | `ibkr` |
| Alpaca | `alpaca` | Bars, quotes, positions, account | Alpaca paper | Fine for personal use | |

**ccxt exchanges.** Tested (with ccxt's own exchange classes and fake
responses, not live calls in CI): binance, coinbase, kraken, okx, bybit. Other
ccxt exchanges may work but are untested. shadowdesk sets `enableRateLimit`,
stretches ccxt's rate limit to stay at 80% of it, never changes the
User-Agent, and stops without retrying on HTTP 429 or 418, Deribit error
10028 and a Bybit 403 (pause at least 10 minutes).

**Kite pacing.** Quotes at most 1 per second, historical data at most 3 per
second. Kite is a paid service under your own key. Read
[regulatory.md](regulatory.md) before turning it on.

**IBKR.** Data uses `ib_async` against your own TWS or IB Gateway. Keep the
"Read-Only API" setting on. `shadowdesk doctor --connect` warns if the API can
read order data, a sign it is off. The IB API cannot report the setting
directly, so this is a heuristic.

## Guards that apply to every venue

- **Terms acknowledgement.** Venues whose terms need your own check stay off
  until you record that you read them, in the desk config:

  ```yaml
  terms:
    okx: {url: "https://www.okx.com/help/terms-of-service", read_on: 2026-12-21}
  ```

  The acknowledgement (venue, URL, date) goes into the journal's `session` record.
- **Country of residence.** `shadowdesk init --country IN` sets `desk.country`;
  `doctor` reminds you while it is unset. Deribit is refused for US, Canada and
  Japan residents; OKX for India, Canada, Japan, Hong Kong and the US; Bybit
  for the US, Canada, Hong Kong and Singapore. UK residents get warnings.
- **Read-only keys.** Where the venue reports key scope, `doctor --connect`
  checks it: Deribit keys must not have `read_write` scope, Bybit keys must
  show `readOnly` = 1, OKX keys must have Read permission only. Paper uses
  separate testnet keys. shadowdesk never stores passwords or one-time codes.
- **Symbol cap.** At most 50 symbols per desk (lower where a venue says so): no
  market-wide sweeps.
- **Data stays with its venue.** Shadow records name the data venue. Where a
  venue's terms tie its data to orders on that venue, the gate rejects a
  proposal bound for another venue (`DATA_VENUE_MISMATCH`).
- **No real-feed data in the repository.** Fixtures, tests and docs use
  synthetic data only.
- **Retention.** Keep journals at least 5 years. shadowdesk never deletes them.
- **Non-professional status is your own answer.** shadowdesk never fills in a
  market-data questionnaire.

## Calendars and currencies

Each venue has trading hours (time zone, days, windows) used by the gate's
`OUTSIDE_TRADING_HOURS` check. Exchange holiday calendars are not built yet.

Prices stay in each symbol's currency. Reports convert to the desk's base
currency with a static, dated FX table (`data/fx_static.yaml`, illustrative
rates). The rates used are recorded on every `mark` and `fill`.

## Planned

Contributions welcome. Each needs a read of the venue's terms first (see
[venue-terms.md](venue-terms.md)).

| Venue | Id | API | Library |
|---|---|---|---|
| Charles Schwab | `schwab` | Trader API (REST, OAuth; weekly re-login) | schwab-py |
| Tradier | `tradier` | REST; HTTP 400 "Quota Violation" must count as a rate limit | plain HTTP |
| OANDA | `oanda` | v20 REST | v20 or oandapyV20 |
| Saxo Bank | `saxo` | OpenAPI REST (no market data in SIM) | plain HTTP |
| Tastytrade | `tastytrade` | REST and streamer; watchlist only | tastytrade SDK |
| Futu / moomoo | `futu` | OpenD local gateway; never call the trade unlock | futu-api |
| Tiger Brokers | `tiger` | Open API | tigeropen |
| Deribit (native) | `deribit` | JSON-RPC over WebSocket; options chains | plain HTTP / WebSocket (also in ccxt) |
| Bitstamp | `bitstamp` | REST | ccxt |
| Upstox | `upstox` | REST v2 | upstox-python-sdk |
| Dhan | `dhan` | DhanHQ REST (paid data API) | dhanhq |
| Angel One SmartAPI | `angelone` | REST; password and TOTP asked each session, never stored | smartapi-python |
| ICICI Direct Breeze | `icici-breeze` | REST; daily session key, 5,000 calls a day | breeze-connect |
| Massive (formerly Polygon.io) | `polygon` | REST and WebSocket | massive / polygon-api-client |
| Databento | `databento` | Historical and live API; subscriber questionnaire | databento |

## Avoid

No adapter, because the venue's terms appear to bar shadowdesk's use:

| Venue | Reason |
|---|---|
| IG | IG's API terms require software "developed by you and not a third party". |
| Fyers | Fyers' terms bar using exchange data for paper or virtual trading. |
| kabu STATION (Japan) | kabu STATION prohibits programs "created by third parties", paid or free. |

`shadowdesk` refuses these ids with the reason.

## Not built yet from the terms review

- IBKR historical pacing that counts BID_ASK requests twice.
- Exchange holiday calendars.
- Live FX sources.

## Writing an adapter

Start from [`templates/venue/`](../templates/venue/). An adapter is a class with
`capabilities` (a `VenueCapabilities`), `from_config(ctx)`, `get_bars`,
`get_last_price` and optionally `get_holdings`, shipped in its own package and
registered under the `shadowdesk.venues` entry point:

```toml
[project.entry-points."shadowdesk.venues"]
myvenue = "my_package:MyVenueMarketData"
```

shadowdesk checks it at load time and refuses it if it has an order method.
Paper or live execution is a separate `Execution` class and needs a
maintainer's review; open an issue first.

**Not investment advice. Trading can lose money. shadowdesk is software you run yourself; it is not a fund, adviser or broker. You are responsible for your venue's terms and the rules where you live.**
