import subprocess
import sys

import pytest

from shadowdesk import doctor
from shadowdesk.doctor import secrets_file_checks


def _secrets(tmp_path, mode=0o600):
    path = tmp_path / ".shadowdesk.secrets"
    path.write_text("KEY=value", encoding="utf-8")
    path.chmod(mode)
    return path


def _git(monkeypatch, returncode):
    def run(argv, **kwargs):
        assert argv[:3] == ["git", "check-ignore", "-q"]
        return subprocess.CompletedProcess(argv, returncode)

    monkeypatch.setattr(doctor.subprocess, "run", run)


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes")
def test_warns_when_not_ignored_and_mode_too_open(tmp_path, monkeypatch):
    _git(monkeypatch, 1)
    checks = secrets_file_checks(_secrets(tmp_path, 0o644))
    assert [c["ok"] for c in checks] == [False, False]
    assert "not git-ignored" in checks[0]["detail"]
    assert "0644" in checks[1]["detail"]


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes")
def test_ok_when_ignored_and_mode_0600(tmp_path, monkeypatch):
    _git(monkeypatch, 0)
    checks = secrets_file_checks(_secrets(tmp_path))
    assert [c["ok"] for c in checks] == [True, True]
    assert "0600" in checks[1]["detail"]


def test_skips_git_check_outside_a_work_tree(tmp_path, monkeypatch):
    _git(monkeypatch, 128)
    checks = secrets_file_checks(_secrets(tmp_path))
    assert checks[0]["ok"] is True
    assert "skipped" in checks[0]["detail"]


def test_skips_git_check_when_git_unavailable(tmp_path, monkeypatch):
    def run(argv, **kwargs):
        raise FileNotFoundError("git")

    monkeypatch.setattr(doctor.subprocess, "run", run)
    checks = secrets_file_checks(_secrets(tmp_path))
    assert checks[0]["ok"] is True
    assert "skipped" in checks[0]["detail"]


def test_skips_mode_check_on_windows(tmp_path, monkeypatch):
    _git(monkeypatch, 0)
    monkeypatch.setattr(doctor.sys, "platform", "win32")
    checks = secrets_file_checks(_secrets(tmp_path, 0o644))
    assert checks[1]["ok"] is True
    assert checks[1]["detail"] == "skipped on Windows"
