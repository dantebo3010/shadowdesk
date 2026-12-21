# What shadowdesk cannot do

shadowdesk is software you run yourself for your own account. This page lists
its limits plainly, so nobody relies on it for something it does not do.

## Trading

- **No live orders in v0.1.** The modes are sim, shadow and paper.
  `shadowdesk live` stops with "live mode lands in v0.2; see docs/automation.md".
- **Paper reaches test accounts only:** Alpaca paper, IB paper accounts (DU)
  on the paper port, Binance, Bybit and Deribit testnets and OKX demo trading.
  Anything else is refused before a connection is made.
- **Options are sim-only.** v0.1 simulates options on a synthetic chain.
  Options shadow on real chains and options paper trading are planned for v0.2.
- **No Indian paper venue.** Indian strategies stop at shadow.
- **No short selling or naked short options by default.** You can turn shorting
  on in the mandate; naked short options stay rejected while
  `defined_risk_only` is true.

## Decisions

- **It does not pick trades.** Your agent or your strategy proposes. The gate
  only checks limits. A trade that passes the gate is not a good trade.
- **It is not advice.** Nothing it prints is a recommendation.
- **Results are hypothetical.** Sim, shadow and paper results do not predict
  live results. Synthetic data is labelled synthetic in every report.
- **The compliance checks are advisory.** carveout's MiCA market-abuse rules
  are drafts and often answer "escalate"; they never block or allow an order on
  their own, and they do not make your trading compliant.

## Law and terms

- **It does not know the rules where you live.** You check your broker's terms,
  your exchange's terms and the law that applies to you.
  [regulatory.md](regulatory.md) is a starting point, not legal advice.
- **It does not answer for you.** Questions such as "am I a non-professional
  subscriber?" are yours to answer. shadowdesk records what you said and when.
- **No redistribution of market data.** Reports and journals are for you. Do
  not publish real-feed data from them.

## Operations

- **Not a hosted service.** There is no shadowdesk server, account or cloud.
  Nothing is sent anywhere unless you configure a venue, a webhook or an
  integration.
- **Your machine, your keys.** Keys come from environment variables or a
  git-ignored file. shadowdesk never stores passwords or one-time codes.
- **It does not delete your records.** Journals are kept until you delete them.
  Keep them at least five years (see [regulatory.md](regulatory.md)).
- **It does not manage money for anyone else.** It is not a fund, adviser,
  portfolio manager or broker, and it has no features for clients.

**Not investment advice. Trading can lose money. shadowdesk is software you run yourself; it is not a fund, adviser or broker. You are responsible for your venue's terms and the rules where you live.**
