"""`shadowdesk setup` and the stack: pins, verification, the stack desk, doctor."""

from __future__ import annotations

import dataclasses
import hashlib
import importlib.util
import io
import re
import subprocess
import sys
import tarfile
import tomllib
from datetime import date
from pathlib import Path
from typing import Any

import pytest
import yaml

from shadowdesk import stack
from shadowdesk.config import load_config, strategy_names
from shadowdesk.doctor import run_doctor, stack_lines
from shadowdesk.stack import (
    BY_NAME,
    COMPONENTS,
    Asset,
    SetupError,
    install_cargo,
    install_go,
    install_python,
    install_release,
    platform_key,
    probe,
)

ROOT = Path(__file__).resolve().parent.parent


def ok(stdout: str = "") -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess([], 0, stdout, "")


# ------------------------------------------------------------------ pins


def test_every_component_is_pinned():
    for c in COMPONENTS:
        if c.kind in ("python", "cargo", "go") and not c.version:
            assert re.fullmatch(r"[0-9a-f]{40}", c.rev), c.name
            assert c.repo.count("/") == 1
        if c.kind == "release":
            assert c.rev.startswith("v") and c.assets
        for a in c.assets.values():
            assert re.fullmatch(r"[0-9a-f]{64}", a.sha256), (c.name, a.name)
        if c.version:
            assert re.fullmatch(r"\d+(\.\d+)+", c.version)


def test_python_pins_match_pyproject_sources():
    py = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    sources = py["tool"]["uv"]["sources"]
    for c in COMPONENTS:
        if c.kind != "python" or c.version:
            continue
        src = sources[c.dist]
        assert src["git"] == f"https://github.com/{c.repo}", c.name
        assert src["rev"] == c.rev, c.name
        assert src.get("subdirectory", "") == c.subdir, c.name


def test_specs_are_pinned_git_urls():
    spec = BY_NAME["regulog"].spec()
    assert spec == (
        "regulog-core @ git+https://github.com/esploro-group/regulog"
        "@b0fb0da76ccf592eefd9bd69241ffafda7eb833a#subdirectory=packages/regulog-core"
    )
    assert BY_NAME["ccxt"].spec() == "ccxt==4.5.98"


def test_stack_never_asks_for_keys():
    for name in ("stack.py", "stackdesk.py"):
        text = (ROOT / "src" / "shadowdesk" / name).read_text(encoding="utf-8")
        for bad in ("input(", "getpass", "API_KEY", "API_SECRET", "SecretStore", ".secrets"):
            assert bad not in text, (name, bad)


def test_unknown_component_is_refused():
    with pytest.raises(SetupError):
        stack.selected(["sigc", "recurl"])
    assert [c.name for c in stack.selected(["grite"])] == ["grite"]
    assert "sigc" not in {c.name for c in stack.selected(skip=["sigc"])}


# ------------------------------------------------------------------ install


def test_python_components_install_in_one_pinned_command(monkeypatch):
    seen: list[list[str]] = []

    def run(cmd, **kw):
        seen.append(cmd)
        return ok()

    monkeypatch.setattr(stack.shutil, "which", lambda n: "/usr/bin/uv" if n == "uv" else None)
    comps = [BY_NAME["carveout"], BY_NAME["lexcore"], BY_NAME["ccxt"]]
    res = install_python(comps, run=run)
    assert len(seen) == 1
    cmd = seen[0]
    assert cmd[:5] == ["/usr/bin/uv", "pip", "install", "--python", sys.executable]
    assert any("carveout @ git+https://github.com/esploro-group/carveout@ddf543c" in a for a in cmd)
    assert all(r.ok for r in res)


def test_python_too_old_gives_a_fix_hint():
    old = dataclasses.replace(BY_NAME["autoxgb"], min_python=(99, 0))
    res = install_python([old], run=lambda *a, **k: pytest.fail("must not run"))
    assert not res[0].ok and "--python 3.12" in res[0].fix


def fake_tar(member: str, names: tuple[str, ...]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for n in names:
            data = f"#!/bin/sh\necho {n} 9.9.9\n".encode()
            info = tarfile.TarInfo(f"{member}/{n}")
            info.size, info.mode = len(data), 0o755
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def grite_with(data: bytes) -> stack.Component:
    asset = Asset("grite-test.tar.gz", hashlib.sha256(data).hexdigest(), "grite-test")
    return dataclasses.replace(BY_NAME["grite"], assets={platform_key(): asset})


def test_release_is_checked_against_its_pinned_sha256(tmp_path):
    data = fake_tar("grite-test", ("grite", "grite-daemon"))
    comp = grite_with(data)
    urls: list[str] = []

    def fetch(url):
        urls.append(url)
        return data

    res = install_release(comp, tmp_path, fetch=fetch)
    assert res.ok and "verified" in res.detail
    assert urls == [
        "https://github.com/tokenshore/grite/releases/download/v0.5.4/grite-test.tar.gz"
    ]
    assert (tmp_path / "bin" / "grite").is_file() and (tmp_path / "bin" / "grite-daemon").is_file()
    state = stack.read_state(tmp_path)["components"]["grite"]
    assert state["asset_sha256"] == hashlib.sha256(data).hexdigest()


def test_tampered_release_installs_nothing(tmp_path):
    comp = grite_with(fake_tar("grite-test", ("grite", "grite-daemon")))
    with pytest.raises(SetupError, match="does not match"):
        install_release(comp, tmp_path, fetch=lambda url: b"something else")
    assert not (tmp_path / "bin").exists()


def test_m9m_published_checksum_must_agree(tmp_path):
    data = b"m9m binary"
    asset = Asset("m9m-test", hashlib.sha256(data).hexdigest())
    comp = dataclasses.replace(BY_NAME["m9m"], assets={platform_key(): asset})

    def fetch(url):
        return b"0" * 64 + b"  m9m-test\n" if url.endswith(".sha256") else data

    with pytest.raises(SetupError, match="published checksum"):
        install_release(comp, tmp_path, tag="v0.2.1", fetch=fetch)


def test_downloads_only_from_github():
    with pytest.raises(SetupError, match=r"github\.com"):
        stack._fetch("https://example.com/grite.tar.gz")


def test_sigc_without_cargo_says_how(monkeypatch, tmp_path):
    monkeypatch.setattr(stack.shutil, "which", lambda n: None)
    res = install_cargo(BY_NAME["sigc"], tmp_path)
    assert not res.ok and "rustup.rs" in res.fix


def test_sigc_builds_the_pinned_commit(monkeypatch, tmp_path):
    monkeypatch.setattr(stack.shutil, "which", lambda n: "/bin/cargo" if n == "cargo" else None)
    seen: list[list[str]] = []
    res = install_cargo(BY_NAME["sigc"], tmp_path, run=lambda cmd, **kw: seen.append(cmd) or ok())
    assert res.ok
    cmd = seen[0]
    assert cmd[cmd.index("--rev") + 1] == BY_NAME["sigc"].rev
    assert "--locked" in cmd and cmd[cmd.index("--root") + 1] == str(tmp_path)


def test_m9m_builds_the_pinned_commit_with_go(monkeypatch, tmp_path):
    monkeypatch.setattr(stack.shutil, "which", lambda n: "/bin/go" if n == "go" else None)
    seen: list[tuple[list[str], dict[str, Any]]] = []
    res = install_go(BY_NAME["m9m"], tmp_path, run=lambda cmd, **kw: seen.append((cmd, kw)) or ok())
    assert res.ok and "pinned commit" in res.detail
    cmd, kw = seen[0]
    assert cmd == ["/bin/go", "install", f"github.com/neul-labs/m9m/cmd/m9m@{BY_NAME['m9m'].rev}"]
    assert kw["env"]["GOBIN"] == str(tmp_path / "bin")


def test_m9m_without_go_uses_the_checked_release(monkeypatch, tmp_path):
    monkeypatch.setattr(stack.shutil, "which", lambda n: None)
    data = b"m9m binary"
    sha = hashlib.sha256(data).hexdigest()
    comp = dataclasses.replace(BY_NAME["m9m"], assets={platform_key(): Asset("m9m-test", sha)})

    def fetch(url):
        return f"{sha}  m9m-test\n".encode() if url.endswith(".sha256") else data

    res = install_go(comp, tmp_path, fetch=fetch)
    assert res.ok and "v0.2.1" in res.detail and "install Go" in res.detail


def test_changed_binary_is_reported_broken(tmp_path):
    data = fake_tar("grite-test", ("grite", "grite-daemon"))
    install_release(grite_with(data), tmp_path, fetch=lambda url: data)
    assert probe(BY_NAME["grite"], tmp_path).status == "ok"
    (tmp_path / "bin" / "grite").write_text("#!/bin/sh\necho changed\n")
    assert probe(BY_NAME["grite"], tmp_path).status == "broken"


def test_stack_binaries_are_found_before_path(tmp_path):
    exe = tmp_path / "bin" / "sigc"
    exe.parent.mkdir(parents=True)
    exe.write_text("#!/bin/sh\nexit 0\n")
    exe.chmod(0o755)
    assert stack.which("sigc", tmp_path) == str(exe)


# ------------------------------------------------------------------ desk


def test_stack_desk_is_written_offline_and_loads(stack_home, monkeypatch):
    from shadowdesk.stackdesk import prepare_desk

    res = prepare_desk(stack_home, echo=lambda m: None)
    assert res.ok
    cfg = stack_home / "desk" / "stack.yaml"
    names = strategy_names(cfg)
    assert {"crypto-signals", "nifty-put-spread"} <= set(names)
    for n in names:
        c = load_config(cfg, n)
        assert c.raw["carveout"]["enabled"] is True
        assert c.proofs
    assert (stack_home / "desk" / "config.yaml").is_file()  # the user's desk is kept
    assert (stack_home / "desk" / "signals" / "trend.sig").is_file()
    assert len(list((stack_home / "m9m").glob("*.json"))) == 5
    raw = yaml.safe_load(cfg.read_text(encoding="utf-8"))
    assert raw["signoff"]["apply_in"] == ["shadow"]


def test_setup_keeps_an_existing_desk(stack_home):
    from shadowdesk.scaffold import init_desk
    from shadowdesk.stackdesk import prepare_desk

    init_desk(stack_home, today=date(2026, 12, 1))
    mine = stack_home / "desk" / "config.yaml"
    mine.write_text(mine.read_text(encoding="utf-8") + "\n# mine\n", encoding="utf-8")
    prepare_desk(stack_home, echo=lambda m: None)
    assert mine.read_text(encoding="utf-8").endswith("# mine\n")


def test_mcp_default_desk_is_the_stack_desk_after_setup(stack_home, tmp_path, monkeypatch):
    from shadowdesk.cli import default_config
    from shadowdesk.stackdesk import prepare_desk

    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("SHADOWDESK_CONFIG", raising=False)
    assert default_config(None) == stack_home / "desk" / "config.yaml"
    prepare_desk(stack_home, echo=lambda m: None)
    real = importlib.util.find_spec
    # Without the stack's packages (a uvx environment), the starter desk stays the default.
    monkeypatch.setattr(
        importlib.util, "find_spec", lambda n, *a: None if n == "carveout" else real(n, *a)
    )
    assert default_config(None) == stack_home / "desk" / "config.yaml"
    monkeypatch.setattr(
        importlib.util, "find_spec", lambda n, *a: object() if n == "carveout" else real(n, *a)
    )
    assert default_config(None) == stack_home / "desk" / "stack.yaml"


def test_sim_summary_names_inputs_gate_and_checks(stack_home, tmp_path):
    from shadowdesk.report import run_summary
    from shadowdesk.sim import run_sim
    from shadowdesk.stackdesk import prepare_desk

    prepare_desk(stack_home, echo=lambda m: None)
    cfg = load_config(stack_home / "desk" / "stack.yaml", "crypto-signals")
    cfg.raw["carveout"] = {"enabled": False}  # carveout is not installed in the test env
    run = tmp_path / "run"
    res = run_sim(cfg, run)
    lines = run_summary(res.run_dir, 3, "USD")
    text = "\n".join(lines)
    assert "sigc signal trend" in text and "event calendar (3 events)" in text
    assert "risk gate:" in text and "proof records" in text

    ocfg = load_config(stack_home / "desk" / "stack.yaml", "nifty-put-spread")
    ores = run_sim(ocfg, tmp_path / "opt")
    otext = "\n".join(run_summary(ores.run_dir, None, "USD"))
    assert "first options proposal: bull_put NIFTY" in otext and "gate: accept" in otext


# ------------------------------------------------------------------ doctor


def test_doctor_reports_every_component(stack_home):
    res = run_doctor(stack=True)
    rows = res["stack"]["components"]
    assert [r["component"] for r in rows] == [c.name for c in COMPONENTS]
    assert {r["status"] for r in rows} <= {"ok", "warn", "missing", "broken"}
    for r in rows:
        if r["status"] != "ok":
            assert r["fix"], r
    text = "\n".join(stack_lines(res["stack"]))
    assert "regulus" in text and "stack:" in text and "fix: shadowdesk setup" in text


def test_doctor_without_stack_is_unchanged():
    assert "stack" not in run_doctor()


# ------------------------------------------------------------------ regllm, mcp


def test_export_regllm_writes_provision_files(tmp_path):
    from shadowdesk.integrations.lexcore import pin_provision
    from shadowdesk.integrations.regllm import export_pins
    from shadowdesk.knowledge import KnowledgeBase

    text = "No person shall engage in or attempt to engage in market manipulation."
    sha = hashlib.sha256(" ".join(text.split()).encode()).hexdigest()
    rec = {
        "sha256": sha,
        "heading": "Prohibition of market manipulation",
        "as_of": "2024-01-09",
        "licence": "EUR-Lex-reuse",
        "source_url": "https://eur-lex.europa.eu/x",
        "store_text": True,
        "text": text,
    }
    kb = KnowledgeBase(tmp_path / "kb")
    for pid in ("eurlex:32023R1114:art91(1)", "eurlex:32023R1114:art89(1)"):
        pin = pin_provision(pid, runner=lambda _p: rec)
        m = pin["meta"]
        kb.write(
            kind="artefact",
            title=m["title"],
            body=pin["body"] + (" edited" if "art89" in pid else ""),
            author="human:solo",
            artefact=m["artefact"],
            item_id=m["id"],
            extra={k: v for k, v in m.items() if k not in ("id", "kind", "title", "artefact")},
        )
    res = export_pins(kb, tmp_path / "out")
    assert res["written"] == ["eurlex-32023R1114-art91-1.md"]
    assert "does not match" in next(iter(res["skipped"].values()))
    body = (tmp_path / "out" / "eurlex-32023R1114-art91-1.md").read_text(encoding="utf-8")
    fm = yaml.safe_load(body.split("---")[1])
    assert fm["provision_id"] == "eurlex:32023R1114:art91(1)" and fm["jurisdiction"] == "EU"
    # Only regllm's Provision fields (its schema refuses unknown ones).
    assert set(fm) <= {
        "jurisdiction",
        "regulator",
        "instrument",
        "provision_id",
        "title",
        "source_url",
        "source_licence",
        "retrieved_at",
        "position",
        "language",
        "translation",
    }
    assert body.rstrip().endswith("market manipulation.")


def test_list_tools_over_real_stdio(desk):
    from shadowdesk.mcp_server import list_tools_over_stdio

    tools = list_tools_over_stdio(desk, "crypto-momentum")
    names = {t["name"] for t in tools}
    assert len(tools) == 13 and "propose_orders" in names
    words = ("submit", "cancel", "execute", "place", "send_order", "withdraw")
    assert not [n for n in names if any(w in n for w in words)]
    assert {t["kind"] for t in tools} == {"read", "propose", "tour"}


def test_python_commands_are_linked_next_to_the_binaries(tmp_path, monkeypatch):
    env = tmp_path / "env" / "bin"
    env.mkdir(parents=True)
    (env / "python").write_text("")
    (env / "regllm").write_text("#!/bin/sh\n")
    monkeypatch.setattr(stack.sys, "executable", str(env / "python"))
    linked = stack.link_python_bins(tmp_path / "home", [BY_NAME["regllm"], BY_NAME["lexcore"]])
    assert linked == ["regllm"]
    assert (tmp_path / "home" / "bin" / "regllm").resolve() == (env / "regllm").resolve()
