import hashlib
import json
from datetime import UTC, datetime

import pytest

from shadowdesk.journal import Journal, JournalError, canonical, verify_journal

T = datetime(2024, 1, 1, tzinfo=UTC)


def test_chain_verifies_and_detects_tampering(tmp_path):
    j = Journal(tmp_path / "j.jsonl")
    j.append("note", {"x": 1.5}, T, actor="human:alice")
    j.append("note", {"x": 2}, T, actor="agent:claude")
    assert verify_journal(j.path).ok
    lines = j.path.read_text().splitlines()
    rec = json.loads(lines[0])
    rec["data"]["x"] = 9
    lines[0] = json.dumps(rec)
    j.path.write_text("\n".join(lines) + "\n")
    res = verify_journal(j.path)
    assert not res.ok and res.line == 1


def test_actor_is_required(tmp_path):
    with pytest.raises(JournalError):
        Journal(tmp_path / "j.jsonl").append("note", {}, T, actor="nobody")


def test_regulus_chain_form_can_be_checked_independently(tmp_path):
    """sha256(prev | canonical_json(event)), genesis 64 zeros: a third-party check."""
    j = Journal(tmp_path / "j.jsonl")
    for i in range(3):
        j.append("note", {"i": i, "w": 1.0}, T, actor="system:test")
    prev = "0" * 64
    for line in j.path.read_text().splitlines():
        r = json.loads(line)
        event = {k: r[k] for k in ("seq", "ts", "kind", "actor", "data")}
        body = json.dumps(event, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        assert r["prev"] == prev
        assert hashlib.sha256((prev + "|" + body).encode()).hexdigest() == r["hash"]
        prev = r["hash"]


def test_canonical_writes_integral_floats_as_integers():
    assert canonical({"b": 1.0, "a": 0.1}) == '{"a":0.1,"b":1}'
