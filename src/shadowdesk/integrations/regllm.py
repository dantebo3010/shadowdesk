"""Export the desk's pinned regulation for regllm (``shadowdesk kb export-regllm``).

regllm (https://github.com/esploro-group/regllm) turns regulation text into
source-traceable training and test records. Its input is a directory of
provision files: Markdown with YAML front matter (``jurisdiction``,
``regulator``, ``instrument``, ``provision_id``, ``title``, ``source_url``,
``source_licence``, ``retrieved_at``) and the provision text as the body.

shadowdesk writes one such file per lexcore pin in the knowledge base, so a
team can build records for exactly the provisions its desk cites. A pin is
exported only when lexcore stored its text (its licence allows it); the
text's SHA-256 is checked against the pin first, so an edited pin is refused.
Only fields regllm's schema knows are written; regllm hashes the text itself.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

import yaml

from shadowdesk.knowledge import KnowledgeBase

REGULATORS = {"eurlex": ("EU", "European Union"), "ecfr": ("US", "SEC")}


def _collapsed_sha256(text: str) -> str:
    """lexcore's provision hash: SHA-256 of the whitespace-collapsed text."""
    return hashlib.sha256(" ".join(text.split()).encode("utf-8")).hexdigest()


def provision_file(meta: dict[str, Any], body: str) -> str:
    art = meta.get("artefact") or {}
    pid = str(art.get("provision", ""))
    source = pid.split(":", 1)[0]
    jurisdiction, regulator = REGULATORS.get(
        source, (str(meta.get("jurisdiction") or "").upper() or "unknown", source or "unknown")
    )
    instrument = pid.split(":")[1] if pid.count(":") >= 2 else pid
    title = str(meta.get("title", pid)).split(": ", 1)[-1]
    front = {
        "jurisdiction": jurisdiction,
        "regulator": regulator,
        "instrument": instrument,
        "provision_id": pid,
        "title": title,
        "source_url": meta.get("source_url"),
        "source_licence": meta.get("licence"),
        "retrieved_at": str(meta.get("as_of") or ""),
        "language": "en",
    }
    fm = yaml.safe_dump(front, sort_keys=False, allow_unicode=True).strip()
    return f"---\n{fm}\n---\n{body.strip()}\n"


def export_pins(kb: KnowledgeBase, out: Path) -> dict[str, Any]:
    out.mkdir(parents=True, exist_ok=True)
    written: list[str] = []
    skipped: dict[str, str] = {}
    for item in kb.items().values():
        art = item.meta.get("artefact") or {}
        if not isinstance(art, dict) or art.get("type") != "lexcore-pin":
            continue
        body = item.body.strip()
        if not body or body.startswith("Text not stored"):
            skipped[item.id] = "lexcore does not store this text (licence)"
            continue
        if _collapsed_sha256(body) != art.get("sha256"):
            skipped[item.id] = "text does not match the pinned sha256"
            continue
        name = re.sub(r"[^A-Za-z0-9]+", "-", str(art.get("provision"))).strip("-") + ".md"
        (out / name).write_text(provision_file(item.meta, body), encoding="utf-8")
        written.append(name)
    return {"written": sorted(written), "skipped": skipped}
