<p align="center">
  <img src="https://raw.githubusercontent.com/esploro-group/.github/main/profile/assets/logo.svg" alt="" width="88">
</p>

<h1 align="center">shadowdesk</h1>

<p align="center"><b>Trading-desk software for your own account: your agent proposes trades, a fixed risk gate and a mandate you sign decide.</b><br>
Self-hosted. It runs on your computer, not as a public service.</p>

<p align="center">
  <a href="docs/">Docs</a> ·
  <a href="docs/scope.md">What it cannot do</a> ·
  <a href="docs/setup.md">Setup</a> ·
  <a href="docs/install.md">Install</a> ·
  <a href="docs/modes.md">Modes</a> ·
  <a href="docs/risk-config.md">Risk limits</a> ·
  <a href="docs/regulatory.md">Regulatory notes</a>
</p>

---

shadowdesk is software for running a trading desk on your own account, alone
or with a small team. Claude Code, Codex or another agent reads prices and
research and proposes orders. A fixed, rule-based risk gate checks every
proposal against limits written in a mandate that you sign, and gives a reason
code for every rejection. Each strategy moves up a ladder: simulation on past
data, then shadow (live prices, no orders), then paper (test accounts only).
Every proposal, decision and fill goes into a hash-chained journal that
`shadowdesk verify` can check.

It covers equities, options and crypto: Interactive Brokers, Alpaca and
Zerodha Kite for stocks and derivatives, and crypto exchanges through ccxt.

## Terminal demo

<img src="demo/shadowdesk-demo.svg" alt="Terminal session: uv tool install, shadowdesk setup fetching each component at a pinned version, shadowdesk doctor showing every component working, a sim of three strategies with gate decisions and reason codes, journal verification, a knowledge-base search and the MCP tool list" width="100%">

The install, `shadowdesk setup` and `shadowdesk doctor`, then, offline: a sim
of the stack desk (a sigc signal, an autoxgb model, an event calendar and a
NIFTY put spread) with the gate's decisions and reason codes, the regulatory
checks, journal verification, a knowledge-base search and the MCP tools.
Prices are synthetic. [demo/](demo/) has the script; `make demo` records it
again.

## Quick start

```bash
uv tool install --python 3.12 git+https://github.com/esploro-group/shadowdesk
shadowdesk try                         # offline, synthetic data, under a minute
shadowdesk setup; shadowdesk doctor   # optional: fetch and check the full stack
```

You need [uv](https://docs.astral.sh/uv/). Everything installs from public
GitHub repositories; nothing needs an account or a key.

## What it will not do

- **No live orders in v0.1.** It has sim, shadow and paper (broker paper
  accounts and exchange testnets) only. `shadowdesk live` exits with code 4.
- **No decisions for you.** Your agent or your strategy proposes; the gate only
  checks limits you set.
- **No advice, and no money for anyone else.** It is not a fund, adviser,
  broker or hosted service. Simulated, shadow and paper results are
  hypothetical.

**Not investment advice.** You are responsible for your venue's terms and the
rules where you live. Venues whose terms need your own check stay off until
you record that you have read them ([how](docs/venues.md#guards-that-apply-to-every-venue));
[regulatory notes](docs/regulatory.md) is a starting point, not legal advice.
More in [docs/scope.md](docs/scope.md).

## Install

You need [uv](https://docs.astral.sh/uv/) and Python 3.12 (uv fetches it if
it is missing).

```bash
uv tool install --python 3.12 git+https://github.com/esploro-group/shadowdesk
shadowdesk setup     # fetch every component at its pinned version; once
shadowdesk doctor    # each component: installed, version, pin, working
```

`shadowdesk setup` installs sigc, eventindex, autoxgb, carveout, regulog,
lexcore, closegate, regllm, ccxt, m9m and grite from GitHub, each pinned to a
commit or to a release checked against its SHA-256, and writes a desk that
uses all of them (`~/.shadowdesk/desk/stack.yaml`). Building sigc needs Rust's
`cargo`; building m9m at its pinned commit needs Go. After setup the desk runs
offline. Setup never asks for an account key. Details: [docs/setup.md](docs/setup.md).

```bash
shadowdesk sim ~/.shadowdesk/desk/stack.yaml --out runs
shadowdesk verify runs/crypto-model
```

### Use it from your agent

After setup, register the installed command, so the agent gets the full stack:

```bash
claude mcp add --scope user shadowdesk -- shadowdesk mcp
codex mcp add shadowdesk -- shadowdesk mcp
```

Without installing, every client can run the server through `uvx` (the starter
desk, without the stack); [docs/install.md](docs/install.md) has every client,
with links and a first prompt.

```bash
claude mcp add --scope user shadowdesk -- uvx --from git+https://github.com/esploro-group/shadowdesk shadowdesk mcp
codex mcp add shadowdesk -- uvx --from git+https://github.com/esploro-group/shadowdesk shadowdesk mcp
```

[![Add to Cursor](https://cursor.com/deeplink/mcp-install-dark.svg)](https://cursor.com/install-mcp?name=shadowdesk&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyItLWZyb20iLCJnaXQraHR0cHM6Ly9naXRodWIuY29tL2VzcGxvcm8tZ3JvdXAvc2hhZG93ZGVzayIsInNoYWRvd2Rlc2siLCJtY3AiXX0=)

In Claude Code you can install it as a plugin instead, with its skills and
commands: `/plugin marketplace add esploro-group/shadowdesk`, then
`/plugin install shadowdesk@shadowdesk`.

Then ask: *"Run the shadowdesk tour and walk me through the report."*

The MCP server has read tools and `propose_orders`, which runs the risk gate.
It has no tool that sends, cancels or replaces an order. Accepted proposals go
through the order manager: as hypothetical fills in shadow, and to a paper
account or testnet only if you start the server with `--mode paper`.

### Without setup

`make try` in a clone runs the starter desk offline on synthetic data: three
strategies in simulation, a short shadow rehearsal, reports and a check of
every journal, in under a minute.

```bash
git clone https://github.com/esploro-group/shadowdesk
cd shadowdesk
make try
```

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

**Not investment advice. Trading can lose money. shadowdesk is software you run yourself; it is not a fund, adviser or broker. You are responsible for your venue's terms and the rules where you live.**

## What it works with

| Kind | Name | Status in v0.1 |
|---|---|---|
| Data | Local CSV and Parquet | Working |
| Data | Zerodha Kite (your own paid key) | Read-only, **off by default**; see [regulatory notes](docs/regulatory.md) |
| Data | Interactive Brokers through ib_async | Read-only; doctor warns if the Read-Only API setting looks off |
| Data | Alpaca | Read-only |
| Data | Crypto exchanges through ccxt | Working, read-only; [tested exchanges](docs/venues.md) |
| Paper | IB paper (DU accounts), Alpaca paper, Binance, Bybit and Deribit testnets, OKX demo | Working, test accounts only |
| Live | Any venue | Not in v0.1; see [automation](docs/automation.md) |
| Options | Black-Scholes, Black-76, inverse (Deribit), greeks, synthetic chains | Working in sim; [options](docs/options.md) |
| Signals | sigc | Installed by setup; compile check rejects look-ahead |
| Events | eventindex | Installed by setup; local calendar by default, read calls only |
| Models | autoxgb | Installed by setup; a model trained on the synthetic bars |
| Regulatory | carveout, regulog, lexcore, closegate | Installed by setup; MiCA checks (advisory), proof records, pinned regulation, sign-off |
| Export | regllm | Installed by setup; `shadowdesk kb export-regllm` |
| Journal | regulus chain format | Built in |
| External | m9m (neul-labs) | Installed by setup; example workflows, never approves; [m9m](docs/m9m.md) |
| External | grite (tokenshore) | Installed by setup; signed approvals planned; [grite](docs/grite.md) |

## Docs

- [Setup](docs/setup.md), [install](docs/install.md) and [using it from an agent](docs/agent-use.md)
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

**Not investment advice. Trading can lose money. shadowdesk is software you run yourself; it is not a fund, adviser or broker. You are responsible for your venue's terms and the rules where you live.**
