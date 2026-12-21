# Automation

shadowdesk automates inside limits you sign. This page covers the mode ladder,
what moves a strategy up it, what stops it, how orders are managed, and what
live mode will need in v0.2.

**Live mode lands in v0.2.** In v0.1, `shadowdesk live` stops with exit code 4,
and the gate refuses live mode even if code tries to build it.

## The ladder

```mermaid
flowchart LR
    S[sim] -->|"card reviewed<br/>promote --to shadow"| H[shadow]
    H -->|"card reviewed<br/>promote --to paper"| P[paper]
    P -.->|"v0.2: signed mandate,<br/>signed approval,<br/>promotion gates"| L[live]
```

Each strategy has a **strategy card** in the knowledge base. The card's
`stage` says how far it may go. To move a strategy past shadow:

1. a person reviews the card (`shadowdesk review CONFIG CARD --as NAME`);
   an agent-written card stays a draft until then;
2. someone other than the card's author promotes it
   (`shadowdesk promote CONFIG CARD --to paper --as NAME`);
3. paper mode checks the card is reviewed and at stage `paper` before it starts.

In single-user mode, self-approval needs `--solo`, and the journal records it.

## Kill switches

| Switch | Trips when | Effect | Reset |
|---|---|---|---|
| Drawdown | Equity falls `max_drawdown` from its peak | Only reducing orders pass | `shadowdesk reset-kill-switch RUN --reason ...`, by a person, journalled |
| Daily loss | The day's loss passes `daily_loss_limit` | Only reducing orders pass | Next trading day |
| Manual halt | `shadowdesk halt RUN --reason ...` writes a `HALT` file in the run folder and a journal record | No new exposure | `shadowdesk reset-kill-switch RUN --reason ...`; the halt survives restarts |
| Reconciliation | Desk and venue positions or open orders disagree | Trading stops | A person investigates and resets |
| Order rate | More than `max_orders_per_second` (default 2, ceiling 5) | Extra orders rejected | Automatic |

An optional webhook (`notify.webhook_url`, off by default, loopback only) can
tell another tool when a kill switch trips or reconciliation fails. It sends
ids and reason codes only. See [m9m.md](m9m.md).

## The order manager

One state machine for every mode: `new`, `acknowledged`, `partially_filled`,
`filled`, `cancelled`, `rejected`, `expired`. Illegal transitions raise an
error. Every state change is a journal `order` record, so the book can be
rebuilt from the journal alone after a restart.

- **Idempotent client order ids**, derived from the run, the proposal's
  journal sequence number and the order's position. Resending the same decision
  cannot create a second order.
- **Reconciliation** each cycle in paper mode: positions for the desk's
  symbols and open orders, compared with the venue's. Any mismatch is journalled
  and halts trading.

## Key hygiene

`shadowdesk doctor CONFIG --connect` checks keys without printing them:

- separate test keys for paper (`SHADOWDESK_CCXT_<EXCHANGE>_TESTNET_*`,
  `SHADOWDESK_ALPACA_PAPER_*`);
- key scope where the venue reports it: data keys must be read-only: Deribit keys
  without a `read_write` scope, Bybit keys with `readOnly` set, OKX keys with
  the Read permission only;
- IBKR: a warning when the gateway lets the API read order data, which suggests
  the Read-Only API setting is off;
- secrets come from the environment or a git-ignored `.shadowdesk.secrets`;
  shadowdesk never stores passwords or one-time codes.

## What live mode will need (v0.2)

- **A signed mandate.** The mandate's SHA-256 approved by someone other than
  its author, with a signature shadowdesk verifies against a key pinned in
  `desk/team.yaml` (see [grite.md](grite.md)). The approval's hash goes into
  the journal. Approvals follow closegate's design (fingerprint, single-use,
  another person); closegate itself does not sign mandates.
- **Promotion gates**: a minimum number of shadow and paper days, no unresolved
  reconciliation mismatch, journal verified, strategy card reviewed for live.
- **Small initial caps**: live starts at a fraction of the mandate's limits and
  grows only by a new signed approval.
- **Per-order human approval as the default for Indian equities**, where
  algorithmic orders through a broker's API come under SEBI's retail algo
  framework (see [regulatory.md](regulatory.md)).
- **Kill switches** as above, plus a venue-side cancel-all.

shadowdesk is software, not a fund, adviser or manager. You decide, you sign,
and you stay accountable for every order.

**Not investment advice. Trading can lose money. shadowdesk is software you run yourself; it is not a fund, adviser or broker. You are responsible for your venue's terms and the rules where you live.**
