from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from shadowdesk.scaffold import init_desk


@pytest.fixture
def desk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A starter desk (synthetic data) in a temp dir; cwd is the temp dir."""
    monkeypatch.chdir(tmp_path)
    init_desk(tmp_path, today=date(2026, 12, 1))
    return tmp_path / "desk" / "config.yaml"


@pytest.fixture(autouse=True)
def stack_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Keep every test away from the real ~/.shadowdesk."""
    home = tmp_path / "sdhome"
    monkeypatch.setenv("SHADOWDESK_HOME", str(home))
    return home
