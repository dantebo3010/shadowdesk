"""``shadowdesk install <client>``: add shadowdesk's MCP server to an agent tool.

Writes or merges the client's MCP config in the documented place. It never
removes or changes another server's entry; an existing ``shadowdesk`` entry
is left alone unless ``--force``. ``--print`` shows the change without
writing. Everything installs from GitHub; nothing comes from a package
registry. See docs/install.md for the sources each format was checked
against.
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote

REPO = "git+https://github.com/esploro-group/shadowdesk"
NAME = "shadowdesk"
COMMAND = "uvx"
ARGS = ["--from", REPO, "shadowdesk", "mcp"]
ONE_LINE = f"{COMMAND} --from {REPO} shadowdesk mcp"
FIRST_PROMPT = "Run the shadowdesk tour and walk me through the report."


def server_entry(*, vscode: bool = False) -> dict[str, Any]:
    e: dict[str, Any] = {"command": COMMAND, "args": list(ARGS)}
    return {"type": "stdio", **e} if vscode else e


@dataclass(frozen=True)
class Client:
    id: str
    name: str
    fmt: str  # json | toml
    key: str  # top-level key holding servers
    one_line: str
    gets: str
    verified: str

    def path(self, home: Path, cwd: Path, platform: str = sys.platform) -> Path:
        return config_path(self.id, home, cwd, platform)


CLIENTS: dict[str, Client] = {
    "claude-code": Client(
        "claude-code",
        "Claude Code",
        "json",
        "mcpServers",
        f"claude mcp add --scope user {NAME} -- {ONE_LINE}",
        "MCP tools and prompts; the plugin adds skills and /shadowdesk:doctor",
        "verified: code.claude.com/docs/en/mcp (project scope file .mcp.json)",
    ),
    "codex": Client(
        "codex",
        "OpenAI Codex CLI",
        "toml",
        "mcp_servers",
        f"codex mcp add {NAME} -- {ONE_LINE}",
        "MCP tools and prompts; skills through the plugin marketplace",
        "verified: learn.chatgpt.com/docs/extend/mcp (~/.codex/config.toml)",
    ),
    "gemini": Client(
        "gemini",
        "Gemini CLI",
        "json",
        "mcpServers",
        f"gemini mcp add -s user {NAME} {COMMAND} -- {' '.join(ARGS)}",
        "MCP tools and prompts; context from GEMINI.md via the extension",
        "verified: geminicli.com/docs/tools/mcp-server (~/.gemini/settings.json)",
    ),
    "cursor": Client(
        "cursor",
        "Cursor",
        "json",
        "mcpServers",
        "the install link in docs/install.md",
        "MCP tools and prompts",
        "verified: docs.grok.com/build/agents-window/mcp (~/.cursor/mcp.json)",
    ),
    "vscode": Client(
        "vscode",
        "VS Code (Copilot agent mode)",
        "json",
        "servers",
        "code --add-mcp '"
        + json.dumps({"name": NAME, **server_entry(vscode=True)}, separators=(",", ":"))
        + "'",
        "MCP tools and prompts",
        "verified: code.visualstudio.com/docs/agents/reference/mcp-configuration "
        "(workspace .vscode/mcp.json)",
    ),
    "windsurf": Client(
        "windsurf",
        "Windsurf",
        "json",
        "mcpServers",
        "add the JSON snippet in docs/install.md",
        "MCP tools",
        "unverified: Windsurf's docs now redirect to Devin; legacy path used",
    ),
    "claude-desktop": Client(
        "claude-desktop",
        "Claude Desktop",
        "json",
        "mcpServers",
        "add the JSON snippet in docs/install.md",
        "MCP tools and prompts",
        "verified: modelcontextprotocol.io/docs/develop/connect-local-servers",
    ),
}


def config_path(client: str, home: Path, cwd: Path, platform: str = sys.platform) -> Path:
    if client == "claude-code":
        return cwd / ".mcp.json"
    if client == "codex":
        return home / ".codex" / "config.toml"
    if client == "gemini":
        return home / ".gemini" / "settings.json"
    if client == "cursor":
        return home / ".cursor" / "mcp.json"
    if client == "vscode":
        return cwd / ".vscode" / "mcp.json"
    if client == "windsurf":
        return home / ".codeium" / "windsurf" / "mcp_config.json"
    if client == "claude-desktop":
        if platform == "darwin":
            return (
                home / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
            )
        if platform.startswith("win"):
            appdata = Path(os.environ.get("APPDATA", home / "AppData" / "Roaming"))
            return appdata / "Claude" / "claude_desktop_config.json"
        return home / ".config" / "Claude" / "claude_desktop_config.json"
    raise KeyError(client)


class InstallError(ValueError):
    pass


def merged_json(
    existing: str | None, key: str, entry: dict[str, Any], force: bool = False
) -> tuple[str, bool]:
    """Merge our entry into a JSON config. Returns (text, changed)."""
    doc: dict[str, Any] = json.loads(existing) if existing and existing.strip() else {}
    if not isinstance(doc, dict):
        raise InstallError("the existing config is not a JSON object")
    servers = doc.setdefault(key, {})
    if not isinstance(servers, dict):
        raise InstallError(f"'{key}' in the existing config is not an object")
    if NAME in servers and not force:
        return json.dumps(doc, indent=2) + "\n", False
    servers[NAME] = entry
    return json.dumps(doc, indent=2) + "\n", True


def toml_block() -> str:
    args = ", ".join(json.dumps(a) for a in ARGS)
    return (
        f'\n[mcp_servers.{NAME}]\ncommand = "{COMMAND}"\nargs = [{args}]\n'
        "# The first run fetches shadowdesk from GitHub; give it time.\n"
        "startup_timeout_sec = 120\n"
    )


def merged_toml(existing: str | None, force: bool = False) -> tuple[str, bool]:
    text = existing or ""
    doc = tomllib.loads(text) if text.strip() else {}
    if NAME in (doc.get("mcp_servers") or {}):
        if not force:
            return text, False
        raise InstallError(
            "codex: a shadowdesk entry exists; edit it by hand or run "
            f"`codex mcp remove {NAME}` first (shadowdesk does not rewrite TOML)"
        )
    out = text.rstrip("\n") + "\n" + toml_block() if text.strip() else toml_block().lstrip("\n")
    tomllib.loads(out)  # must still parse
    return out, True


def render(client: str, existing: str | None, force: bool = False) -> tuple[str, bool]:
    c = CLIENTS[client]
    if c.fmt == "toml":
        return merged_toml(existing, force)
    return merged_json(existing, c.key, server_entry(vscode=client == "vscode"), force)


def snippet(client: str) -> str:
    """Just the shadowdesk entry, in the client's format."""
    c = CLIENTS[client]
    if c.fmt == "toml":
        return toml_block().lstrip("\n")
    return json.dumps({c.key: {NAME: server_entry(vscode=client == "vscode")}}, indent=2) + "\n"


def install(
    client: str,
    *,
    home: Path | None = None,
    cwd: Path | None = None,
    write: bool = True,
    force: bool = False,
) -> dict[str, Any]:
    if client not in CLIENTS:
        raise InstallError(f"unknown client {client!r}; one of {sorted(CLIENTS)}")
    home = home or Path.home()
    cwd = cwd or Path.cwd()
    path = config_path(client, home, cwd)
    existing = path.read_text(encoding="utf-8") if path.is_file() else None
    text, changed = render(client, existing, force)
    if write and changed:
        path.parent.mkdir(parents=True, exist_ok=True)
        if existing is not None:
            path.with_name(path.name + ".shadowdesk-backup").write_text(existing, "utf-8")
        path.write_text(text, encoding="utf-8")
    return {
        "client": client,
        "path": str(path),
        "changed": changed,
        "written": write and changed,
        "content": text,
        "snippet": snippet(client),
        "one_line": CLIENTS[client].one_line,
        "first_prompt": FIRST_PROMPT,
    }


def detect(home: Path | None = None) -> list[dict[str, Any]]:
    """Which clients look installed on this machine (binary on PATH or config dir)."""
    home = home or Path.home()
    cwd = Path.cwd()
    bins = {
        "claude-code": "claude",
        "codex": "codex",
        "gemini": "gemini",
        "cursor": "cursor",
        "vscode": "code",
        "windsurf": "windsurf",
        "claude-desktop": "",
    }
    out = []
    for cid, c in CLIENTS.items():
        p = config_path(cid, home, cwd)
        on_path = bool(bins[cid]) and shutil.which(bins[cid]) is not None
        out.append(
            {
                "client": cid,
                "name": c.name,
                "detected": on_path or p.parent.is_dir(),
                "config": str(p),
                "has_shadowdesk": _has(cid, p),
            }
        )
    return out


def _has(client: str, p: Path) -> bool:
    if not p.is_file():
        return False
    try:
        if CLIENTS[client].fmt == "toml":
            return NAME in (tomllib.loads(p.read_text("utf-8")).get("mcp_servers") or {})
        return NAME in (json.loads(p.read_text("utf-8")).get(CLIENTS[client].key) or {})
    except (ValueError, AttributeError):
        return False


def cursor_link() -> str:
    cfg = json.dumps(server_entry(), separators=(",", ":"))
    b64 = base64.b64encode(cfg.encode()).decode()
    return f"cursor://anysphere.cursor-deeplink/mcp/install?name={NAME}&config={b64}"


def cursor_web_link() -> str:
    return cursor_link().replace(
        "cursor://anysphere.cursor-deeplink/mcp/install", "https://cursor.com/install-mcp"
    )


def vscode_link() -> str:
    cfg = json.dumps({"name": NAME, **server_entry(vscode=True)}, separators=(",", ":"))
    return "vscode:mcp/install?" + quote(cfg, safe="")


def vscode_web_link() -> str:
    return "https://vscode.dev/redirect?url=" + quote(vscode_link(), safe="")


M9M_TEXT = """\
m9m (github.com/neul-labs/m9m) runs shadowdesk on a schedule.

1. Import the workflows in integrations/m9m/, or in ~/.shadowdesk/m9m/ after
   `shadowdesk setup`, which also builds m9m at the pinned commit (see
   docs/m9m.md for the exact import command for your m9m version).
2. Register shadowdesk's MCP server next to m9m's in your agent tool:
     {one_line}
3. m9m never approves anything: approvals stay in the shadowdesk CLI with
   segregation of duties, because a webhook has no trustworthy human identity.
"""
