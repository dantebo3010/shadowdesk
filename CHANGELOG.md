# Changelog

All notable changes to shadowdesk. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## Unreleased

### Added

- `shadowdesk setup`: installs sigc, eventindex, autoxgb, carveout, regulog,
  lexcore, closegate, regllm, ccxt, m9m and grite from GitHub at pinned
  commits or SHA-256-checked releases, and writes `desk/stack.yaml`, a desk
  that uses all of them offline (a sigc signal, an autoxgb model trained on the
  synthetic bars, lexcore pins, carveout, regulog, closegate sign-off in
  shadow, the m9m workflows). Never asks for a key.
- `shadowdesk doctor` shows every stack component: installed, version, pin, a
  working check and a one-line fix.
- `shadowdesk sim` prints what fed the proposals, the gate's decisions by
  reason code, the regulatory checks, and the first options proposal.
- `shadowdesk mcp --list-tools` lists the server's tools over real stdio.
- `shadowdesk kb export-regllm` writes the desk's lexcore pins as regllm input.
- A terminal demo (`demo/`, `make demo`) shown in the README.

- Desk modes: deterministic sim, shadow (no orders, ever), paper (test accounts
  only: Alpaca paper, IB DU accounts, Binance, Bybit and Deribit testnets, OKX
  demo). `shadowdesk live` stops with a pointer to docs/automation.md.
- Risk gate with a reason code on every rejection; YAML mandate with its SHA-256
  journalled; OPS default 2 and ceiling 5; NSE and BSE limit-only.
- Options: contracts and structures, Black-Scholes, Black-76, inverse
  Black-76, implied volatility, greeks, a synthetic chain with a smile,
  templates, a defined-risk options gate, and an options simulator with
  expiry, settlement, exercise, assignment and an early-assignment rule.
- Hash-chained JSONL journal in the regulus chain format, and `verify`.
- Order manager: state machine, idempotent client order ids, reconciliation.
- Knowledge base (Markdown with front matter, SQLite FTS5 search), citations
  by id and SHA-256, reviews and promotions with segregation of duties.
- Market data: CSV, Parquet, ccxt, Kite (off by default), IBKR, Alpaca; venue
  entry points, `shadowdesk venues`, and a venue adapter template.
- Venue terms acknowledgement, residency checks, key-scope checks, symbol cap,
  data-venue lock.
- `shadowdesk init`, `shadowdesk try` and `make try` (offline, synthetic).
- MCP server (read tools, `propose_orders`, `write_note`, `run_tour`; no
  execution tool), Claude Code and Codex plugin, `shadowdesk install` for
  seven clients.
- Optional integrations: carveout (advisory), lexcore, sigc, autoxgb,
  eventindex, closegate, regulog.
- m9m example workflows and an optional loopback-only event webhook.

### Changed

- The esploro-group git sources in `pyproject.toml` are pinned to commits.
