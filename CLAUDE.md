# shadowdesk

Read AGENTS.md: it holds the agent instructions for this repository and for working a desk.

Quick facts for Claude Code:

- The plugin (`/plugin marketplace add esploro-group/shadowdesk`, then
  `/plugin install shadowdesk@shadowdesk`) adds the MCP server, skills
  (`shadowdesk-first-run`, `shadowdesk-morning-brief`, `shadowdesk-propose-trades`,
  `shadowdesk-review-shadow`, `shadowdesk-post-mortem`) and `/shadowdesk:doctor` and
  `/shadowdesk:try`.
- First prompt: "Run the shadowdesk tour and walk me through the report."
- Whole stack: `shadowdesk setup`, then `shadowdesk doctor` (see docs/setup.md); `/shadowdesk:setup`
  with the plugin.
- Checks before a commit: `make check`.
