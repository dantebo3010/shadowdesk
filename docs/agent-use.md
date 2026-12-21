# Using shadowdesk from an agent

shadowdesk works from Claude Code, Codex, Gemini CLI, Cursor, VS Code,
Windsurf and Claude Desktop, through the CLI or the MCP server. Install steps
are in [install.md](install.md).

## What an agent can do

| Through | Tools |
|---|---|
| MCP read tools | `desk_info`, `get_bars`, `get_signals`, `get_model_scores`, `get_event_risk`, `get_portfolio`, `get_journal`, `get_report`, `search_knowledge`, `get_knowledge_item` |
| MCP write tools | `write_note` (always a draft), `propose_orders` (runs the gate and journals the proposal and decision), `run_tour` (runs `shadowdesk try` in a temporary folder) |
| MCP prompts | `first_run`, `morning_brief` |
| CLI | Everything a person can run, except that review, promote and reset need a person's id and are journalled under it |

## What an agent cannot do

- **Send an order.** The MCP server has no execution tool, and a test checks
  that no tool name is an order verb (place, submit, send, cancel and so on). `propose_orders` returns the
  gate's decision and reason codes; in shadow nothing is sent.
- **Approve anything.** Review, promotion and mandate approval need a person,
  and someone other than the author on a team desk.
- **Change the limits.** The mandate is a file the gate reads; an edit changes
  its SHA-256, which the journal records, and needs approval.

## A first prompt

> Run the shadowdesk tour and walk me through the report.

Then, in a desk folder:

> Read desk/config.yaml and desk/mandate.yaml, run `shadowdesk doctor desk/config.yaml`,
> and tell me in plain words what each strategy needs before shadow on real data.

> Propose today's orders for crypto-momentum with propose_orders, then explain
> every rejection by its reason code.

## Plugin

The repository is also a Claude Code and Codex plugin (`.claude-plugin/`),
with skills for the first run, a morning brief, proposing trades, reviewing a
shadow session and writing a post-mortem, and `/doctor` and `/try` commands.
`AGENTS.md` and `CLAUDE.md` tell any agent working in the repository the rules.

**Not investment advice. Trading can lose money. shadowdesk is software you run yourself; it is not a fund, adviser or broker. You are responsible for your venue's terms and the rules where you live.**
