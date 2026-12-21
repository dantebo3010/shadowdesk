"""The bundled examples run offline on synthetic data and verify."""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from shadowdesk.cli import app

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


@pytest.mark.parametrize("name", ["crypto-momentum", "nse-equity"])
def test_example_sim_and_verify(name: str, tmp_path: Path) -> None:
    runner = CliRunner()
    out = tmp_path / name
    r = runner.invoke(app, ["sim", str(EXAMPLES / name / "desk.yaml"), "--out", str(out)])
    assert r.exit_code == 0, r.output
    v = runner.invoke(app, ["verify", str(out)])
    assert v.exit_code == 0, v.output
    if name == "nse-equity":
        text = (out / "journal.jsonl").read_text()
        assert '"order_type":"market"' not in text
