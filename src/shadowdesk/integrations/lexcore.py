"""Pin lexcore provisions as knowledge items (``shadowdesk kb pin-lexcore``).

Runs ``lexcore show ID --json`` (install lexcore with
``uv tool install git+https://github.com/esploro-group/lexcore``) and writes a
draft ``artefact`` item of type ``lexcore-pin`` holding the provision id, its
upstream hash (``lexcore-sha256:<hex>``, SHA-256 of the whitespace-collapsed
text), ``as_of``, licence and source URL. The verbatim text is stored only
when lexcore says ``store_text`` is true.

Cite **leaf** ids such as ``eurlex:32023R1114:art89(1)``. Article-level
container rows carry the hash of empty text (``e3b0c442...``); shadowdesk
refuses to pin those.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from collections.abc import Callable
from typing import Any

EMPTY_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


class LexcoreError(ValueError):
    pass


def _run_lexcore(provision_id: str) -> dict[str, Any]:
    exe = shutil.which("lexcore")
    if exe is None:
        raise LexcoreError(
            "lexcore is not installed: uv tool install git+https://github.com/esploro-group/lexcore"
        )
    res = subprocess.run(
        [exe, "show", provision_id, "--json"],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if res.returncode != 0:
        raise LexcoreError(f"lexcore show {provision_id} failed: {res.stderr.strip()[:300]}")
    out: dict[str, Any] = json.loads(res.stdout)
    return out


def item_id_for(provision_id: str) -> str:
    return "lexcore-" + re.sub(r"[^a-z0-9]+", "-", provision_id.lower()).strip("-")


def pin_provision(
    provision_id: str, *, runner: Callable[[str], dict[str, Any]] = _run_lexcore
) -> dict[str, Any]:
    """Front matter and body for a lexcore pin. Refuses empty-hash container ids."""
    rec = runner(provision_id)
    sha = str(rec.get("sha256") or "")
    if not sha:
        raise LexcoreError(f"{provision_id}: lexcore returned no sha256")
    if sha == EMPTY_SHA256:
        raise LexcoreError(
            f"{provision_id} is a container row (hash of empty text); pin a leaf id such as "
            f"{provision_id}(1)"
        )
    meta = {
        "id": item_id_for(provision_id),
        "kind": "artefact",
        "title": f"{provision_id}: {rec.get('heading') or 'provision'}",
        "artefact": {
            "type": "lexcore-pin",
            "provision": provision_id,
            "sha256": sha,
            "upstream_hash": f"lexcore-sha256:{sha}",
        },
        "as_of": rec.get("as_of"),
        "licence": rec.get("licence"),
        "source_url": rec.get("source_url"),
        "jurisdiction": rec.get("jurisdiction"),
    }
    body = (
        (rec.get("text") or "")
        if rec.get("store_text")
        else ("Text not stored (licence); see the source URL.")
    )
    return {"meta": meta, "body": str(body)}
