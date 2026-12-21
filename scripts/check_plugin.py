"""Check the agent plugin files: manifests parse, names agree, skills and commands are valid.

Run with: python -I scripts/check_plugin.py  (exit 1 on any problem)
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = "git+https://github.com/esploro-group/shadowdesk"
problems: list[str] = []


def load(rel: str) -> dict:
    try:
        return json.loads((ROOT / rel).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        problems.append(f"{rel}: {exc}")
        return {}


def frontmatter(path: Path) -> dict[str, str]:
    m = re.match(r"\A---\n(.*?)\n---\n", path.read_text(encoding="utf-8"), re.S)
    if not m:
        problems.append(f"{path.relative_to(ROOT)}: no front matter")
        return {}
    out = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            out[k.strip()] = v.strip()
    return out


plugin = load(".claude-plugin/plugin.json")
market = load(".claude-plugin/marketplace.json")
mcp = load(".mcp.json")
gemini = load("gemini-extension.json")

if plugin.get("name") != "shadowdesk":
    problems.append("plugin.json: name must be shadowdesk")
for key in ("name", "owner", "plugins"):
    if key not in market:
        problems.append(f"marketplace.json: missing {key}")
entries = market.get("plugins") or []
if not any(p.get("name") == plugin.get("name") and p.get("source") == "./" for p in entries):
    problems.append("marketplace.json: needs an entry for the plugin with source './'")

for label, doc in ((".mcp.json", mcp), ("gemini-extension.json", gemini)):
    srv = (doc.get("mcpServers") or {}).get("shadowdesk") or {}
    if srv.get("command") != "uvx" or srv.get("args") != ["--from", REPO, "shadowdesk", "mcp"]:
        problems.append(f"{label}: the shadowdesk server must run uvx --from {REPO} shadowdesk mcp")
if gemini.get("name") != "shadowdesk" or not gemini.get("version"):
    problems.append("gemini-extension.json: needs name shadowdesk and a version")

skills = sorted((ROOT / "skills").glob("*/SKILL.md"))
if len(skills) < 5:
    problems.append(f"expected at least 5 skills, found {len(skills)}")
for s in skills:
    fm = frontmatter(s)
    if fm.get("name") != s.parent.name:
        problems.append(f"{s.relative_to(ROOT)}: name must match its folder")
    if len(fm.get("description", "")) < 40:
        problems.append(f"{s.relative_to(ROOT)}: description too short")
for c in sorted((ROOT / "commands").glob("*.md")):
    if not frontmatter(c).get("description"):
        problems.append(f"{c.relative_to(ROOT)}: needs a description")
for f in ("AGENTS.md", "CLAUDE.md"):
    if not (ROOT / f).is_file():
        problems.append(f"missing {f}")

if problems:
    print("\n".join(f"FAIL {p}" for p in problems))
    sys.exit(1)
print(f"plugin ok: {len(skills)} skills, {len(list((ROOT / 'commands').glob('*.md')))} commands")
