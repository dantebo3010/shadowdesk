---
description: Check that shadowdesk and its MCP server work, and what each next step needs
allowed-tools: Bash(shadowdesk doctor:*), Bash(uvx --from git+https://github.com/esploro-group/shadowdesk shadowdesk doctor:*)
---

Check the shadowdesk setup and report each step as ok or failed, with the fix for anything that failed:

1. Check that the shadowdesk MCP tools are available to you (`desk_info`, `run_tour`, `propose_orders`). If not, suggest `/mcp` to see the server's status, and the one-line install `claude mcp add --scope user shadowdesk -- uvx --from git+https://github.com/esploro-group/shadowdesk shadowdesk mcp`.
2. Call `desk_info` and report the desk, the mode and the data source (say if it is synthetic).
3. Run `shadowdesk doctor desk/config.yaml` if the CLI and a desk exist (otherwise `uvx --from git+https://github.com/esploro-group/shadowdesk shadowdesk doctor`). Report failed checks and the "next steps" lists for shadow on real data and paper.
4. Confirm the MCP server has no tool that sends, cancels or replaces orders.

Remind the user: not investment advice; shadowdesk is software they run themselves.
