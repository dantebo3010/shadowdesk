"""``shadowdesk setup``: fetch the stack, then wire it into a desk that uses all of it.

The desk lives in ``$SHADOWDESK_HOME`` (default ``~/.shadowdesk``), the same
place the MCP server looks. Setup never overwrites ``desk/config.yaml`` (your
desk); it writes ``desk/stack.yaml`` next to it, which shares the mandate, the
team, the knowledge base and the SYNTHETIC data, and adds:

* ``signals/trend.sig``, compiled by sigc before a strategy may use it;
* an autoxgb model trained here, offline, on the synthetic crypto bars;
* lexcore pins (provision id and SHA-256) in the knowledge base;
* carveout's MiCA market-abuse pack on crypto orders (advisory);
* closegate sign-off over a materiality threshold, and a regulog proof record
  for every proposal;
* the m9m example workflows in ``m9m/``.

No key is asked for or stored.
"""

from __future__ import annotations

import contextlib
import csv
import io
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

from shadowdesk.stack import (
    BY_NAME,
    LEXCORE_PINS,
    Component,
    StepResult,
    install,
    read_state,
    selected,
    signal_text,
    stack_config,
    tilde,
    which,
    write_state,
)

STACK_HEADER = """\
# The stack desk, written by `shadowdesk setup`. Rerunning setup rewrites this
# file: put your own changes in config.yaml or in a copy.
#
# It runs every strategy on the desk's SYNTHETIC data (generated prices, not a
# real market), offline:
#   crypto-signals    a sigc signal (compiled by sigc, look-ahead rejected)
#   crypto-model      momentum filtered by an autoxgb model trained by setup
#   nifty-put-spread  a defined-risk options spread on a synthetic chain
# and checks every order against the mandate, the event calendar, closegate
# sign-off and (crypto) carveout's MiCA market-abuse pack, advisory.
"""


def _stack_yaml(*, sigc: bool, model: dict[str, str] | None, pins: list[str]) -> str:
    cite = ", ".join(pins)
    model_block = (
        f"""
  crypto-model:
    desk: {{bars_per_year: 365}}
    symbols:
      BTC/USDT: {{venue: crypto, qty_step: 0.0001, currency: USDT}}
      ETH/USDT: {{venue: crypto, qty_step: 0.001, currency: USDT}}
    data:
      source: csv
      path: data/synthetic_crypto_daily.csv
      offline_path: data/synthetic_crypto_daily.csv
    strategy:
      kind: momentum
      lookback: 20
      max_weight: 0.2
      rebalance_band: 0.05
      # Trained by `shadowdesk setup` on the synthetic bars (autoxgb).
      model: {{workspace: {model["workspace"]}, model_id: {model["model_id"]}}}
      min_score: 0.5
    knowledge: {{strategy_card: strategy-crypto-model}}
"""
        if model
        else "\n  # crypto-model: autoxgb is not installed (Python 3.12+); see shadowdesk doctor.\n"
    )
    return (
        STACK_HEADER
        + f"""
desk:
  name: stack
  base_currency: USD
  starting_cash: 10000
  timeframe: 1d
  country: null

risk: mandate.yaml
team: team.yaml
fx:
  path: data/fx_static.yaml

# Scheduled events: new exposure is blocked within a day of a high-impact event
# and cut by half within three days (daily bars, so the windows are wide).
# Illustrative dates. An eventindex server can feed the same overlay
# (events.eventindex, docs/integrations.md).
events:
  calendar: data/events.yaml
  block_hours: 24
  reduce_hours: 72
  reduce_factor: 0.5

knowledge:
  dir: knowledge
  mandate: mandate-default
  # Pinned regulation (lexcore): every decision cites these by id and SHA-256.
  cite: [{cite}]

costs:
  fee_bps: 10
  slippage_bps: 5

kite:
  acknowledge_terms: false

# closegate sign-off in shadow mode: an order over this notional needs a
# person; the engine may not let it through on its own (HUMAN_SIGNOFF_REQUIRED).
# Not applied in sim, where no person is there to sign.
signoff:
  materiality: 900
  apply_in: [shadow]

# carveout's MiCA market-abuse pack on every crypto order: advisory only.
carveout:
  enabled: true

# A regulog proof record for every proposal (on by default).
proofs: true

default_strategy: crypto-signals

strategies:
  crypto-signals:
    desk: {{bars_per_year: 365}}
    symbols:
      BTC/USDT: {{venue: crypto, qty_step: 0.0001, currency: USDT}}
      ETH/USDT: {{venue: crypto, qty_step: 0.001, currency: USDT}}
    data:
      source: csv
      path: data/synthetic_crypto_daily.csv
      offline_path: data/synthetic_crypto_daily.csv
    strategy:
      kind: sigc
      sig_file: signals/trend.sig
      require_compile_check: {"true" if sigc else "false"}
      max_weight: 0.2
      gross: 0.4
      rebalance_band: 0.05
      warmup: 30
    knowledge: {{strategy_card: strategy-crypto-signals}}
{model_block}
  nifty-put-spread:
    desk: {{bars_per_year: 252}}
    symbols:
      NIFTY: {{venue: nse, qty_step: 1, currency: INR}}
    data:
      source: csv
      path: data/synthetic_india_daily.csv
      offline_path: data/synthetic_india_daily.csv
    strategy:
      kind: options
      underlying: NIFTY
      template: bull_put
      params: {{short_delta: 0.2, width: 100, contracts: 1, min_dte: 14, max_dte: 45}}
      entry_every_days: 7
      take_profit: 0.5
      stop_loss: 2.0
      exit_days_to_expiry: 2
      slippage_spread_fraction: 0.25
      fee_per_contract: 20
      chain:
        strike_step: 50
        multiplier: 75
        style: european
        settlement: cash
        currency: INR
        model: black_scholes
        atm_vol: 0.14
        skew: -0.25
        curvature: 0.6
        rate: 0.065
        expiry_weekday: 1
        tick: 0.05
    knowledge: {{strategy_card: strategy-nifty-put-spread}}
"""
    )


CARDS = {
    "strategy-crypto-signals": (
        "Crypto trend signal (sigc)",
        "## Idea\nHold BTC and ETH sized by the `trend` signal in `signals/trend.sig`: the "
        "20-bar return per unit of volatility, clipped to 0..3, so no short positions.\n\n"
        "## Checks\nsigc compiles the file and rejects look-ahead before the strategy runs. "
        "The file's SHA-256 goes into every decision.\n\n## Status\nDraft. Synthetic data only.\n",
    ),
    "strategy-crypto-model": (
        "Crypto momentum with a model filter (autoxgb)",
        "## Idea\nThe crypto momentum rule, but only where an autoxgb model scores the "
        "next-5-day direction at 0.5 or more.\n\n## Model\nTrained by `shadowdesk setup` on "
        "the synthetic bars, walk-forward. Its id and model card SHA-256 go into every "
        "decision. A model fitted to generated prices says nothing about a real market.\n\n"
        "## Status\nDraft. Synthetic data only.\n",
    ),
}

FEATURE_HORIZON = 5


def _train_model(desk: Path, echo: Callable[[str], None]) -> dict[str, str] | None:
    """Train a small autoxgb classifier on the synthetic crypto bars, offline."""
    try:
        from autoxgb.workspace import Workspace
    except ImportError:
        return None
    from shadowdesk.data.local import load_bars
    from shadowdesk.integrations.autoxgb import FEATURES, bar_features

    bars = load_bars(desk / "data" / "synthetic_crypto_daily.csv")
    rows: list[tuple[str, dict[str, Any]]] = []
    for _sym, series in sorted(bars.items()):
        for i in range(21, len(series) - FEATURE_HORIZON):
            f = bar_features(series[: i + 1])
            if f is None:
                continue
            up = int(series[i + FEATURE_HORIZON].close > series[i].close)
            rows.append((series[i].ts.isoformat(), {**f, "target": up}))
    rows.sort(key=lambda r: r[0])  # time order: walk-forward splits follow it
    root = desk / "models"
    root.mkdir(parents=True, exist_ok=True)
    data = root / "features_crypto.csv"
    with data.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=[*FEATURES, "target"])
        w.writeheader()
        w.writerows(r for _, r in rows)
    echo(f"  ...  autoxgb: training a model on {len(rows)} rows of synthetic bars, offline")
    ws = Workspace(root)
    with contextlib.redirect_stderr(io.StringIO()):  # optuna's progress bar
        rec = ws.train(
            data,
            "target",
            task="classification",
            n_trials=5,
            n_splits=3,
            gap=2 * FEATURE_HORIZON,
            name="crypto-direction",
            random_seed=7,
            n_jobs=1,
        )
    mid = str(rec["model_id"])
    ws.model_card(
        mid,
        intended_use=["Demonstration on SYNTHETIC prices inside shadowdesk's stack desk."],
        limitations=["Trained on generated prices; it says nothing about any real market."],
    )
    return {"workspace": "models", "model_id": mid}


def _pin_lexcore(desk: Path) -> list[str]:
    from shadowdesk.integrations.lexcore import LexcoreError, item_id_for, pin_provision
    from shadowdesk.knowledge import KnowledgeBase

    kb = KnowledgeBase(desk / "knowledge")
    have = kb.items()
    pinned = []
    for pid in LEXCORE_PINS:
        iid = item_id_for(pid)
        if iid not in have:
            try:
                pin = pin_provision(pid)
            except LexcoreError:
                continue
            m = pin["meta"]
            extra = {k: v for k, v in m.items() if k not in ("id", "kind", "title", "artefact")}
            kb.write(
                kind="artefact",
                title=m["title"],
                body=pin["body"],
                author="human:solo",
                artefact=m["artefact"],
                item_id=m["id"],
                extra=extra,
            )
        pinned.append(iid)
    return pinned


def _write_cards(desk: Path) -> None:
    from shadowdesk.knowledge import KnowledgeBase

    kb = KnowledgeBase(desk / "knowledge")
    have = kb.items()
    for cid, (title, body) in CARDS.items():
        if cid not in have:
            kb.write(
                kind="strategy-card",
                title=title,
                body=body,
                author="human:solo",
                item_id=cid,
                links=["mandate-default"],
                extra={"stage": "shadow"},
            )


def m9m_workflows_dir() -> Path | None:
    """The bundled m9m workflows (inside the wheel, or the repository's integrations/m9m)."""
    from importlib.resources import files

    packaged = Path(str(files("shadowdesk"))) / "assets" / "m9m"
    if packaged.is_dir():
        return packaged
    repo = Path(__file__).resolve().parents[2] / "integrations" / "m9m"
    return repo if repo.is_dir() else None


def prepare_desk(home: Path, *, echo: Callable[[str], None] = print) -> StepResult:
    """Create the desk if needed, then write stack.yaml and its files. Offline."""
    from shadowdesk.scaffold import init_desk

    desk = home / "desk"
    if not (desk / "config.yaml").is_file():
        init_desk(home)
    sig_dir = desk / "signals"
    sig_dir.mkdir(parents=True, exist_ok=True)
    for name in ("trend", "xs_momentum"):
        (sig_dir / f"{name}.sig").write_text(signal_text(name), encoding="utf-8")
    state = read_state(home)
    model = (state.get("desk") or {}).get("model")
    if model and not (desk / model["workspace"] / "models" / model["model_id"]).is_dir():
        model = None
    if model is None:
        model = _train_model(desk, echo)
    pins = _pin_lexcore(desk) if which("lexcore", home) else []
    _write_cards(desk)
    stack_config(home).write_text(
        _stack_yaml(sigc=which("sigc", home) is not None, model=model, pins=pins),
        encoding="utf-8",
    )
    flows = m9m_workflows_dir()
    copied = 0
    if flows is not None:
        out = home / "m9m"
        out.mkdir(parents=True, exist_ok=True)
        for f in sorted(flows.iterdir()):
            if f.suffix in (".json", ".md", ".txt"):
                shutil.copyfile(f, out / f.name)
                copied += f.suffix == ".json"
    state = read_state(home)
    state["desk"] = {"config": str(stack_config(home)), "model": model, "pins": pins}
    write_state(state, home)
    parts = ["stack.yaml", "signals/trend.sig"]
    parts.append(f"autoxgb model {model['model_id']}" if model else "no model (autoxgb missing)")
    parts.append(f"{len(pins)} lexcore pins")
    parts.append(f"{copied} m9m workflows")
    return StepResult("desk", True, f"{tilde(desk)}: " + ", ".join(parts))


def _shell_path(p: Path) -> str:
    """A path for a quoted shell line: $HOME rather than ~ (which quotes stop)."""
    t = tilde(p)
    return "$HOME" + t[1:] if t.startswith("~") else t


def run_setup(
    home: Path,
    *,
    only: list[str] | None = None,
    skip: list[str] | None = None,
    desk: bool = True,
    echo: Callable[[str], None] = print,
) -> dict[str, Any]:
    comps: list[Component] = selected(only, skip)
    echo(
        f"shadowdesk setup: {len(comps)} components into {tilde(home)} (pins: shadowdesk/stack.py)"
    )
    results = install(home, comps, echo=echo)
    if desk:
        d = prepare_desk(home, echo=echo)
        results.append(d)
        echo(f"  ok   {'desk':10} {d.detail}")
    echo(
        f"sigc, m9m, grite, lexcore and regllm are in {tilde(home / 'bin')}; "
        f'to call them directly: export PATH="{_shell_path(home / "bin")}:$PATH"'
    )
    echo("No keys were asked for or stored. Shadow mode on public crypto data needs none;")
    echo("paper mode takes test-account keys only (docs/setup.md).")
    echo("Next: shadowdesk doctor")
    return {
        "home": str(home),
        "results": [r.to_dict() for r in results],
        "ok": all(r.ok for r in results),
        "components": {c: BY_NAME[c].spec() for c in BY_NAME if BY_NAME[c].kind == "python"},
    }
