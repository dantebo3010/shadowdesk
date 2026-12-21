# Setup: the whole stack in one command

```bash
uv tool install --python 3.12 git+https://github.com/esploro-group/shadowdesk
shadowdesk setup
shadowdesk doctor
```

`shadowdesk setup` fetches every component shadowdesk works with, at pinned
versions, and writes a desk that uses all of them. Run it once. After that
the desk works offline: the sample data is synthetic and bundled, the model
is trained on your machine, and the regulation text ships inside lexcore.

Everything installs from public GitHub repositories, with no account or token.
Nothing is published to PyPI or any other registry.

## What setup fetches

| Component | Role in the desk | Source and pin | Checked by |
|---|---|---|---|
| [sigc](https://github.com/esploro-group/sigc) | Compiles `.sig` signals and rejects look-ahead before a strategy uses them | git commit `b7d1822`, built with `cargo install --locked` | the commit SHA and `Cargo.lock` |
| [eventindex](https://github.com/esploro-group/eventindex) | Event feed for the event-risk overlay (read calls only) | git commit `cea6e3f`, `sdk/python` | the commit SHA |
| [autoxgb](https://github.com/esploro-group/autoxgb) | Model scores that filter proposals; the model card's SHA-256 is journalled | git commit `fbf1f6c` | the commit SHA |
| [carveout](https://github.com/esploro-group/carveout) | MiCA market-abuse pack on every crypto order, advisory | git commit `ddf543c` | the commit SHA |
| [regulog](https://github.com/esploro-group/regulog) | A proof record for every proposal | git commit `b0fb0da`, `packages/regulog-core` | the commit SHA |
| [lexcore](https://github.com/esploro-group/lexcore) | Regulation text pinned into the knowledge base by id and SHA-256 | git commit `acec464` | the commit SHA |
| [closegate](https://github.com/esploro-group/closegate) | Sign-off: orders over materiality need a person; no self-approval | git commit `cce5fbc`, `packages/closegate_policy` | the commit SHA |
| [regllm](https://github.com/esploro-group/regllm) | Turns the desk's pinned regulation into training and test records | git commit `0076830` | the commit SHA |
| [regulus](https://github.com/esploro-group/regulus) | The journal's chain format | built in: nothing to fetch | a journal self-test |
| [ccxt](https://github.com/ccxt/ccxt) | Public crypto prices for shadow mode; testnets for paper | version `4.5.98` | the version pin |
| [m9m](https://github.com/neul-labs/m9m) (neul-labs) | Runs doctor, shadow, report and verify on a schedule; never approves | git commit `de051ad`, built with `go install`; without Go, release `v0.2.1` | Go's module checksums; for the release, the SHA-256 GitHub publishes and m9m's `.sha256` file |
| [grite](https://github.com/tokenshore/grite) (tokenshore) | A git-backed work queue next to the desk; signed approvals are [planned](grite.md) | release `v0.5.4` | the SHA-256 GitHub publishes for the archive |

The pins live in [`src/shadowdesk/stack.py`](../src/shadowdesk/stack.py), and
the Python ones match `[tool.uv.sources]` in `pyproject.toml` (a test checks
this). The third-party libraries the components depend on, such as pydantic
and xgboost, come from PyPI through uv, as for any Python install.

A release file whose SHA-256 differs from the pin is refused and nothing is
written. Setup only downloads from `github.com`.

## What it needs

- [uv](https://docs.astral.sh/uv/) and Python 3.12 or newer. autoxgb and
  closegate need 3.12; on 3.11 setup skips them and says how to reinstall.
- Rust's `cargo` to build sigc, which publishes no release binaries. The first
  build takes several minutes. Without cargo, signals still run on
  shadowdesk's reference evaluator, without the look-ahead check.
- Go, to build m9m at the commit the example workflows were written for.
  Without Go, setup installs the checked `v0.2.1` release; `doctor` then warns
  that it lacks two node types the workflows use.

## What it writes

Everything goes into `~/.shadowdesk` (or `$SHADOWDESK_HOME`), next to the
desk the MCP server already uses:

| Path | What |
|---|---|
| `bin/` | sigc, m9m, grite, and links to lexcore and regllm; add it to `PATH` to call them directly |
| `stack.json` | what was installed, from where, and each binary's SHA-256 |
| `desk/config.yaml` | your desk; setup creates it if missing and never changes it |
| `desk/stack.yaml` | the stack desk; setup rewrites it on every run |
| `desk/signals/` | `trend.sig` and `xs_momentum.sig` |
| `desk/models/` | the autoxgb model and its model card, trained on the synthetic bars |
| `desk/knowledge/` | strategy cards, and lexcore pins of MiCA art. 91(1) and SEC rule 15c3-5(c)(1)(ii) |
| `m9m/` | the five example m9m workflows |

The Python packages go into the environment shadowdesk runs in (for
`uv tool install`, its own tool environment).

## The stack desk

`desk/stack.yaml` shares the mandate, team, knowledge base and synthetic data
with `desk/config.yaml`, and has three strategies:

- **crypto-signals**: BTC and ETH sized by `signals/trend.sig`, compiled by sigc;
- **crypto-model**: crypto momentum, kept only where the autoxgb model scores 0.5 or more;
- **nifty-put-spread**: a defined-risk put credit spread on a synthetic NIFTY chain.

Every crypto order is checked against the mandate and the event calendar,
then by carveout (advisory). Every proposal gets a regulog proof record and
cites the lexcore pins. closegate sign-off applies in shadow mode, where an
order over the materiality threshold waits for a person.

```bash
shadowdesk sim ~/.shadowdesk/desk/stack.yaml --out runs
shadowdesk verify runs/crypto-model
shadowdesk kb search ~/.shadowdesk/desk/stack.yaml "market manipulation"
shadowdesk kb export-regllm ~/.shadowdesk/desk/stack.yaml regllm-input
~/.shadowdesk/bin/regllm build regllm-input -o regllm-records
```

All prices are synthetic and every report says so.

## Your agent

`shadowdesk mcp --list-tools` starts the MCP server the way a client does and
lists its 13 tools. To give Claude Code or Codex the full stack, register the
installed command rather than `uvx`, which runs in a fresh environment without
the stack:

```bash
claude mcp add --scope user shadowdesk -- shadowdesk mcp
codex mcp add shadowdesk -- shadowdesk mcp
```

With no config, the server then uses `~/.shadowdesk/desk/stack.yaml`. From a
`uvx` environment it uses the starter desk.

## Keys

Setup never asks for or stores a key. Shadow mode on public crypto data needs
none. Alpaca and Kite data take read-only keys, and paper mode takes
test-account keys only (Alpaca paper, IB DU accounts, exchange testnets); both
go in environment variables or the git-ignored `.shadowdesk.secrets` file. See
[data-sources.md](data-sources.md) and [modes.md](modes.md).

## Options

```bash
shadowdesk setup --print              # what would be fetched, with pins; fetch nothing
shadowdesk setup --only sigc,m9m      # just these
shadowdesk setup --skip autoxgb       # all but this
shadowdesk doctor --json              # each component: status, version, pin, detail, fix
```

Rerunning setup is safe: installed pins are kept, the stack desk is rewritten,
your desk is left alone.

## Removing it

`uv tool uninstall shadowdesk` removes the command and its Python packages.
`~/.shadowdesk/bin` and `~/.shadowdesk/stack.json` hold the rest of the stack.
Your desk and its journals are under `~/.shadowdesk/desk`; journals are kept,
never deleted, by shadowdesk.

**Not investment advice. Trading can lose money. shadowdesk is software you run yourself; it is not a fund, adviser or broker. You are responsible for your venue's terms and the rules where you live.**
