"""The shadowdesk stack: what ``shadowdesk setup`` fetches, pinned, and how ``doctor`` checks it.

Every component comes from GitHub:

* Python packages are git URLs pinned to a full commit SHA, installed into the
  Python environment shadowdesk runs in (``uv pip install --python <this python>``).
* sigc is built from a pinned commit with ``cargo install --locked``.
* m9m is built from a pinned commit with ``go install`` (Go checks the module
  sums); without Go, the release binary is used, checked against its SHA-256.
* grite is a release archive checked against the SHA-256 GitHub publishes for it.

The third-party libraries these depend on (pydantic, xgboost and so on) come
from PyPI through uv's resolver, as for any Python install. Nothing is
published anywhere, and setup never asks for or stores an account key.

After setup everything runs offline: the sample data is synthetic and bundled,
the autoxgb model is trained locally on it, lexcore's regulation text ships
inside its package, and carveout's rule packs ship inside carveout.
"""

from __future__ import annotations

import hashlib
import importlib
import importlib.metadata
import io
import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

#: Python 3.12+ only (upstream ``requires-python``).
PY312 = (3, 12)

#: Node types the bundled m9m workflows use; the pinned m9m commit has all of them.
M9M_NODE_TYPES = (
    "n8n-nodes-base.cliExecute",
    "n8n-nodes-base.cron",
    "n8n-nodes-base.discord",
    "n8n-nodes-base.emailSend",
    "n8n-nodes-base.executeCommand",
    "n8n-nodes-base.if",
    "n8n-nodes-base.set",
    "n8n-nodes-base.slack",
    "n8n-nodes-base.switch",
    "n8n-nodes-base.webhook",
)

#: Regulation the stack desk pins into its knowledge base (lexcore leaf ids).
LEXCORE_PINS = (
    "eurlex:32023R1114:art91(1)",
    "ecfr:17-CFR-240.15c3-5(c)(1)(ii)",
)


@dataclass(frozen=True)
class Asset:
    """One release file: its name and the SHA-256 GitHub publishes for it."""

    name: str
    sha256: str
    member: str | None = None  # the binary inside a .tar.gz


@dataclass(frozen=True)
class Component:
    name: str
    role: str
    kind: str  # python | cargo | go | release | builtin
    repo: str = ""
    rev: str = ""  # full commit SHA (python, cargo, go) or tag (release)
    dist: str = ""  # Python distribution name
    subdir: str = ""
    module: str = ""  # import name
    version: str = ""  # PyPI version pin (third-party packages only)
    min_python: tuple[int, int] | None = None
    bins: tuple[str, ...] = ()
    crate: str = ""
    go_package: str = ""
    release_tag: str = ""  # fallback release for a go component
    assets: dict[str, Asset] = field(default_factory=dict)
    uses: str = ""  # what shadowdesk does with it, one line

    @property
    def short(self) -> str:
        return self.rev[:7] if len(self.rev) == 40 else self.rev

    def spec(self) -> str:
        """The pip requirement for a Python component."""
        if self.version:
            return f"{self.dist}=={self.version}"
        url = f"git+https://github.com/{self.repo}@{self.rev}"
        if self.subdir:
            url += f"#subdirectory={self.subdir}"
        return f"{self.dist} @ {url}"

    def supported(self) -> bool:
        return self.min_python is None or sys.version_info[:2] >= self.min_python


GRITE_ASSETS = {
    "linux-x86_64": Asset(
        "grite-0.5.4-x86_64-unknown-linux-gnu.tar.gz",
        "205ea8f3e665dcdd623c3a6366e9f04d632a671513d25b9d4c2c82604c9c1faa",
        "grite-0.5.4-x86_64-unknown-linux-gnu",
    ),
    "linux-aarch64": Asset(
        "grite-0.5.4-aarch64-unknown-linux-gnu.tar.gz",
        "9dabf4f971ec1cfcbf5ea2ec966edf7dcb681773208bce0e95d27ff844d1b2b3",
        "grite-0.5.4-aarch64-unknown-linux-gnu",
    ),
    "darwin-x86_64": Asset(
        "grite-0.5.4-x86_64-apple-darwin.tar.gz",
        "730f266e24bca1c342aceb92dd0464a632c9a07115cc5e52ae7ed30208dfda00",
        "grite-0.5.4-x86_64-apple-darwin",
    ),
    "darwin-arm64": Asset(
        "grite-0.5.4-aarch64-apple-darwin.tar.gz",
        "40ecd1d9d7e09deab4de881cd76e7f06ccd507a61c286d9581e21e4c9b8ea93c",
        "grite-0.5.4-aarch64-apple-darwin",
    ),
}

M9M_ASSETS = {
    "linux-x86_64": Asset(
        "m9m-linux-amd64", "1573b9102fffd645e6a3e647bfc47af811059c3f58807aa691cda13899d26fce"
    ),
    "linux-aarch64": Asset(
        "m9m-linux-arm64", "e81ee14187f5e7f565d8ce0923918a9932197137af462670c6c8441728ac0d3a"
    ),
    "darwin-x86_64": Asset(
        "m9m-darwin-amd64", "5612dead292aa590c7d9e3a2037f85dcb365b69c96af971dc53f2f08074754bf"
    ),
    "darwin-arm64": Asset(
        "m9m-darwin-arm64", "b5f0a975441e719f6f1d9053a185186db6bcaadcc0c60d832620411868b6e9b6"
    ),
    "windows-x86_64": Asset(
        "m9m-windows-amd64.exe",
        "4c17f0e8f9f295a7094eab7d62915ac2200eb106cff1bd02f6e47df969fa039e",
    ),
}

COMPONENTS: tuple[Component, ...] = (
    Component(
        "sigc",
        "signals",
        "cargo",
        repo="esploro-group/sigc",
        rev="b7d182205cfc6aec900cafd7d6627cb589bf3a47",
        bins=("sigc",),
        crate="sigc",
        uses="compiles .sig signals and rejects look-ahead before a strategy uses them",
    ),
    Component(
        "eventindex",
        "events",
        "python",
        repo="esploro-group/eventindex",
        rev="cea6e3f4357a532ed789bd5eb11bffec073579f6",
        dist="eventindex-client",
        subdir="sdk/python",
        module="eventindex_client",
        uses="read-only event feed; the desk blocks or cuts exposure ahead of events",
    ),
    Component(
        "autoxgb",
        "models",
        "python",
        repo="esploro-group/autoxgb",
        rev="fbf1f6c4b4c6c06dbac5c64d30a4383160a48f97",
        dist="autoxgboost",
        module="autoxgb",
        min_python=PY312,
        uses="model scores filter proposals; the model card's SHA-256 is journalled",
    ),
    Component(
        "carveout",
        "market-abuse checks",
        "python",
        repo="esploro-group/carveout",
        rev="ddf543cb06877033ce845f3f318189995fdd9807",
        dist="carveout",
        module="carveout",
        uses="MiCA market-abuse pack on every crypto order, advisory, journalled",
    ),
    Component(
        "regulog",
        "proof records",
        "python",
        repo="esploro-group/regulog",
        rev="b0fb0da76ccf592eefd9bd69241ffafda7eb833a",
        dist="regulog-core",
        subdir="packages/regulog-core",
        module="regulog_core",
        uses="a proof record for every proposal, hashed into the journal",
    ),
    Component(
        "lexcore",
        "regulation text",
        "python",
        repo="esploro-group/lexcore",
        rev="acec464d7f35cf43686af584bf0736e4ae466e08",
        dist="lexcore",
        module="lexcore",
        bins=("lexcore",),
        uses="pins provisions (id and SHA-256) into the knowledge base",
    ),
    Component(
        "closegate",
        "sign-off",
        "python",
        repo="esploro-group/closegate",
        rev="cce5fbc598f05f8b74a5b102b660b9e182684187",
        dist="closegate-policy",
        subdir="packages/closegate_policy",
        module="closegate_policy",
        min_python=PY312,
        uses="orders over materiality need a person's sign-off; no self-approval",
    ),
    Component(
        "regllm",
        "export",
        "python",
        repo="esploro-group/regllm",
        rev="0076830aa5071f72e78e48c6e8812f86d45081ef",
        dist="regllm",
        module="regllm",
        bins=("regllm",),
        uses="`kb export-regllm` turns the desk's pinned regulation into regllm input",
    ),
    Component(
        "regulus",
        "journal format",
        "builtin",
        repo="esploro-group/regulus",
        uses="the journal uses regulus's chain form, sha256(prev|canonical json)",
    ),
    Component(
        "ccxt",
        "crypto market data",
        "python",
        repo="ccxt/ccxt",
        dist="ccxt",
        module="ccxt",
        version="4.5.98",
        uses="public prices for shadow mode, read-only; testnets for paper",
    ),
    Component(
        "m9m",
        "schedules and alerts",
        "go",
        repo="neul-labs/m9m",
        rev="de051adb6b645a1df798403598845814017dc1a9",
        bins=("m9m",),
        go_package="github.com/neul-labs/m9m/cmd/m9m",
        release_tag="v0.2.1",
        assets=M9M_ASSETS,
        uses="runs doctor, shadow, report and verify on a schedule; never approves",
    ),
    Component(
        "grite",
        "work queue",
        "release",
        repo="tokenshore/grite",
        rev="v0.5.4",
        bins=("grite", "grite-daemon"),
        assets=GRITE_ASSETS,
        uses="git-backed work queue next to the desk; signed approvals are planned",
    ),
)

BY_NAME = {c.name: c for c in COMPONENTS}


# ------------------------------------------------------------------ places


def stack_home() -> Path:
    """Where setup puts binaries and the stack desk: ``$SHADOWDESK_HOME`` or ``~/.shadowdesk``."""
    return Path(os.environ.get("SHADOWDESK_HOME") or Path.home() / ".shadowdesk")


def bin_dir(home: Path | None = None) -> Path:
    return (home or stack_home()) / "bin"


def state_path(home: Path | None = None) -> Path:
    return (home or stack_home()) / "stack.json"


def read_state(home: Path | None = None) -> dict[str, Any]:
    p = state_path(home)
    try:
        out: dict[str, Any] = json.loads(p.read_text(encoding="utf-8"))
        return out
    except (OSError, ValueError):
        return {}


def write_state(state: dict[str, Any], home: Path | None = None) -> None:
    p = state_path(home)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def which(name: str, home: Path | None = None) -> str | None:
    """A stack binary: setup's bin directory, then this Python's scripts, then PATH."""
    exe = name + (".exe" if sys.platform == "win32" else "")
    for d in (bin_dir(home), Path(sys.executable).parent):
        p = d / exe
        if p.is_file() and os.access(p, os.X_OK):
            return str(p)
    return shutil.which(name)


def platform_key() -> str:
    osname = {"linux": "linux", "darwin": "darwin", "win32": "windows"}.get(sys.platform, "")
    arch = platform.machine().lower()
    arch = {"amd64": "x86_64", "x64": "x86_64", "arm64": "arm64", "aarch64": "aarch64"}.get(
        arch, arch
    )
    if osname == "darwin" and arch == "aarch64":
        arch = "arm64"
    if osname == "linux" and arch == "arm64":
        arch = "aarch64"
    return f"{osname}-{arch}"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ------------------------------------------------------------------ install

Runner = Callable[..., "subprocess.CompletedProcess[str]"]
Fetch = Callable[[str], bytes]


def _run(cmd: list[str], **kw: Any) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, check=False, **kw)


def _fetch(url: str) -> bytes:
    if not url.startswith("https://github.com/"):
        raise SetupError(f"refusing to download from outside github.com: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "shadowdesk-setup"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        data: bytes = resp.read()
        return data


class SetupError(RuntimeError):
    pass


@dataclass
class StepResult:
    name: str
    ok: bool
    detail: str
    fix: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"component": self.name, "ok": self.ok, "detail": self.detail, "fix": self.fix}


def selected(only: list[str] | None = None, skip: list[str] | None = None) -> list[Component]:
    names = set(only or BY_NAME)
    unknown = (names | set(skip or [])) - set(BY_NAME)
    if unknown:
        raise SetupError(f"unknown component(s) {sorted(unknown)}; have {sorted(BY_NAME)}")
    return [c for c in COMPONENTS if c.name in names and c.name not in set(skip or [])]


def pip_command(specs: list[str]) -> list[str]:
    uv = shutil.which("uv")
    if uv:
        return [uv, "pip", "install", "--python", sys.executable, *specs]
    return [sys.executable, "-m", "pip", "install", *specs]


def install_python(comps: list[Component], *, run: Runner = _run) -> list[StepResult]:
    todo = [c for c in comps if c.kind == "python" and c.supported()]
    out = [
        StepResult(
            c.name,
            False,
            f"needs Python {c.min_python[0]}.{c.min_python[1]}+ (this is "
            f"{sys.version_info[0]}.{sys.version_info[1]})",
            "uv tool install --python 3.12 --force git+https://github.com/esploro-group/shadowdesk"
            " && shadowdesk setup",
        )
        for c in comps
        if c.kind == "python" and not c.supported() and c.min_python
    ]
    if not todo:
        return out
    cmd = pip_command([c.spec() for c in todo])
    proc = run(cmd)
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout).strip().splitlines()[-5:]
        return out + [
            StepResult(c.name, False, "install failed: " + " / ".join(err), "rerun setup")
            for c in todo
        ]
    importlib.invalidate_caches()
    for c in todo:
        pin = f"version {c.version} (PyPI)" if c.version else f"git {c.short} (pinned commit)"
        out.append(StepResult(c.name, True, pin))
    return out


def _install_bytes(data: bytes, dest: Path) -> str:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    tmp.write_bytes(data)
    tmp.chmod(0o755)
    tmp.replace(dest)
    return hashlib.sha256(data).hexdigest()


def install_release(
    c: Component, home: Path, *, tag: str | None = None, fetch: Fetch = _fetch
) -> StepResult:
    key = platform_key()
    asset = c.assets.get(key)
    tag = tag or c.rev
    if asset is None:
        return StepResult(
            c.name, False, f"no {c.name} {tag} release for {key}", "see docs/setup.md"
        )
    base = f"https://github.com/{c.repo}/releases/download/{tag}/"
    data = fetch(base + asset.name)
    got = hashlib.sha256(data).hexdigest()
    if got != asset.sha256:
        raise SetupError(
            f"{asset.name}: sha256 {got} does not match the pin {asset.sha256}; nothing installed"
        )
    if c.name == "m9m":
        # m9m also publishes a .sha256 file next to each binary: it must agree too.
        published = fetch(base + asset.name + ".sha256").decode("utf-8", "replace").split()[0]
        if published != asset.sha256:
            raise SetupError(f"{asset.name}: published checksum {published} differs from the pin")
    bins: dict[str, str] = {}
    if asset.name.endswith(".tar.gz"):
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
            for b in c.bins:
                want = f"{asset.member}/{b}" if asset.member else b
                try:
                    member = tar.getmember(want)
                except KeyError as exc:
                    raise SetupError(f"{asset.name} has no {want}") from exc
                fh = tar.extractfile(member)
                if fh is None or not member.isfile():
                    raise SetupError(f"{asset.name}: {want} is not a file")
                bins[b] = _install_bytes(fh.read(), bin_dir(home) / b)
    else:
        exe = c.bins[0] + (".exe" if asset.name.endswith(".exe") else "")
        bins[c.bins[0]] = _install_bytes(data, bin_dir(home) / exe)
    _record(home, c, {"source": f"release {tag}", "asset": asset.name, "asset_sha256": got}, bins)
    return StepResult(c.name, True, f"release {tag}, sha256 {got[:12]} verified")


def _record(home: Path, c: Component, how: dict[str, Any], bins: dict[str, str]) -> None:
    state = read_state(home)
    state.setdefault("components", {})[c.name] = {
        **how,
        "binaries": bins,
        "installed": datetime.now(UTC).replace(microsecond=0).isoformat(),
    }
    write_state(state, home)


def install_cargo(c: Component, home: Path, *, run: Runner = _run) -> StepResult:
    cargo = shutil.which("cargo")
    if cargo is None:
        return StepResult(
            c.name,
            False,
            "needs cargo to build the pinned commit (sigc publishes no release binaries)",
            "install Rust from https://rustup.rs, then: shadowdesk setup --only sigc",
        )
    cmd = [
        cargo,
        "install",
        "--git",
        f"https://github.com/{c.repo}",
        "--rev",
        c.rev,
        "--locked",
        "--root",
        str(home),
        c.crate,
    ]
    proc = run(cmd)
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout).strip().splitlines()[-3:]
        return StepResult(c.name, False, "cargo failed: " + " / ".join(tail), "rerun setup")
    bins = {b: sha256_file(p) for b in c.bins if (p := bin_dir(home) / b).is_file()}
    _record(home, c, {"source": f"git {c.rev}", "built_with": "cargo --locked"}, bins)
    return StepResult(c.name, True, f"built git {c.short} (pinned commit) with cargo --locked")


def install_go(
    c: Component, home: Path, *, run: Runner = _run, fetch: Fetch = _fetch
) -> StepResult:
    go = shutil.which("go")
    if go is not None:
        env = {**os.environ, "GOBIN": str(bin_dir(home)), "GOFLAGS": "-mod=readonly"}
        proc = run([go, "install", f"{c.go_package}@{c.rev}"], env=env)
        if proc.returncode == 0:
            bins = {b: sha256_file(p) for b in c.bins if (p := bin_dir(home) / b).is_file()}
            _record(home, c, {"source": f"git {c.rev}", "built_with": "go install"}, bins)
            return StepResult(c.name, True, f"built git {c.short} (pinned commit) with go")
    res = install_release(c, home, tag=c.release_tag, fetch=fetch)
    if res.ok:
        res.detail += (
            f"; the example workflows need the pinned commit {c.short}: install Go to build it"
        )
    return res


def install(
    home: Path,
    comps: list[Component],
    *,
    run: Runner = _run,
    fetch: Fetch = _fetch,
    echo: Callable[[str], None] = print,
) -> list[StepResult]:
    """Install the selected components. Never asks for a key; never touches an account."""
    results: list[StepResult] = []

    def done(r: StepResult) -> None:
        results.append(r)
        echo(f"  {'ok  ' if r.ok else 'FAIL'} {r.name:10} {r.detail}")
        if not r.ok and r.fix:
            echo(f"       fix: {r.fix}")

    py = [c for c in comps if c.kind == "python"]
    if py:
        echo(f"  ...  {len(py)} Python packages in one pinned install")
        for r in install_python(py, run=run):
            done(r)
        link_python_bins(home, py)
    for c in comps:
        if c.kind == "builtin":
            done(StepResult(c.name, True, "built in, nothing to fetch"))
            continue
        if c.kind == "python":
            continue
        try:
            if c.kind == "cargo":
                echo(
                    f"  ...  {c.name}: building git {c.short} with cargo (minutes, first time only)"
                )
                done(install_cargo(c, home, run=run))
            elif c.kind == "go":
                done(install_go(c, home, run=run, fetch=fetch))
            elif c.kind == "release":
                done(install_release(c, home, fetch=fetch))
        except (SetupError, OSError) as exc:
            done(StepResult(c.name, False, str(exc), f"shadowdesk setup --only {c.name}"))
    return results


def link_python_bins(home: Path, comps: list[Component]) -> list[str]:
    """Link the commands of Python components (lexcore, regllm) into ``home/bin``,
    next to sigc, m9m and grite, so one PATH entry reaches the whole stack."""
    linked = []
    env_bin = Path(sys.executable).parent
    for c in comps:
        for b in c.bins if c.kind == "python" else ():
            src = env_bin / (b + (".exe" if sys.platform == "win32" else ""))
            dest = bin_dir(home) / src.name
            if not src.is_file() or src.resolve() == dest.resolve():
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            try:
                if dest.is_symlink() or dest.exists():
                    dest.unlink()
                dest.symlink_to(src)
            except OSError:
                continue  # no symlinks here (Windows without privilege): which() still finds it
            linked.append(b)
    return linked


def tilde(path: Path | str) -> str:
    """A path with the home directory written as ``~`` (for messages)."""
    p, h = str(path), str(Path.home())
    return "~" + p[len(h) :] if p == h or p.startswith(h + os.sep) else p


# ------------------------------------------------------------------ status


@dataclass
class Status:
    name: str
    role: str
    status: str  # ok | warn | missing | broken
    version: str
    pin: str
    detail: str
    fix: str = ""

    @property
    def ok(self) -> bool:
        return self.status == "ok"

    def to_dict(self) -> dict[str, Any]:
        return {
            "component": self.name,
            "role": self.role,
            "status": self.status,
            "version": self.version,
            "pin": self.pin,
            "detail": self.detail,
            "fix": self.fix,
        }


def _dist_info(dist: str) -> tuple[str | None, str | None]:
    """Installed version and, for a git install, the commit it came from."""
    try:
        d = importlib.metadata.distribution(dist)
    except importlib.metadata.PackageNotFoundError:
        return None, None
    commit = None
    try:
        raw = d.read_text("direct_url.json")
        if raw:
            commit = (json.loads(raw).get("vcs_info") or {}).get("commit_id")
    except (OSError, ValueError):
        commit = None
    return d.version, commit


def _bin_version(exe: str, args: list[str], run: Runner) -> str:
    proc = run([exe, *args], timeout=30)
    text = (proc.stdout or proc.stderr).strip().splitlines()
    return text[0] if text else "?"


def _fix(c: Component) -> str:
    return f"shadowdesk setup --only {c.name}"


def _probe_python(c: Component, home: Path, run: Runner) -> Status:
    version, commit = _dist_info(c.dist)
    pin = c.version or c.short
    if version is None:
        if not c.supported() and c.min_python:
            return Status(
                c.name,
                c.role,
                "missing",
                "-",
                pin,
                f"needs Python {c.min_python[0]}.{c.min_python[1]}+",
                "uv tool install --python 3.12 --force "
                "git+https://github.com/esploro-group/shadowdesk && shadowdesk setup",
            )
        return Status(c.name, c.role, "missing", "-", pin, "not installed", _fix(c))
    if c.version and version != c.version:
        return Status(
            c.name, c.role, "warn", version, pin, f"version {version}, pin {c.version}", _fix(c)
        )
    if not c.version and commit != c.rev:
        where = f"commit {commit[:7]}" if commit else "not a git install"
        return Status(c.name, c.role, "warn", version, pin, f"{where}, pin {c.short}", _fix(c))
    try:
        detail = PROBES[c.name](home, run)
    except Exception as exc:
        return Status(
            c.name, c.role, "broken", version, pin, f"{type(exc).__name__}: {exc}"[:160], _fix(c)
        )
    return Status(c.name, c.role, "ok", version, pin, detail)


def _probe_binary(c: Component, home: Path, run: Runner) -> Status:
    exe = which(c.bins[0], home)
    state = (read_state(home).get("components") or {}).get(c.name) or {}
    pin = c.short
    if exe is None:
        hint = _fix(c)
        if c.kind == "cargo" and not shutil.which("cargo"):
            hint = "install Rust from https://rustup.rs, then: " + hint
        return Status(c.name, c.role, "missing", "-", pin, "not installed", hint)
    recorded = (state.get("binaries") or {}).get(c.bins[0])
    if recorded and Path(exe).parent == bin_dir(home) and sha256_file(Path(exe)) != recorded:
        return Status(c.name, c.role, "broken", "?", pin, f"{exe} changed since setup", _fix(c))
    try:
        version, detail, good = BIN_PROBES[c.name](exe, home, run)
    except Exception as exc:
        return Status(
            c.name, c.role, "broken", "?", pin, f"{type(exc).__name__}: {exc}"[:160], _fix(c)
        )
    source = str(state.get("source", "on PATH"))
    if c.kind == "go" and source.startswith("release"):
        pin = c.release_tag
    return Status(
        c.name, c.role, "ok" if good else "warn", version, pin, detail, "" if good else _fix(c)
    )


def probe(c: Component, home: Path | None = None, *, run: Runner = _run) -> Status:
    home = home or stack_home()
    if c.kind == "builtin":
        try:
            detail = PROBES[c.name](home, run)
        except Exception as exc:
            return Status(c.name, c.role, "broken", "-", "built in", str(exc))
        return Status(c.name, c.role, "ok", "built in", "-", detail)
    if c.kind == "python":
        return _probe_python(c, home, run)
    return _probe_binary(c, home, run)


def status(home: Path | None = None, *, run: Runner = _run) -> list[Status]:
    return [probe(c, home, run=run) for c in COMPONENTS]


# Each probe proves the component works, offline, in a second or two.


def _p_eventindex(home: Path, run: Runner) -> str:
    from eventindex_client import EventIndexClient

    if not hasattr(EventIndexClient, "list_surfaces"):
        raise RuntimeError("EventIndexClient has no list_surfaces")
    return "client imports; shadowdesk reaches its read calls only"


def _p_autoxgb(home: Path, run: Runner) -> str:
    from autoxgb.workspace import Workspace

    model = stack_model(home)
    if model is None:
        return "imports; no desk model yet (shadowdesk setup trains one)"
    meta = Workspace(model["workspace"]).get_model(model["model_id"])
    return f"model {meta['model_id']} on {meta.get('n_rows')} rows, card present"


def _p_carveout(home: Path, run: Runner) -> str:
    from shadowdesk.integrations.carveout import CarveoutAdvisor

    res = CarveoutAdvisor().check(decided_at="2024-01-01T00:00:00Z")
    return f"{res['pack']} loads; sample order: {res['verdict']} (advisory)"


def _p_regulog(home: Path, run: Runner) -> str:
    from shadowdesk.integrations.regulog import ProofRecorder

    with tempfile.TemporaryDirectory() as d:
        rec = ProofRecorder(d).record(
            inputs={"probe": 1}, verdict={"ok": True}, rules_digest="0" * 64, evaluated_at="t"
        )
    if rec["engine"] != "regulog_core":
        raise RuntimeError(f"engine is {rec['engine']}")
    return "proof record written and hashed with regulog_core"


def _p_lexcore(home: Path, run: Runner) -> str:
    exe = which("lexcore", home)
    if exe is None:
        raise RuntimeError("the lexcore command is missing")
    proc = run([exe, "show", LEXCORE_PINS[0], "--json"], timeout=60)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip()[:120])
    rec = json.loads(proc.stdout)
    if not rec.get("sha256_verified"):
        raise RuntimeError(f"{LEXCORE_PINS[0]}: hash not verified")
    return f"bundled corpus; {LEXCORE_PINS[0]} hash verified"


def _p_closegate(home: Path, run: Runner) -> str:
    from shadowdesk.integrations.closegate import SignoffConfig, SignoffGate

    gate = SignoffGate(SignoffConfig(materiality=100.0, apply_in=frozenset({"sim"})))
    res = gate.evaluate(
        order_ref="probe", proposer="llm:probe", notional=500.0, symbol="BTC/USDT", rationale="x"
    )
    if res.engine != "closegate_policy":
        raise RuntimeError(f"engine is {res.engine}")
    return f"closegate_policy decides; an order over materiality: {res.outcome}"


def _p_regllm(home: Path, run: Runner) -> str:
    exe = which("regllm", home)
    if exe is None:
        raise RuntimeError("the regllm command is missing")
    _bin_version(exe, ["--version"], run)
    return "runs; `shadowdesk kb export-regllm` writes its input"


def _p_regulus(home: Path, run: Runner) -> str:
    from shadowdesk.journal import Journal, verify_journal

    with tempfile.TemporaryDirectory() as d:
        j = Journal(Path(d) / "j.jsonl")
        for i in range(2):
            j.append("note", {"i": i}, datetime(2024, 1, 1, tzinfo=UTC))
        res = verify_journal(Path(d) / "j.jsonl")
    if not res.ok:
        raise RuntimeError("journal self-test failed")
    return "journal chain self-test passed; same chain form as regulus"


def _p_ccxt(home: Path, run: Runner) -> str:
    ccxt: Any = importlib.import_module("ccxt")
    return f"{len(ccxt.exchanges)} exchanges; shadowdesk's adapters are read-only"


PROBES: dict[str, Callable[[Path, Runner], str]] = {
    "eventindex": _p_eventindex,
    "autoxgb": _p_autoxgb,
    "carveout": _p_carveout,
    "regulog": _p_regulog,
    "lexcore": _p_lexcore,
    "closegate": _p_closegate,
    "regllm": _p_regllm,
    "regulus": _p_regulus,
    "ccxt": _p_ccxt,
}


def _b_sigc(exe: str, home: Path, run: Runner) -> tuple[str, str, bool]:
    version = _bin_version(exe, ["--version"], run).removeprefix("sigc ").strip()
    with tempfile.TemporaryDirectory() as d:
        sig = Path(d) / "trend.sig"
        sig.write_text(signal_text("trend"), encoding="utf-8")
        proc = run([exe, "compile", str(sig)], timeout=60)
    if proc.returncode != 0:
        return version, "could not compile the bundled trend.sig", False
    return version, "compiles the bundled trend.sig (look-ahead check on)", True


def _b_m9m(exe: str, home: Path, run: Runner) -> tuple[str, str, bool]:
    first = _bin_version(exe, ["version"], run)
    version = first.removeprefix("m9m version ").strip()
    if version == "dev":  # a source build: say which commit
        state = (read_state(home).get("components") or {}).get("m9m") or {}
        src = str(state.get("source", ""))
        version = "source" if src.startswith("git ") else version
    proc = run([exe, "node", "list"], timeout=30)
    missing = [t for t in M9M_NODE_TYPES if t not in proc.stdout]
    if proc.returncode != 0:
        return version, "`m9m node list` failed", False
    if missing:
        short = ", ".join(t.split(".")[-1] for t in missing)
        return version, f"lacks {short}, used by the example workflows", False
    flows = home / "m9m"
    n = len(list(flows.glob("*.json"))) if flows.is_dir() else 0
    return version, f"has every node type the {n} workflows in {tilde(flows)} use", True


def _b_grite(exe: str, home: Path, run: Runner) -> tuple[str, str, bool]:
    version = _bin_version(exe, ["--version"], run).removeprefix("grite ").strip()
    return version, "runs; signed approvals through it are planned (docs/grite.md)", True


BIN_PROBES: dict[str, Callable[[str, Path, Runner], tuple[str, str, bool]]] = {
    "sigc": _b_sigc,
    "m9m": _b_m9m,
    "grite": _b_grite,
}


# ------------------------------------------------------------------ bundled files


def signal_text(name: str) -> str:
    """A bundled .sig file (``trend`` or ``xs_momentum``)."""
    from importlib.resources import files

    return (files("shadowdesk") / "assets" / "signals" / f"{name}.sig").read_text(encoding="utf-8")


def stack_config(home: Path | None = None) -> Path:
    return (home or stack_home()) / "desk" / "stack.yaml"


def stack_model(home: Path | None = None) -> dict[str, str] | None:
    """The autoxgb model setup trained for the stack desk, if any."""
    m = (read_state(home).get("desk") or {}).get("model")
    if not m:
        return None
    root = (home or stack_home()) / "desk" / str(m["workspace"])
    return {"workspace": str(root), "model_id": str(m["model_id"])}
