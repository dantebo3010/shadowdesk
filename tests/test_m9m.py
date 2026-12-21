"""The m9m workflow examples parse, use known node types, and call real commands."""

from __future__ import annotations

import json
import re
import shlex
from pathlib import Path
from typing import Any

import pytest
import typer

from shadowdesk.cli import app

ROOT = Path(__file__).resolve().parents[1] / "integrations" / "m9m"
WORKFLOWS = sorted(ROOT.glob("*.json"))
NODE_TYPES = {
    line.strip()
    for line in (ROOT / "node-types.txt").read_text().splitlines()
    if line.strip() and not line.startswith("#")
}


def _commands() -> dict[str, Any]:
    group = typer.main.get_command(app)
    return dict(group.commands)  # type: ignore[attr-defined]


def _calls(text: str) -> list[list[str]]:
    out = []
    for m in re.finditer(r"shadowdesk ([^;|&]+)", text):
        out.append(shlex.split(m.group(1)))
    return out


def test_workflows_present() -> None:
    names = {p.stem for p in WORKFLOWS}
    assert {"daily-desk", "shadow-session", "end-of-day", "alerts", "approval-request"} <= names


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.stem)
def test_workflow_parses_and_uses_known_nodes(path: Path) -> None:
    wf = json.loads(path.read_text())
    assert wf["nodes"], path
    names = {n["name"] for n in wf["nodes"]}
    for node in wf["nodes"]:
        assert node["type"] in NODE_TYPES, node["type"]
        if "cron" in node["type"].lower() or "schedule" in node["type"].lower():
            assert node["type"] == "n8n-nodes-base.cron"
    for src, outs in wf.get("connections", {}).items():
        assert src in names
        for branch in outs.get("main", []):
            for edge in branch:
                assert edge["node"] in names


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.stem)
def test_commands_exist(path: Path) -> None:
    cmds = _commands()
    wf = json.loads(path.read_text())
    for node in wf["nodes"]:
        text = node.get("parameters", {}).get("command")
        if not text:
            continue
        for argv in _calls(text):
            assert argv[0] in cmds, argv
            opts = {o for p in cmds[argv[0]].params for o in getattr(p, "opts", [])}
            for a in argv[1:]:
                if a.startswith("--"):
                    assert a in opts, (argv[0], a)


def test_webhooks_registered_through_api() -> None:
    for name in ("alerts", "approval-request"):
        wf = json.loads((ROOT / f"{name}.json").read_text())
        hooks = [n for n in wf["nodes"] if n["type"] == "n8n-nodes-base.webhook"]
        assert hooks
        for h in hooks:
            assert "/api/v1/webhooks" in h.get("notes", "")


def test_no_workflow_approves() -> None:
    for path in WORKFLOWS:
        text = path.read_text()
        assert "shadowdesk promote" not in text or "never" in text.lower()
        for node in json.loads(text)["nodes"]:
            cmd = node.get("parameters", {}).get("command", "")
            assert "promote" not in cmd and "--approver" not in cmd
