# Install

> **The repository is private for now.** Every command here fetches from
> GitHub, so it needs an account with access to `esploro-group/shadowdesk` and
> git credentials (`gh auth login` or an SSH key). Nothing is published to
> PyPI or any registry.

You need [uv](https://docs.astral.sh/uv/).

## The command line, with the whole stack

```bash
uv tool install --python 3.12 git+https://github.com/esploro-group/shadowdesk
shadowdesk setup
shadowdesk doctor
```

`shadowdesk setup` fetches every component (sigc, eventindex, autoxgb,
carveout, regulog, lexcore, closegate, regllm, ccxt, m9m, grite) at pinned
versions and writes a desk that uses them; see [setup.md](setup.md). Then
register the installed command with your agent, so it gets the full stack:

```bash
claude mcp add --scope user shadowdesk -- shadowdesk mcp
codex mcp add shadowdesk -- shadowdesk mcp
```

## The command line, on its own

```bash
uv tool install git+https://github.com/esploro-group/shadowdesk
shadowdesk try
```

Optional extras: `crypto` (ccxt), `kite`, `ibkr`, `parquet`, `carveout`,
`closegate`, `autoxgb`, `eventindex`, `regulog`. For example:

```bash
uv tool install 'shadowdesk[crypto] @ git+https://github.com/esploro-group/shadowdesk'
```

## The MCP server

Without installing anything, every client can run the same command. It runs
in a fresh `uvx` environment, without the stack, on the starter desk:

```bash
uvx --from git+https://github.com/esploro-group/shadowdesk shadowdesk mcp
```

With no config it creates a starter desk in `~/.shadowdesk` (or
`$SHADOWDESK_HOME`) on first use. Set `SHADOWDESK_CONFIG` to use your own
desk, or start it in a folder that has `desk/config.yaml`.

| Client | One line | Config file | Checked against |
|---|---|---|---|
| Claude Code (plugin) | `/plugin marketplace add esploro-group/.github` then `/plugin install shadowdesk@esploro-group` (once listed); or `/plugin marketplace add esploro-group/shadowdesk` then `/plugin install shadowdesk@shadowdesk` | plugin | Claude Code docs |
| Claude Code (MCP) | `claude mcp add --scope user shadowdesk -- uvx --from git+https://github.com/esploro-group/shadowdesk shadowdesk mcp` | `.mcp.json` (project) | Claude Code docs |
| Codex | `codex mcp add shadowdesk -- uvx --from git+https://github.com/esploro-group/shadowdesk shadowdesk mcp` | `~/.codex/config.toml` | Codex MCP docs |
| Gemini CLI | `gemini mcp add -s user shadowdesk uvx -- --from git+https://github.com/esploro-group/shadowdesk shadowdesk mcp` | `~/.gemini/settings.json` | Gemini CLI docs |
| Cursor | [Add to Cursor](https://cursor.com/install-mcp?name=shadowdesk&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyItLWZyb20iLCJnaXQraHR0cHM6Ly9naXRodWIuY29tL2VzcGxvcm8tZ3JvdXAvc2hhZG93ZGVzayIsInNoYWRvd2Rlc2siLCJtY3AiXX0=) | `~/.cursor/mcp.json` | Cursor docs (the web install link and badge are live but not documented) |
| VS Code | `code --add-mcp '{"name":"shadowdesk","type":"stdio","command":"uvx","args":["--from","git+https://github.com/esploro-group/shadowdesk","shadowdesk","mcp"]}'` or [install in VS Code](https://vscode.dev/redirect?url=vscode%3Amcp%2Finstall%3F%257B%2522name%2522%253A%2522shadowdesk%2522%252C%2522type%2522%253A%2522stdio%2522%252C%2522command%2522%253A%2522uvx%2522%252C%2522args%2522%253A%255B%2522--from%2522%252C%2522git%252Bhttps%253A%252F%252Fgithub.com%252Fesploro-group%252Fshadowdesk%2522%252C%2522shadowdesk%2522%252C%2522mcp%2522%255D%257D) | `.vscode/mcp.json` (key `servers`) | VS Code docs |
| Windsurf | `shadowdesk install windsurf` | `~/.codeium/windsurf/mcp_config.json` | **Not verified**: Windsurf's docs now redirect elsewhere |
| Claude Desktop | `shadowdesk install claude-desktop` | macOS `~/Library/Application Support/Claude/`, Windows `%APPDATA%\Claude\`, Linux `~/.config/Claude/` | MCP docs |
| Any agent in this repo | reads `AGENTS.md` (Codex, Gemini, Cursor and others) or `CLAUDE.md` (Claude Code) | | |

## `shadowdesk install`

Once the CLI is installed, it can write the config for you:

```bash
shadowdesk install --list            # which clients it found, and whether shadowdesk is added
shadowdesk install codex --print     # show the snippet; write nothing
shadowdesk install codex             # add shadowdesk, keep every other server
shadowdesk install m9m --print       # how to import the m9m example workflows
```

It never removes or changes other servers. It writes a `.shadowdesk-backup`
of the file first, and refuses to replace an existing `shadowdesk` entry that
differs unless you pass `--force`.

## First prompts

| Client | Try |
|---|---|
| Claude Code | "Run the shadowdesk tour and walk me through the report." Or `/try` with the plugin. |
| Codex | "Run the shadowdesk tour and walk me through the report, then list what doctor says each strategy still needs." |
| Gemini CLI | "Use the shadowdesk tools to run the tour and summarise each report in plain words." |
| Cursor, VS Code, Windsurf | "Run the shadowdesk tour, then explain the gate's rejections by reason code." |
| Claude Desktop | "Run the shadowdesk tour and walk me through the report." |

**Not investment advice. Trading can lose money. shadowdesk is software you run yourself; it is not a fund, adviser or broker.**
