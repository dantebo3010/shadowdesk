"""Proof records for every agent proposal, in regulog's format.

regulog (https://github.com/esploro-group/regulog) keeps a re-checkable proof
record for each compliance decision. shadowdesk wraps the agent loop's
proposal step so every proposal, and the gate's answer to it, gets one.

When ``regulog-core`` is installed, records are built and written with its
real API, ``regulog_core.make_proof_record`` and ``regulog_core.write_proof``
(``<proofs_dir>/<proof_id>.json``). Otherwise :func:`local_make_record`
writes the same JSON shape. The journal stores each record's ``proof_id`` and
SHA-256, and ``shadowdesk verify`` checks that the files still match.

Two adjustments keep sim deterministic: the ``proof_id`` is derived from the
record content (regulog's default is time plus a random suffix), and
``evaluated_at`` is set to the desk's decision clock (regulog stamps wall
time). Both are listed as upstream gaps in docs/integrations.md.

regulog's own verifier (``ComplianceVerifier``) checks consumer-suitability
rules for advice to clients. It does not apply to trading your own account,
so the verdict in these records is the shadowdesk gate's decision.
"""

from __future__ import annotations

import importlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from shadowdesk import __version__
from shadowdesk.journal import canonical, sha256_text


def local_make_record(
    *,
    inputs: dict[str, Any],
    verdict: dict[str, Any],
    rule_pack_digests: dict[str, str],
    regulog_version: str,
    proof_id: str | None = None,
) -> dict[str, Any]:
    return {
        "proof_id": proof_id,
        "regulog_version": regulog_version,
        "evaluated_at": None,
        "inputs": json.loads(canonical(inputs)),
        "verdict": json.loads(canonical(verdict)),
        "rule_pack_digests": dict(rule_pack_digests),
    }


def local_write_proof(record: dict[str, Any], directory: Path | str) -> Path:
    d = Path(directory)
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{record['proof_id']}.json"
    path.write_text(json.dumps(record, indent=2, sort_keys=True), encoding="utf-8")
    return path


class ProofRecorder:
    def __init__(self, directory: str | Path, *, regulog: Any = None) -> None:
        self.directory = Path(directory)
        mod: Any = regulog
        if mod is None:
            try:
                mod = importlib.import_module("regulog_core")
            except ImportError:
                mod = None
        self._make: Callable[..., dict[str, Any]]
        self._write: Callable[[dict[str, Any], Path | str], Path]
        if mod is not None:
            self._make, self._write, self.engine = (
                mod.make_proof_record,
                mod.write_proof,
                "regulog_core",
            )
        else:
            self._make, self._write, self.engine = (
                local_make_record,
                local_write_proof,
                "shadowdesk-local",
            )

    def record(
        self,
        *,
        inputs: dict[str, Any],
        verdict: dict[str, Any],
        rules_digest: str,
        evaluated_at: str,
    ) -> dict[str, Any]:
        """Write a proof record; return ``{"proof_id", "sha256", "path", "engine"}``."""
        proof_id = (
            "SHADOWDESK-"
            + sha256_text(canonical({"inputs": inputs, "verdict": verdict, "at": evaluated_at}))[
                :20
            ]
        )
        rec = self._make(
            inputs=inputs,
            verdict=verdict,
            rule_pack_digests={"shadowdesk-risk": rules_digest},
            regulog_version=f"shadowdesk-{__version__}",
            proof_id=proof_id,
        )
        rec["evaluated_at"] = evaluated_at
        path = self._write(rec, self.directory)
        return {
            "proof_id": proof_id,
            "sha256": proof_sha256(path),
            "path": path.name,
            "engine": self.engine,
        }


def proof_sha256(path: str | Path) -> str:
    """Hash of a proof file's JSON content (key order and whitespace do not matter)."""
    return sha256_text(canonical(json.loads(Path(path).read_text(encoding="utf-8"))))
