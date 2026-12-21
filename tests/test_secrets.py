import json
import logging
from datetime import UTC, datetime

from shadowdesk.journal import Journal
from shadowdesk.secrets import SecretStore, install_log_redaction, register_secret


def test_secrets_never_reach_the_journal_or_logs(tmp_path, caplog):
    store = SecretStore(tmp_path / "none", env={"SHADOWDESK_X_API_KEY": "sk-live-abc123XYZ"})
    key = store.get("SHADOWDESK_X_API_KEY")
    assert "sk-live" not in repr(key)
    register_secret(key.reveal())
    j = Journal(tmp_path / "j.jsonl")
    j.append(
        "note",
        {"api_key": "sk-live-abc123XYZ", "msg": "token sk-live-abc123XYZ here"},
        datetime(2024, 1, 1, tzinfo=UTC),
        actor="system:test",
    )
    assert "sk-live-abc123XYZ" not in j.path.read_text()
    rec = json.loads(j.path.read_text())
    assert rec["data"]["api_key"] != "sk-live-abc123XYZ"
    log = logging.getLogger("shadowdesk.test")
    install_log_redaction(log)
    with caplog.at_level(logging.INFO, logger="shadowdesk.test"):
        log.info("connecting with %s", "sk-live-abc123XYZ")
    assert "sk-live-abc123XYZ" not in caplog.text
