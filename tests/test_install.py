import base64
import json
import subprocess
import sys
import tomllib
from pathlib import Path
from urllib.parse import unquote

import pytest

from shadowdesk import install as inst

ARGS = ["--from", "git+https://github.com/esploro-group/shadowdesk", "shadowdesk", "mcp"]
EXPECTED = {
    "claude-code": (".mcp.json", "mcpServers"),
    "gemini": (".gemini/settings.json", "mcpServers"),
    "cursor": (".cursor/mcp.json", "mcpServers"),
    "vscode": (".vscode/mcp.json", "servers"),
    "windsurf": (".codeium/windsurf/mcp_config.json", "mcpServers"),
}


@pytest.mark.parametrize("client", sorted(inst.CLIENTS))
def test_every_generated_config_parses_and_matches_the_snapshot(client, tmp_path):
    res = inst.install(client, home=tmp_path, cwd=tmp_path, write=False)
    if client == "codex":
        doc = tomllib.loads(res["content"])
        srv = doc["mcp_servers"]["shadowdesk"]
        assert srv["command"] == "uvx" and srv["args"] == ARGS
        assert srv["startup_timeout_sec"] >= 60
        return
    doc = json.loads(res["content"])
    key = "servers" if client == "vscode" else "mcpServers"
    expected = {"command": "uvx", "args": ARGS}
    if client == "vscode":
        expected = {"type": "stdio", **expected}
    assert doc == {key: {"shadowdesk": expected}}
    if client in EXPECTED:
        assert res["path"].endswith(EXPECTED[client][0])


@pytest.mark.parametrize("client", sorted(inst.CLIENTS))
def test_install_merges_without_clobbering_other_servers(client, tmp_path):
    path = inst.config_path(client, tmp_path, tmp_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if client == "codex":
        path.write_text('model = "m"\n\n[mcp_servers.other]\ncommand = "other"\n')
    else:
        key = inst.CLIENTS[client].key
        path.write_text(json.dumps({"theme": "dark", key: {"other": {"command": "other"}}}))
    res = inst.install(client, home=tmp_path, cwd=tmp_path)
    assert res["written"]
    text = path.read_text()
    if client == "codex":
        doc = tomllib.loads(text)
        assert doc["model"] == "m" and doc["mcp_servers"]["other"]["command"] == "other"
        assert "shadowdesk" in doc["mcp_servers"]
    else:
        doc = json.loads(text)
        servers = doc[inst.CLIENTS[client].key]
        assert doc["theme"] == "dark" and servers["other"] == {"command": "other"}
        assert "shadowdesk" in servers
    # A second run changes nothing.
    assert not inst.install(client, home=tmp_path, cwd=tmp_path)["changed"]
    assert Path(str(path) + ".shadowdesk-backup").is_file()


def test_install_links_decode_to_the_server():
    b64 = inst.cursor_link().split("config=")[1]
    assert json.loads(base64.b64decode(b64)) == {"command": "uvx", "args": ARGS}
    payload = json.loads(unquote(inst.vscode_link().split("install?")[1]))
    assert payload["name"] == "shadowdesk" and payload["args"] == ARGS


def test_plugin_manifests_are_valid():
    root = Path(__file__).resolve().parent.parent
    res = subprocess.run(
        [sys.executable, "-I", str(root / "scripts" / "check_plugin.py")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stdout + res.stderr
    assert json.loads((root / ".claude-plugin" / "marketplace.json").read_text())["plugins"]
