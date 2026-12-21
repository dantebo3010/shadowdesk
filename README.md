<p align="center">
  <img src="https://raw.githubusercontent.com/esploro-group/.github/main/profile/assets/logo.svg" alt="" width="88">
</p>

<h1 align="center">shadowdesk</h1>

<p align="center"><b>Trading-desk software for your own account: your agent proposes trades, a fixed risk gate and a mandate you sign decide.</b><br>
Self-hosted. It runs on your computer, not as a public service.</p>

<p align="center">
  <a href="docs/">Docs</a> ·
  <a href="docs/scope.md">What it cannot do</a> ·
  <a href="docs/install.md">Install</a> ·
  <a href="docs/modes.md">Modes</a> ·
  <a href="docs/risk-config.md">Risk limits</a> ·
  <a href="docs/regulatory.md">Regulatory notes</a>
</p>

---

shadowdesk is a trading desk for one trader or a small team, trading their own
account. Claude Code, Codex or another agent reads prices and research and
proposes orders. A fixed, rule-based risk gate checks every proposal against
limits written in a mandate that you sign, and gives a reason code for every
rejection. Each strategy moves up a ladder: simulation on past data, then
shadow (live prices, no orders), then paper (test accounts only), and later
live. Every proposal, decision and fill goes into a hash-chained journal that
`shadowdesk verify` can check.

## How it works

```mermaid
flowchart LR
    A["Agent<br/>Claude Code, Codex, built-in"] -->|proposes orders| G["Risk gate<br/>fixed rules, reason codes"]
    M["Mandate<br/>limits you sign"] --> G
    D["Market data<br/>CSV, Parquet, ccxt, Kite, IBKR, Alpaca"] --> A
    D --> G
    G -->|accepted| X{"Mode"}
    X -->|sim| S["Simulated fills<br/>deterministic"]
    X -->|shadow| W["Recorded only<br/>no order is sent"]
    X -->|paper| P["Test accounts only<br/>Alpaca paper, IB DU, testnets"]
    G --> J["Journal<br/>hash-chained JSONL"]
    S --> J
    W --> J
    P --> J
    J --> R["Reports<br/>Markdown and JSON"]

    classDef sd fill:#14324f,stroke:#0d2338,color:#fbfaf7
    classDef you fill:#fbfaf7,stroke:#9c8340,color:#14324f
    class G,J,S,W,P,R sd
    class A,M,D you
```

- **sim** is deterministic: the same data and config give the same fills and the same journal.
- **shadow** never sends an order. It records what the gate would have done on live prices.
- **paper** only reaches test accounts. A guard refuses any live host or account.
- **live** is not in v0.1. `shadowdesk live` stops with "live mode lands in v0.2; see docs/automation.md".

## Try it in five minutes

You need [uv](https://docs.astral.sh/uv/). This runs offline, on synthetic data:

```bash
git clone https://github.com/esploro-group/shadowdesk
cd shadowdesk
make try
```

`make try` creates a desk in a temporary folder, runs three example strategies
in simulation (crypto momentum, equity trend and a NIFTY put spread), runs a
short shadow replay, writes reports and verifies every journal. It takes under
a minute. All prices are synthetic and every report says so.

**Not investment advice. Trading can lose money. shadowdesk is software you run yourself; it is not a fund, adviser or broker.**

Then set up your own desk:

```bash
uv run shadowdesk init my-desk      # commented config, mandate, team and strategy cards
cd my-desk
uv run shadowdesk doctor desk/config.yaml   # what each next step still needs
uv run shadowdesk sim desk/config.yaml
```

### Use it from your agent

The repository is private for now, so these need GitHub access to it.
[docs/install.md](docs/install.md) has every client, with links and a first prompt.

```bash
uv tool install git+https://github.com/esploro-group/shadowdesk
claude mcp add --scope user shadowdesk -- uvx --from git+https://github.com/esploro-group/shadowdesk shadowdesk mcp
codex mcp add shadowdesk -- uvx --from git+https://github.com/esploro-group/shadowdesk shadowdesk mcp
```

[![Add to Cursor](https://cursor.com/deeplink/mcp-install-dark.svg)](https://cursor.com/install-mcp?name=shadowdesk&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyItLWZyb20iLCJnaXQraHR0cHM6Ly9naXRodWIuY29tL2VzcGxvcm8tZ3JvdXAvc2hhZG93ZGVzayIsInNoYWRvd2Rlc2siLCJtY3AiXX0=)

In Claude Code you can install it as a plugin instead, with its skills and
commands: `/plugin marketplace add esploro-group/shadowdesk`, then
`/plugin install shadowdesk@shadowdesk`.

Then ask: *"Run the shadowdesk tour and walk me through the report."*

The MCP server has read tools and `propose_orders`, which runs the risk gate.
It has no tool that sends an order.

## What it works with

| Kind | Name | Status in v0.1 |
|---|---|---|
| Data | Local CSV and Parquet | Working |
| Data | Crypto exchanges through ccxt | Working, read-only; [tested exchanges](docs/venues.md) |
| Data | Zerodha Kite (your own paid key) | Read-only, **off by default**; see [regulatory notes](docs/regulatory.md) |
| Data | Interactive Brokers through ib_async | Read-only; doctor warns if the Read-Only API setting looks off |
| Data | Alpaca | Read-only |
| Paper | Alpaca paper, IB paper (DU accounts), Binance, Bybit and Deribit testnets, OKX demo | Working, test accounts only |
| Live | Any venue | Not in v0.1; see [automation](docs/automation.md) |
| Options | Black-Scholes, Black-76, inverse (Deribit), greeks, synthetic chains | Working in sim; [options](docs/options.md) |
| Esploro | carveout (MiCA market-abuse checks) | Optional, advisory only |
| Esploro | lexcore (pinned regulation text) | Optional, knowledge items |
| Esploro | sigc, autoxgb, closegate, regulog, eventindex | Optional; [integrations](docs/integrations.md) |
| External | m9m (neul-labs) | Example workflows; [m9m](docs/m9m.md) |
| External | grite (neul-labs) | Planned; [grite](docs/grite.md) |

## What it cannot do

- It cannot place a live order. v0.1 has sim, shadow and paper only.
- It does not decide what to trade. Your agent or your strategy proposes; the gate only checks limits.
- It does not know your local rules. You check your broker's terms and the law where you live; [regulatory notes](docs/regulatory.md) is a starting point, not legal advice.
- Simulated, shadow and paper results are hypothetical. They do not predict live results.
- It does not manage money for anyone else, and it is not a hosted service.

More in [docs/scope.md](docs/scope.md).

## Docs

- [Install](docs/install.md) and [using it from an agent](docs/agent-use.md)
- [Architecture](docs/architecture.md), [modes](docs/modes.md) and [automation](docs/automation.md)
- [Risk limits](docs/risk-config.md), [options](docs/options.md) and [teams](docs/teams.md)
- [Knowledge base](docs/knowledge.md), [venues](docs/venues.md), [venue terms](docs/venue-terms.md) and [data sources](docs/data-sources.md)
- [Integrations](docs/integrations.md), [ecosystem](docs/ecosystem.md), [controls](docs/controls.md), [m9m](docs/m9m.md) and [grite](docs/grite.md)
- [Regulatory notes](docs/regulatory.md) and the [language guide](docs/language.md)

<!-- contributors:start -->
## Contributors

Thank you to everyone who has contributed:

Want to join them? Pick a [good first issue](https://github.com/esploro-group/shadowdesk/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22+no%3Aassignee), comment to claim it, and see [CONTRIBUTING.md](https://github.com/esploro-group/.github/blob/main/CONTRIBUTING.md).
Your merged work also counts toward **[Esploro talent](https://github.com/esploro-group/talent)**, the hub where organisations find and hire people who have shipped esploro-group projects.
<!-- contributors:end -->

## Licence

Apache-2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).

---

**Not investment advice. Trading can lose money. shadowdesk is software you run yourself; it is not a fund, adviser or broker.**
