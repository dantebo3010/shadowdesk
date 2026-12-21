# Modes

A strategy moves up one step at a time. Each step adds one kind of risk.

```mermaid
flowchart LR
    S["sim<br/>past data"] --> H["shadow<br/>live prices, no orders"]
    H --> P["paper<br/>test accounts only"]
    P -.-> L["live<br/>v0.2"]
    classDef off fill:#fbfaf7,stroke:#9c8340,color:#14324f,stroke-dasharray: 4 3
    class L off
```

| Mode | Data | Orders | Command | Guarantee |
|---|---|---|---|---|
| sim | Files (CSV or Parquet), or cached bars | Simulated fills | `shadowdesk sim CONFIG` | Deterministic: the same data and config give the same journal, fill for fill |
| shadow | Live prices from the data venue, or recorded bars with `--offline` | None: the gate's decision is recorded | `shadowdesk shadow CONFIG` | No order path: the data adapters have no order methods and shadow builds no execution |
| paper | Live prices | Sent to a test account | `shadowdesk paper CONFIG` | Test accounts only: a host and account guard refuses anything else |
| live | Live prices | Real orders | `shadowdesk live` | Not in v0.1. The command stops with "live mode lands in v0.2; see docs/automation.md" |

## sim

The simulator walks bars in time order. At each bar the strategy (or your agent,
through the same interface) proposes orders, the gate decides, and accepted
orders fill at the next bar's open, plus slippage and fees from `costs:`. Limit
orders fill only if the next bar trades through the limit (otherwise
`LIMIT_NOT_REACHED`). Options use their own simulator; see [options.md](options.md).

Running sim twice gives the same journal head. A rerun moves the previous run to
`<run>.superseded-N` rather than deleting it.

## shadow

Shadow reads current prices from the data venue, asks the agent for proposals,
runs the gate and records what would have happened, marking a shadow book to
market. `--offline` steps through the local file named in `data.offline_path`, so you
can rehearse a session with no network. The journal's `session` record names
the data venue and whether its terms were acknowledged.

## paper

Paper sends accepted orders to a test account through an `Execution` adapter:

| Venue | Guard |
|---|---|
| Alpaca | Paper host only (`paper-api.alpaca.markets`); the live host is refused |
| Interactive Brokers | Paper account ids (`DU...`) only, on the paper ports 7497 or 4002 |
| Binance, Bybit, Deribit | ccxt sandbox mode; testnet hosts only |
| OKX | Demo trading: the `x-simulated-trading: 1` header is required on every request |

Paper also needs a reviewed strategy card promoted to `paper`
(`shadowdesk review`, then `shadowdesk promote`). Orders go through the order
manager (see [automation.md](automation.md)), which reconciles with the venue
each cycle and halts on any mismatch.

There is no Indian paper venue and no options paper trading in v0.1.

## live

See [automation.md](automation.md) for what live mode will need.

**Not investment advice. Trading can lose money. shadowdesk is software you run yourself; it is not a fund, adviser or broker. You are responsible for your venue's terms and the rules where you live.**
