"""``shadowdesk verify``: check a run's journal chain and the files it points to."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from shadowdesk.integrations.regulog import proof_sha256
from shadowdesk.journal import read_journal, sha256_text, verify_journal


def verify_run(target: str | Path) -> dict[str, Any]:
    """Verify ``journal.jsonl`` and every proof and snapshot file it references."""
    t = Path(target)
    jpath = t / "journal.jsonl" if t.is_dir() else t
    run = jpath.parent
    chain = verify_journal(jpath)
    problems: list[str] = []
    proofs = snapshots = 0
    if chain.ok:
        for rec in read_journal(jpath):
            if rec.kind == "proof":
                proofs += 1
                path = run / "proofs" / str(rec.data["path"])
                if not path.is_file():
                    problems.append(f"seq {rec.seq}: proof file {path.name} is missing")
                elif proof_sha256(path) != rec.data["sha256"]:
                    problems.append(f"seq {rec.seq}: proof file {path.name} was changed")
            elif rec.kind == "snapshot" and rec.data.get("file"):
                snapshots += 1
                path = run / str(rec.data["file"])
                if not path.is_file():
                    problems.append(f"seq {rec.seq}: snapshot {path.name} is missing")
                elif sha256_text(path.read_text(encoding="utf-8")) != rec.data["sha256"]:
                    problems.append(f"seq {rec.seq}: snapshot {path.name} was changed")
    return {
        "ok": chain.ok and not problems,
        "journal": chain.to_dict(),
        "proofs_checked": proofs,
        "snapshots_checked": snapshots,
        "problems": problems,
    }
