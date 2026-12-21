# Data sources

Set in each strategy's `data:` section of the desk config. Keys come from the
environment or a git-ignored `.shadowdesk.secrets` file (one `NAME=value` per
line; path overridable with `SHADOWDESK_SECRETS_FILE`). Keys are redacted from
logs and the journal; a test proves it.

## Local CSV and Parquet

```yaml
data:
  source: csv            # or parquet (needs the parquet extra)
  path: data/synthetic_crypto_daily.csv
```

Long format, one row per bar:

```
timestamp,symbol,open,high,low,close,volume,source
2024-01-01T00:00:00Z,BTC/USDT,42000.0,42111.58,41401.43,41728.67,1057.99,synthetic
```

`timestamp` is the bar's open time in UTC. If `source` is `synthetic`, every
report says so. `shadowdesk sample-data {crypto,nse,us,india}` writes synthetic
files.

## Crypto exchanges (ccxt)

```yaml
data:
  source: ccxt
  exchange: binance
  offline_path: data/synthetic_crypto_daily.csv   # used by --offline
```

Public market data needs no keys. Optional read-only keys:
`SHADOWDESK_CCXT_<EXCHANGE>_API_KEY` and `_API_SECRET`, plus `_PASSWORD` for
exchanges such as OKX that issue an API passphrase (never your account
password). Paper uses separate
`SHADOWDESK_CCXT_<EXCHANGE>_TESTNET_*` keys. See [venues.md](venues.md) for
tested exchanges, pacing and stop rules.

## Zerodha Kite Connect

Off by default. Read [regulatory.md](regulatory.md) and Kite's current terms
first, then:

```yaml
kite:
  acknowledge_terms: true
data:
  source: kite
```

Keys: `SHADOWDESK_KITE_API_KEY` and `SHADOWDESK_KITE_ACCESS_TOKEN` (your own
paid subscription). Symbols use Kite's `EXCHANGE:TRADINGSYMBOL` form, for
example `NSE:INFY`. Kite keys are not read-only at Zerodha's end, so keep them
out of any file you share. Quotes are paced to 1 per second and historical
data to 3 per second.

The NSE example (`examples/nse-equity/`) runs offline on synthetic data.

## Interactive Brokers

```yaml
data:
  source: ibkr
  port: 7497          # TWS paper; IB Gateway paper is 4002
  contracts:
    AAPL: {secType: STK, symbol: AAPL, exchange: SMART, currency: USD}
```

Needs your own TWS or IB Gateway running, the `ibkr` extra, and your own
market-data subscriptions. Keep "Read-Only API" on.

## Alpaca

```yaml
data:
  source: alpaca
  feed: iex
```

Keys: `SHADOWDESK_ALPACA_API_KEY` and `_API_SECRET` for data;
`SHADOWDESK_ALPACA_PAPER_API_KEY` and `_API_SECRET` for paper. Requests are
paced under Alpaca's 200 a minute.

**Not investment advice. Trading can lose money. shadowdesk is software you run yourself; it is not a fund, adviser or broker. You are responsible for your venue's terms and the rules where you live.**
