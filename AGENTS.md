# Working with shadowdesk (for coding agents)

shadowdesk is trading-desk software for the user's own account. You, the agent, research and
propose. A fixed risk gate and the desk's mandate decide. You never send an order: the MCP
server has no execution tool, and the CLI's `paper` mode reaches test accounts only.

## First prompt

"Run the shadowdesk tour and walk me through the report." Use the `run_tour` MCP tool, or
`shadowdesk try` on the command line (offline, synthetic data, under a minute).

## Install

- CLI with the whole stack: `uv tool install --python 3.12 git+https://github.com/esploro-group/shadowdesk`,
  then `shadowdesk setup` (every component at a pinned version) and `shadowdesk doctor`.
- MCP server after setup: `shadowdesk mcp`. Without installing:
  `uvx --from git+https://github.com/esploro-group/shadowdesk shadowdesk mcp` (no stack).
- Other clients: `shadowdesk install --list`, and docs/install.md.

## Without MCP

Run the CLI and read its JSON (`--json` on most commands):

- `shadowdesk try` runs the tour.
- `shadowdesk init` writes a starter desk under `desk/`.
- `shadowdesk sim desk/config.yaml` simulates every strategy.
- `shadowdesk shadow desk/config.yaml --offline --cycles 5` rehearses shadow mode.
- `shadowdesk report RUN_DIR` and `shadowdesk verify RUN_DIR` write and check results.
- `shadowdesk doctor desk/config.yaml` lists what shadow on real data and paper need, and
  every stack component's status with a fix.
- `shadowdesk sim ~/.shadowdesk/desk/stack.yaml` runs the stack desk (after setup).

## Rules for agents

- Stay inside the mandate (`desk/mandate.yaml`). Report the gate's reason codes as given; never
  resubmit to get around a limit.
- Write notes and post-mortems as drafts (`write_note`, `shadowdesk kb new`). Only a person
  reviews, approves or promotes (`shadowdesk review`, `shadowdesk promote`), and never the
  person who asked for it.
- Say "synthetic" whenever results come from the bundled data. Never present results as a
  prediction or a recommendation. No performance claims.
- Never print or store secrets. Keys live in environment variables or a git-ignored
  `.shadowdesk.secrets` file.
- Words: see docs/language.md. Never call shadowdesk a fund.

## Working on this repository

- Python 3.11+, uv. `make check` runs ruff, mypy and pytest; `make try` runs the tour.
- Tests use fakes for every network service and venue. No real-feed data in the repo.
- Commit identity and contribution rules: CONTRIBUTING.md.

Not investment advice. Trading can lose money. shadowdesk is software you run yourself; it is
not a fund, adviser or broker.
