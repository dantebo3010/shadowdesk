# shadowdesk and the other Esploro Group projects

_Written 2026-12-21 from shallow clones of every public esploro-group repo, read at their `main` heads that day. Every integration point below was checked in source code, not only in READMEs. Where a README or docs page claims something the code does not do, this page says so._

## What v0.1 actually wires

The rest of this page is the research done before v0.1 was built. This table
says what was built.

| Project | Status in v0.1 | Where |
|---|---|---|
| carveout | **Wired, advisory.** `eu-mica-market-abuse` checked in process on crypto orders; result journalled as a `compliance` record; never blocks | `integrations/carveout.py` |
| lexcore | **Wired.** `kb pin-lexcore` writes a draft artefact item with id and sha256; empty-hash rows refused | `integrations/lexcore.py` |
| sigc | **Wired for research and sim.** Real compile check (pysigc or CLI) and file sha256; values from a reference evaluator. sigc's blake3 provenance is not yet recorded | `integrations/sigc.py` |
| autoxgb | **Wired.** Real `Workspace.predict`; model card (or meta) sha256 per decision. Leakage report and sealed holdout are not yet knowledge items | `integrations/autoxgb.py` |
| regulus, bondfoundry | **Format only.** The journal uses `sha256(prev + "|" + canonical_json)` with a 64-zero genesis; a test recomputes it independently | `journal.py` |
| closegate | **Design followed locally.** Fingerprinted, single-use approvals by another person; per-order sign-off via `closegate_policy` when installed. closegate does not sign mandates | `team.py`, `integrations/closegate.py` |
| regulog | **Optional.** Proof records via `regulog_core` when installed, same shape otherwise; tested with a fake | `integrations/regulog.py` |
| eventindex | **Local YAML calendar** by default; eventindex SDK read calls when configured | `integrations/eventindex.py` |
| governed-by-design | **Cited** in [controls.md](controls.md) | docs |
| regllm | **Export.** `kb export-regllm` writes the desk's lexcore pins as regllm provision files | `integrations/regllm.py` |
| awesome lists | Not wired | |
| m9m (external, neul-labs) | **Example workflows** and a loopback-only event webhook; m9m never approves. Built at the pinned commit by `shadowdesk setup` | `integrations/m9m/`, [m9m.md](m9m.md) |
| grite (external, tokenshore) | **Installed by setup** (release `v0.5.4`); the integration is planned, design in [grite.md](grite.md) | |

`shadowdesk setup` installs every project in this table at a pinned version
and `shadowdesk doctor` checks each one; see [setup.md](setup.md).

The Parquet market-data cache and RFC 8785 canonical JSON mentioned below are
not built: v0.1 uses its own documented canonical form (see
[architecture.md](architecture.md)).

---

## In plain words

shadowdesk is trading-desk software that runs on your own computer, for one trader or a small team trading their own account. Claude Code or Codex does the research and proposes trades. Two things decide whether a trade happens: a fixed, rule-based risk gate, and a mandate that a person has signed. A strategy has to earn its way up four steps:

1. **sim**: tested on past data;
2. **shadow**: watches live prices but places no orders;
3. **paper**: trades on test exchanges and paper accounts;
4. **live**: trades for real, only inside the mandate and with human approval by default. This comes in v0.2.

shadowdesk keeps three records:

- a **journal** of everything that happened, which can only grow and is chained by hashes;
- a **knowledge base** of short documents: strategy cards, research notes, mandates, post-mortems, and pointers to outside material such as signals, models and regulations;
- a **market data cache**.

Esploro Group already publishes 15 open projects. This page explains, for each one, what it could give shadowdesk, what works today, and what is missing. In short:

- **Useful now:**
  - **carveout**, for MiCA market-abuse checks on crypto trades;
  - **lexcore**, for citing exact regulatory text with a fingerprint;
  - **sigc**, for backtesting cross-sectional signal ideas with honest overfitting statistics;
  - **autoxgb**, for leakage-checked models with a sealed test period.
- **Useful as patterns or formats, not as running parts:**
  - **closegate**, for human approval of held actions and suspending an agent;
  - **regulus**, for a hash-chained audit format and kill-switch scopes;
  - **bondfoundry**, for its policy gate and audit hash chain;
  - **regulog**, which wraps carveout for agent hooks.
- **Useful later:**
  - **regllm**, to turn shadowdesk's own decision history into test data for a compliance model;
  - **governed-by-design**, to map shadowdesk's controls onto book chapters;
  - **the three awesome lists**, where shadowdesk can be listed once public.
- **Not useful today: eventindex.** It has no real event calendar yet, only demo data.

Nothing here is investment advice.

### How the pieces fit, in one picture

```mermaid
flowchart LR
  subgraph research["Research and models"]
    SIGC["sigc<br/>signal language and backtester"]
    AXGB["autoxgb<br/>leakage-checked models"]
    EVI["eventindex<br/>event risk (demo data today)"]
  end
  subgraph law["Regulation"]
    LEX["lexcore<br/>pinned provisions"]
    CO["carveout<br/>rule packs and decisions"]
    RLOG["regulog<br/>agent hooks and proof records"]
  end
  subgraph controls["Controls and evidence"]
    CG["closegate<br/>approval gate and agent suspend"]
    REG["regulus<br/>audit chain and kill-switch scopes"]
    BF["bondfoundry<br/>policy gate and audit chain pattern"]
  end
  subgraph learn["Learning and writing"]
    RLLM["regllm<br/>training and eval data"]
    GBD["governed-by-design<br/>book chapters"]
    AW["awesome lists and org profile"]
  end
  SD(("shadowdesk<br/>journal, knowledge base,<br/>market data cache"))

  SIGC -- "signals, backtest metrics, overfitting stats, provenance hashes" --> SD
  SD -- "OHLCV panels from the Parquet cache" --> SIGC
  AXGB -- "model scores, model cards, leakage findings, ledger head" --> SD
  EVI -. "event risk and blackout windows (needs a real calendar)" .-> SD
  LEX -- "provisions: id plus sha256" --> SD
  CO -- "rule verdicts with decision_id and pack_digest" --> SD
  SD -- "trade facts" --> CO
  RLOG -- "proof records, PreToolUse deny decisions" --> SD
  LEX --> CO
  CO --> RLOG
  SD -. "held actions for human approval (pattern)" .-> CG
  CG -. "allow, deny or needs a human" .-> SD
  SD -. "journal rows in a shared chain format" .-> REG
  REG -. "independent chain check, kill-switch scopes" .-> SD
  BF -. "gate tiers and chain verifier (pattern)" .-> SD
  SD -. "journal decisions as eval records" .-> RLLM
  LEX --> RLLM
  GBD -. "control chapters cited by id" .-> SD
  SD -. "listing once public" .-> AW
```

A solid arrow means it works today with what exists upstream. A dotted arrow means it needs upstream work first, or works only as a shared format or design pattern.

### At a glance

| Repo | In one line | Modes it serves | Fit today |
|---|---|---|---|
| carveout | Fail-closed rule packs over pinned regulation | shadow, paper, live, post-mortem | Direct: in-process Python call |
| lexcore | Regulation text pinned by sha256, plus Lean | research, post-mortem, all gate decisions | Direct: Python, CLI, MCP |
| sigc | Signal language and backtester | research, sim | Direct for daily cross-sectional ideas; no weights export |
| autoxgb | Governed XGBoost model factory | research, sim, shadow | Direct: Python, CLI, two MCP servers |
| regulog | Compliance checks inside agent frameworks | shadow, paper, live | Partial: drops carveout evidence today |
| closegate | Approval gate for finance agents | paper, live | Pattern only for orders; HTTP gate usable for coarse holds |
| regulus | Compliance plane for Google ADK (Java) | live, post-mortem | Shared audit format; HTTP sidecar possible but weak for orders |
| bondfoundry | Fixed-income desk assistant | none directly | Pattern only (policy gate, audit chain) |
| regllm | Regulation to fine-tuning data | post-mortem, later research | Partial: accepts hand-built records |
| eventindex | Event-risk hedging for treasury | (shadow, paper, live once a calendar exists) | No integration today |
| governed-by-design | Book series on governed AI agents | documentation | Cite chapter ids |
| .github | Org profile and contributor notes | none | Launch conventions |
| awesome-ai-governance-finance | Curated list | none | Listing later |
| awesome-regulation-as-code | Curated list | none | Weak fit |
| awesome-formal-methods-finance | Curated list | none | Only after Lean proofs |

`gh repo list esploro-group --visibility public` returned these 15 repos plus `talent`, which this page skips as asked. There are no other public repos.

---

## Hashes: one rule for shadowdesk

The upstream projects hash things in four different ways:

| Project | How it hashes |
|---|---|
| lexcore | bare hex sha256 of whitespace-collapsed text |
| regllm | `sha256:` prefix, and NFC-normalised first |
| sigc | blake3 |
| carveout, autoxgb, regulus, bondfoundry | sha256 over their own canonical JSON |

shadowdesk should therefore store two values for every external artefact:

- `upstream_hash`: the upstream project's own hash, exactly as upstream computes it, with an algorithm prefix (`lexcore-sha256:`, `blake3:`, `carveout-decision:` and so on). This lets the upstream tool re-check it.
- `sha256`: shadowdesk's own sha256 of the exact bytes it stored, or of RFC 8785 canonical JSON for JSON objects. This is what journal entries cite.

Each knowledge-base reference item also records `source_repo` and `source_commit`. Most of these projects have no tagged releases, so the commit is the only stable version.

---

## Repo by repo

### carveout

**One line.** Fail-closed regulation checks: each rule cites verbatim, hash-pinned provisions, every carve-out is handled or escalated, and decisions can be checked by the Lean 4 kernel.

**Role in shadowdesk.** carveout is the regulation check inside the risk gate for crypto trades in the EU. Only one of its 11 packs is about trading:

- **`eu-mica-market-abuse`** (MiCA Title VI) is the trading pack. It covers:
  - insider dealing (`eu.mica.art89.2.insider_dealing`);
  - recommending or inducing (`eu.mica.art89.3.recommend_or_induce`);
  - unlawful disclosure (`eu.mica.art90.1.unlawful_disclosure`);
  - false or misleading signals and abnormal prices, with a wash-trade scenario (`eu.mica.art91.2a.false_signals_or_abnormal_price`);
  - fictitious devices (`eu.mica.art91.2b.fictitious_device`);
  - spreading false information (`eu.mica.art91.2c.false_information`);
  - undisclosed positions behind a published opinion (`eu.mica.art91.3c.undisclosed_position_opinion`). This matters if agents publish research.
- **Not encoded:** the order-placement clauses most relevant to an automated desk: spoofing, layering and momentum ignition in Art 91(3)(b)(i)-(iii), and the dominant-position clause in Art 91(3)(a). Their text is in the corpus.
- **The other packs are not per-trade checks:**
  - `eu-mica-crypto` is about issuer white papers and issuer marketing.
  - `eu-mica-casp` is about service-provider authorisation and conduct. It matters only to a firm that offers crypto services to clients, which shadowdesk does not do.
  - `uk-crypto-promotions` and `uk-financial-promotion` matter only to someone who markets to UK consumers or investors; a desk trading its own account does not.
  - `us-market-access` (15c3-5) is a firm-level broker-dealer attestation and returns `not_applicable` for a desk that is not a broker-dealer. It is still a useful checklist for shadowdesk's own gate.
  - `us-reg-d` covers raising fund capital.
  - `us-rule-144` covers selling restricted securities, which is an edge case.
  - `us-reg-bi`, `us-ia-marketing` and `us-sec-offerings` cover adviser and broker duties and marketing.
- **Not covered by any pack, or by the vendored corpus:**
  - US Reg SHO and Rule 105;
  - EU and UK MAR for equities;
  - anything for India (Zerodha).

**Limits.** Facts such as `conduct.false_or_misleading_signal` are judgements the caller asserts. carveout does not detect abuse from order data. It checks that the stated facts, read against the cited text, give a verdict. Every rule is `status: draft`. With the default `require_approved=True`, any in-scope check returns `escalate`. Until rules are approved, shadowdesk can use carveout only in **advisory** mode (`require_approved=False`, logged as advisory), or by keeping its own reviewed fork of the pack.

**Modes.** shadow and paper (advisory, logged), live (blocking escalations only after rules are approved), post-mortem (re-check old decisions).

**Integration surface today.**

- **Python** (`src/carveout/`):
  - `carveout.load_pack(id_or_dir, corpus_roots=())` loads a pack. It searches `$CARVEOUT_PACKS_PATH`, `./packs`, then the bundled packs.
  - `carveout.check(pack, facts, *, require_approved=True, decided_at=None, validate=True) -> Decision`.
    - `Decision.to_record()` returns: `pack`, `pack_version`, `pack_digest`, `rule_ids_evaluated`, `inputs`, `require_approved`, `scope`, `verdict` (`compliant`, `violation`, `escalate` or `not_applicable`), `findings[{rule, kind, cites[{id, sha256}], unknown_facts, marked_exceptions, ...}]`, `unapproved_rules`, `reasons`, `engine_version`, `decided_at`, `decision_id`.
  - `carveout.verify_record(record)` re-checks `decision_id`.
- **CLI** (`src/carveout/cli.py`):
  - `carveout check <pack> --facts F [--no-require-approved] [--json]`. Exit codes: 0 compliant, 3 violation, 4 escalate, 5 not applicable.
  - Other commands: `carveout explain <pack> <rule>`, `carveout packs`, `carveout lint`, `carveout certify <pack> --facts F` (optional Lean, needs elan), `carveout mcp`.
- **MCP** (`src/carveout/mcp_server.py`, stdio, mcp 2.x): `check_action(pack, facts, require_approved=True)`, `explain_rule`, `list_packs`, `lint_pack`.
- **Local HTTP:** `carveout ui` serves `POST /api/check` on 127.0.0.1:8765.
- **Pack format:** `packs/<id>/pack.yaml` plus `rules/*.yaml`, `exceptions/*.yaml` and `scenarios/*.yaml`. `SPEC.md` is the contract. Fact types are `bool`, `int` (money in minor units) and `enum`.

**What shadowdesk stores.**

- **Knowledge base:** a `rule_pack` reference item holding `pack`, `pack_version`, `pack_digest` and the carveout commit. `pack_digest` is sha256 over canonical JSON of the header, the rules, the cited provision hashes and any delegated packs, computed in `src/carveout/provenance.py`.
- **Journal:** each check is stored as the full `to_record()` JSON. Cite it by `decision_id` (sha256 of the canonical record without `decided_at`), and add shadowdesk's own sha256 of the canonical bytes. Finding cites carry lexcore provision ids and sha256s, so link them to the provision items described under lexcore.

**Gaps upstream.**

- **"Deployer approval overlay: approve rules without forking a pack."** Every rule is draft, so a blocking gate can never return `compliant`. Accept a separate approval file keyed by rule id, `cited_sha256` and pack digest. Related to #26.
- **"`load_pack`/`check`: optional expected `pack_digest` pin."** The digest is computed but never checked against a pin. Add `expect_digest=` and `--pack-digest`, failing closed on drift. Related to #27.
- **"eu-mica-market-abuse: encode Art 91(3)(a) and 91(3)(b)(i)-(iii)."** These are the order-placement manipulation clauses: spoofing, layering and momentum ignition.
- **"Docs: which market-abuse facts a pre-trade system can establish."** Classify each fact as machine-derivable, attestation, or reviewer judgement.
- **"New packs: US Reg SHO and Rule 105"** and **"New pack: EU MAR 596/2014 (and UK MAR)"**. Both need lexcore ingestion first.
- **"Make `mcp` an optional extra."** `mcp>=2.3,<3` is a hard dependency of the library.
- Fact JSON Schema export: already open as #1 and #13.

### lexcore

**One line.** Financial regulation as Lean 4: provisions pinned to their verbatim source text and sha256, with kernel-checked formalisations.

**Role in shadowdesk.** lexcore is the source of cited regulatory knowledge. Gate rules, post-mortems and mandates cite provisions by id and hash, and shadowdesk never paraphrases law without a pin. Coverage relevant to the desk:

- MiCA (`eurlex:32023R1114`), including Title VI market abuse: `art86` to `art92` at leaf level, such as `eurlex:32023R1114:art91(2)` and `art92(1)`.
- 17 CFR 240.15c3-5, the market access rule (`ecfr:17-CFR-240.15c3-5(c)(1)(ii)` and others).
- TFR, the crypto travel rule.
- UK FSMA s21, FPO 2005, and MLR 2017 (including reg 14A cryptoasset registration).
- The corpus has 36 documents and 12,056 provisions.

The corpus does **not** have:

- EU MAR 596/2014;
- MiFID II Art 17 and RTS 6 (MiFID II is only a register entry);
- Reg SHO;
- FCA COBS 4.12A (register only).

No Lean module covers trading conduct.

**Modes.** research (agent looks up rules), every gate decision (citations), post-mortem.

**Integration surface today.**

- **Python** (`src/lexcore/`): `from lexcore import Corpus, read_jsonl, text_sha256, default_corpus_dir`. `lexcore.lookup.Lookup(corpus)` offers:
  - `.provision(id)`, which returns `sha256_verified`, `as_of`, `licence` and `cited_by`;
  - `.search(query, source, jurisdiction, limit)`;
  - `.observations()` and `.drift_status()`.
- **CLI** (`src/lexcore/cli.py`): `lexcore show ID --json`, `lexcore verify --json`, `lexcore list --stale --days N`, `lexcore observations`, `lexcore guide --json` (a stable contract), `lexcore mcp`. Exit codes: 0 ok, 1 failed, 2 usage, 3 check by hand.
- **MCP** (`src/lexcore/mcp.py`, stdio, read-only): `get_provision`, `search_provisions`, `list_observations`, `check_marker_coverage`, `coverage_summary`, `drift_status`.
- **Files:**
  - `corpus/<source>/<doc>.jsonl`: one provision per line, with `id`, `text`, `sha256`, `as_of`, `licence`, `store_text`, `exception_markers` and more.
  - `corpus/MANIFEST.json`: schema `lexcore-corpus-manifest/1`, with a per-document `content_digest`.
  - `index/registry.json`: schema `lexcore-registry/1`, with Lean citations and observations.
- **Install:** git only (`uv tool install git+https://github.com/esploro-group/lexcore`). There is no PyPI release and no tags.

**What shadowdesk stores.** One knowledge item per cited provision, kind `regulatory_provision`, with:

- the id;
- `upstream_hash: lexcore-sha256:<hex>`. The hash is sha256 of the UTF-8 text after collapsing whitespace, with no Unicode normalisation (`src/lexcore/hashing.py`).
- the document's `content_digest`, `as_of`, `licence` and `source_url`;
- the lexcore commit.

Cache the verbatim text only when `store_text` is true. **Never pin an article-level id whose sha256 is `e3b0c442…`.** That is the hash of empty text: 650 container rows have it, including `art89` and `240.15c3-5` themselves. Cite leaf ids such as `art89(1)`.

**Gaps upstream.**

- **"Pin MAR (Regulation (EU) No 596/2014)."** Covers Arts 7, 8, 12, 14, 15 and 16.
- **"Pin MiFID II Art 17 and RTS 6 (2017/589)."** These are the EU pre-trade control rules a risk gate should cite.
- **"Observations for MiCA Title VI and Rule 15c3-5."**
- **"Versioned corpus releases with a top-level `corpus_digest`."**
- **"Stable citation-ref schema (`lexcore-ref/1`) and `lexcore verify-ref`."** Related to #77.
- **"Pin eCFR part 242 (Reg SHO, Rule 105)."**
- The container-row hash problem is already open as #100.

### sigc

**One line.** A small signal language with a compiler and backtester in Rust. Look-ahead in a signal is a compile error, and research sessions report deflated Sharpe ratios and sealed holdouts.

**Role in shadowdesk.**

- **What it is good for:** the research and sim engine for **daily, cross-sectional long/short** ideas, such as ranking a basket of coins or stocks.
- **What it lacks:**
  - It cannot be the backtest engine for all strategies. It trades exactly one shape, `<signal>.long_short(top, bottom)`, rebalanced every bar.
  - Its maths assumes 252 trading days a year, and the CLI and MCP reports do the same. For crypto, which trades 365 days and around the clock, Sharpe ratio and turnover come out mis-scaled.
  - It charges a hidden flat 5 bps cost.
  - It exports no weights.
- **Do not use the live-trading parts.** The broker and data "integrations" in `crates/sig_runtime/src/integrations.rs` are stubs:
  - `YahooFinance::get_ohlcv` returns random data;
  - `AlpacaBroker` returns hard-coded values.

  Never wire them into a shadowdesk live path.
- **The best part for shadowdesk is the research discipline:** the compile-time look-ahead check, the session ledger with trial counts, and the one-shot sealed holdout. These match the sim to shadow promotion step.

**Modes.** research, sim.

**Integration surface today.**

- **MCP** (`sigc mcp [--root] [--ledger-dir]`, defined in `crates/sig_mcp/src/lib.rs`, stdio). Tools:
  - `check_strategy`;
  - `run_backtest(file, dataset=sample|synthetic|declared, trials, trial_sharpe_variance, session_id)`;
  - `start_session(name, hypothesis, holdout_start, holdout_end)`, `session_report`, `unseal_holdout`;
  - `explain_operator`, `language_reference`, `list_examples`, `get_example`.

  `run_backtest` returns `metrics`, `rigor` (PSR, DSR, haircut, permutation p-value, MinTRL) and `provenance{sigc_version, ir_format_version, strategy_hash, params, dataset, data{blake3}}` (`crates/sig_mcp/src/core.rs`).
- **CLI** (`crates/sigc/src/main.rs`):
  - `sigc run <file.sig> [-o out.json|csv] [--trials N] [--trial-sharpe-variance V]`. The output has metrics and rigor, but no provenance.
  - `sigc compile`, `sigc explain`, `sigc diff`.
  - `sigc fetch --source yahoo|stooq`: daily bars only.
- **Python** (`crates/pysigc`): `pysigc.compile(source)`, `pysigc.backtest(source).rigor(...)`, `deflated_sharpe_ratio`, `pbo_cscv` and other statistics.
- **Data input:** a wide panel in CSV or Parquet: a `date` column plus one price column per asset. The path is declared in the `.sig` file's `data:` block. shadowdesk's long OHLCV cache has to be pivoted to this wide form first.
- **Session ledger:** `<ledger_dir>/<session_id>.jsonl`. It is append-only but not hash-chained.

**What shadowdesk stores.**

- **Knowledge base:**
  - a `signal` reference item: the `.sig` source file (shadowdesk sha256 of the bytes) plus `upstream_hash: blake3:<strategy_hash>`, `ir_format_version` and the sigc commit;
  - a `backtest_result` item: the `run_backtest` JSON with its `data.blake3`;
  - the session ledger head line hashed by shadowdesk.
- **Journal:** cite the signal item and the backtest item when a strategy card moves from sim to shadow.

**Gaps upstream.**

- **"Export target weights per bar."** `BacktestReport.positions` is always `None` (`crates/sig_runtime/src/backtest.rs` line 51).
- **"Configurable periods per year and a 24/7 calendar."**
- **"Long-format OHLCV Parquet input."**
- **"Remove or clearly flag the stub broker and data integrations."**
- Already open upstream:
  - provenance with IR and data hashes: #27;
  - configurable costs: #29;
  - pysigc on DataFrames: #32;
  - hash-chained session ledger: #85;
  - `compile --emit` writes nothing: #24.

### autoxgb

**One line.** AutoML for financial tables around XGBoost. It offers walk-forward and purged cross-validation, leakage checks, a sealed out-of-time holdout, a hash-chained experiment ledger, SHAP explanations and model cards.

**Role in shadowdesk.** autoxgb is a model factory for research. Example tasks are "will this coin's 24h return be positive" and a volatility-regime classifier. It also provides model scores that strategies consume in shadow and paper. Its governed workflow fits shadowdesk well:

- `check_leakage` before a fit;
- a holdout that is sealed until one deliberate unseal;
- a ledger whose entries are chained by sha256.

It has **no market or returns template**; its templates cover credit, fraud, churn and similar. Its leakage checks are built for credit data.

**Modes.** research, sim, shadow (scores logged only), paper.

**Integration surface today.**

- **Python:**
  - `autoxgb.AutoXGBTrainer(task, time_column, cv="walk_forward"|"purged_kfold", label_horizon, embargo, split_by, ...)` with `.fit`, `.predict`, `.predict_proba`, `.save`, `.load(path, verify=True)` (`src/autoxgb/training/trainer.py`).
  - `autoxgb.governance.leakage.check_leakage(frame, target, time_column, id_columns) -> LeakageReport`.
  - `autoxgb.workspace.Workspace` with `.train`, `.explain` and `.model_card`.
- **Governed MCP** (`python -m autoxgb.governance.mcp`, stdio): `start_experiment`, `list_governed_experiments`, `check_leakage`, `fit`, `experiment_report`, `unseal_holdout`, `model_card`.
- **General MCP** (`autoxgb mcp`):
  - Tools: `profile_dataset`, `train_model`, `get_job`, `list_models`, `get_model`, `inventory`, `predict(model_id, path|records, max_rows=100)`, `explain_model`, `generate_model_card`, and others.
  - Resource: `autoxgb://models/{model_id}/card`.
  - `train_model` cannot select purged CV (open as #69).
- **CLI:** `autoxgb train DATA TARGET --cv purged_kfold --label-horizon --embargo --time-column ...`, `autoxgb explain`, `autoxgb inventory --json`. There is no plain `predict` command.
- **Files:**
  - Experiment layout: `<AUTOXGB_HOME>/experiments/<id>/` holds `ledger.jsonl` (entries with `prev_sha256` and `entry_sha256`), `data/<sha256>.csv`, `cards/<model_id>.md` and `inventory/<model_id>.json` (schema `docs/schemas/inventory.schema.json`).
  - Model files: `model.pkl` with `model.pkl.sha256`, and `model.pkl.sig` (HMAC) when `AUTOXGB_MODEL_SIGNING_KEY` is set.

**What shadowdesk stores.**

- **Knowledge base:** a `model` reference item with:
  - the model id;
  - `upstream_hash: sha256:<model.pkl.sha256>`;
  - `manifest.data_sha256`;
  - the experiment ledger's last `entry_sha256`;
  - the inventory JSON (shadowdesk sha256);
  - the Markdown model card (shadowdesk sha256).
- **Journal:** a shadow or paper decision that used a score cites the model item. Log the score inputs' hash next to it.
- **Security:** treat `model.pkl` as code, because it is a pickle. Load only models whose sha256 matches the knowledge item.

**Gaps upstream.**

- **"Market returns and direction template."**
- **"One artefact manifest per model."**
- **"Machine-readable model card (JSON with schema)."** Related to #130.
- **"Non-pickle model format option."**
- **"`autoxgb predict` CLI with keyed predictions."**
- Already open upstream:
  - purged CV over MCP: #69;
  - auth for serve and MCP HTTP: #76;
  - forward-return leakage: research #21 and #126, prototype PR #371.

### regulog

**One line.** Compliance checks inside AI agent frameworks: adapters for LangChain, LangGraph, CrewAI, AutoGen and the Claude Agent SDK, plus proof records, with carveout packs as an optional backend.

**Role in shadowdesk.** regulog is the bridge that runs a carveout pack as a Claude Agent SDK `PreToolUse` hook on the agent's order tool, and writes a proof record. Its own Datalog engine and sample packs are not useful for trades. They are retail-advice demos, with no numeric comparisons or negation.

For the journal, shadowdesk should call carveout directly. Two regulog problems make it a poor journal source today:

- `ComplianceGate.result_payload()` drops the carveout `decision_id` and decision record (open as #59).
- The gate and guard never save proof records.

**Modes.** shadow and paper (as an agent-side guard, advisory), live (after #59 and the sink gap below are fixed).

**Integration surface today.**

- **Claude Agent SDK** (`packages/regulog-integrations/src/regulog_integrations/claude_sdk.py`):
  - `RegulogToolGuard(gate, matcher="mcp__broker__place_order", describe=...)` with `.hooks()`, which returns `{"PreToolUse": [HookMatcher]}`. It fails closed, and denies with `permissionDecision: "deny"`.
  - `RegulogMcpServer`, an in-process server with tools `regulation_search`, `compliance_verify` and `grounded_response`.
- **carveout bridge** (`packages/regulog-carveout/src/regulog_carveout/`):
  - `CarveoutVerifier(pack, facts=..., require_approved=True).check(text, facts=...)` returns a result carrying a `.carveout` dict with `decision_id`, `pack_digest` and `decision`.
  - `make_record(result)` builds the proof record, kind `regulog.carveout/v1`.
  - A re-run function in the same module re-executes a stored record and compares it.
- **CLI:**
  - `regulog verify --rules-pack carveout:<id> --facts <JSON, or a file reference> --persist DIR --json`;
  - a re-run subcommand that re-checks a saved proof file;
  - `regulog mcp`, with tools `list_rule_packs`, `describe_rule_pack`, `check_action`, `guide`, `run_demo`, plus a proof re-run tool.
- **HTTP:** `regulog-server`, with `POST /v1/verify`.

**What shadowdesk stores.**

- **Journal:** the carveout decision record taken from `result.carveout["decision"]`, cited by `decision_id`. The regulog proof record has no self-hash and a timestamp-plus-uuid id, so shadowdesk's own chain gives it integrity.
- **Knowledge base:** the same `rule_pack` items as under carveout, using the `carveout:<pack>` digests from `rule_pack_digests`.

**Gaps upstream.**

- **"Per-call structured facts in `ComplianceGate.guard` and `RegulogToolGuard` (`facts_from=`)."**
- **"Decision sink callback (`on_decision(record)`)."**
- **"Proof records: `record_sha256` and a verify-record command."** Related to #47.
- **"Datalog `parse()` fails on multi-argument body atoms."**
- **"Deterministic `derivation_steps` order."**
- Already open upstream:
  - adapters dropping carveout evidence: #59;
  - `--persist` storing a name instead of a hash: #7;
  - a trading example: #37 and #23.

### closegate

**One line.** A policy gate for finance AI agents: segregation of duties, materiality, human sign-off, an append-only audit table and an MCP server. It is built around reconciliation and accounts payable.

**Role in shadowdesk.**

- **(a) As mandate sign-off: no.** closegate has no signing of documents. A "human" is whoever sets `CLOSEGATE_ACTOR_ID` or the `X-Actor-Id` header, so one operator can act as two humans. shadowdesk mandates need real signatures, such as SSH or Ed25519 signatures checked against registered keys. shadowdesk has to build that itself.
- **(b) As the live order gate: only coarse.** The generic part is the tool-call gate, `POST /gate/tool-call`.
  - **What it can do:**
    - allow or deny by tool-name glob;
    - hold a write above one global materiality amount, or marked `require_approval`, for a human;
    - bind the approval to a sha256 fingerprint of the exact call;
    - deny unknown tools by default.
  - **What it cannot do:**
    - per-symbol, cumulative, daily, position or rate limits;
    - matching an approval to a retry whose client order id or timestamp changed;
    - approvals shorter than a 24-hour TTL.
  - Each call opens SQLite, re-applies the schema and scans the audit table for approvals. That is fine for tens of decisions a minute, and not for fast order flow.
- **Patterns worth copying:**
  - approvals bound to a call fingerprint, single-use, with approver different from requester;
  - fail-closed `PreToolUse` hook;
  - `actor suspend|resume` as an agent kill switch that survives restarts.
- **Audit table:** it is append-only through SQLite triggers, but **not hash-chained**, although several docs pages say it is.

**Modes.** paper and live (as an optional external hold for actions above the mandate, such as raising a limit), post-mortem (audit export).

**Integration surface today.**

- **HTTP:** `closegate-engine mcp serve --transport http`.
  - Request: `POST /gate/tool-call` with body `{tool_name, tool_input, session_id?, tool_use_id?, harness?}` and header `X-Actor-Id: llm:<name>`.
  - Response: `{decision: allow|deny|requires_human_approval, reason, rule_text, rule_source, audit_id, request_id?, approve_command?}`.
  - Code: `packages/closegate_engine/src/closegate_engine/toolgate.py` and `mcp_server/transport.py`.
- **Map file:** `CLOSEGATE_TOOL_GATE_MAP`, example at `examples/harness-hook/tool-gate.yaml`.
- **Hook:** `hooks/closegate_gate_hook.py`, wired through `hooks/hooks.json`.
- **CLI:**
  - `closegate-engine toolgate check|pending|approve <id> --rationale`;
  - `closegate-engine actor suspend|resume|list`;
  - `closegate-engine audit tail`.
- **MCP:** 19 tools, all for reconciliation and accounts payable (`run_recon_pass`, `confirm_match`, `ap_submit_payment_run` and others). None applies to trading.

**What shadowdesk stores.** If used, store closegate's `audit_id` and `request_id` next to shadowdesk's own journal entry for the approval. Also store the sha256 of the map file as a `gate_config` knowledge item, because closegate does not record it on tool-call rows.

**Gaps upstream.**

- **"Hash-chain `audit_events` and make `audit verify` check the chain."** Related to research #16.
- **"Signed human approvals for toolgate."** Related to #95.
- **"Tool-gate map: per-rule limits, numeric predicates and rolling sums."** Related to #94.
- **"Approval binding on chosen fields, with a configurable TTL."**
- **"Tool-call gate as a library, plus a latency benchmark."**
- **"Docs: remove hash-chain claims the code does not back."**
- Recording the policy fingerprint on decisions is #31; extend it to tool-call rows.

### regulus

**One line.** An EU and UK compliance plane for Google ADK agents, in Java 21. It has a hash-chained audit trail, kill switches, model-risk tiers, PII redaction and evidence mapped to FCA, PRA, DORA, the EU AI Act and GDPR.

**Role in shadowdesk.** regulus is mostly a **shared format and a pattern**, not a running part.

- **There is a language-neutral surface:** `regulus-server`, an HTTP API with OpenAPI, and a Python client. But its controls do not fit trading:
  - The tool check sees only the tool name, never the arguments.
  - Policy rules can only test equality.
  - The kill switch is in memory and is lost on restart.
  - Kill-switch changes are not written to the audit chain.
  - "Operator" and "confirmed" are unauthenticated strings.
- **The audit chain format is the most useful part:**
  - The hash is `sha256(prev_hex + "|" + canonical_json(event))`, with a genesis of 64 zeros.
  - Rows are JSONL with `chainIndex`, `previousEventHash` and `eventHash`.
  - `regulus audit verify <file>` checks a chain.
  - If shadowdesk wrote its journal in this format, regulus could act as an independent outside verifier.
- **Kill-switch design to copy:** scopes checked in order (`global`, `app:`, `tenant:`, `agent:`), and deactivation needs a second operator.
- **PII redaction** covers UK identifiers. It is not relevant to trade data, and its 8-digit patterns may match dates.

**Modes.** live (as an external check of the journal chain), post-mortem (evidence).

**Integration surface today.**

- **HTTP API.** Start it with `java -jar regulus-server.jar serve --profiles ... --token ... --audit-file ...`. The OpenAPI file is `platform/server/regulus-server/src/main/resources/openapi.yaml`. Endpoints:
  - `POST /v1/check {phase, context, target, texts, confirmation}` returns `{decision, control, code, reason, clause, redactions, audit{chain_index, event_hash, prev_event_hash}}`.
  - `POST /v1/audit/events`.
  - `GET /v1/kill-switch/{scope}`.
  - `POST /v1/kill-switch/{scope}/activate|deactivate|confirm`.
- **Python client:** `adapters/python/src/regulus_adk/client.py` (`RegulusClient`). It hard-depends on `google-adk`.
- **Audit format:**
  - Code: `platform/core/regulus-ai-observability/.../audit/integrity/HashChainAuditChain.java`.
  - Example: `examples/audit-chain/chain.jsonl`. It was re-checked in Python with compact JSON, and it matches.
  - The canonical form is Jackson's output, not a written specification.
- **Model-risk tiers:** `EXPERIMENTAL < STANDARD < REGULATED < HIGH_RISK`, set with `--model-tier id=TIER` and `--model-inventory`. The inventory flag reads autoxgb inventory JSON. This is relevant only if shadowdesk routes its own LLM calls through regulus.

**What shadowdesk stores.** A `chain_checkpoint` journal entry: the journal head hash, plus the result of an external `regulus audit verify` run if one was made.

**Gaps upstream.**

- **"Persistent kill-switch store for regulus-server."**
- **"Write kill-switch changes into the audit chain."**
- **"Pass tool arguments to `/v1/check` and add numeric policy conditions."**
- **"`regulus-server --policy` to load custom PolicySets."**
- **"Framework-free Python client."**
- **"Written audit-chain canonical form plus a Python reference verifier."**
- **"JsonlAuditSink: continue the chain across restarts."**
- **"Opt-in auditing of allowed checks."**
- Already open upstream:
  - operator authorisation: #87;
  - per-event signatures: #23;
  - service principals bypassing dual control: #143 and PR #162.

### bondfoundry

**One line.** An AI assistant for the buy-side fixed-income desk: bond valuation and risk, FIX order checks, and policy-gated MCP tools mapped to the FINOS AI Governance Framework.

**Role in shadowdesk.** No direct integration. Everything that runs is fixed income.

- **FIX checks do not apply.** `bondfoundry_fix.fields.validate_new_order_single` accepts only FIX 4.4 NewOrderSingle, requires tag 55 to be a 12-character ISIN, and uses the bond notional formula `qty × price / 100`. The FIX acceptor receives orders from an OMS; it does not send them to a broker. None of this transfers to IBKR, Alpaca, Kite or crypto exchanges.
- **Two parts are worth copying:**
  - **The policy gate**, `bondfoundry_policy.gate.evaluate(op, actor, rationale, config, ledger)`. It has tool tiers T0 to T3, materiality holds for LLM actors, an LLM blocklist, and a session ledger that sums notional so an order cannot be split to dodge a threshold. Decisions are `Allow`, `RequireHumanApproval`, `RequireDualHumanApproval` or `Deny(clause)`. It is pure and asset-neutral, but the tool tier table is hard-coded.
  - **The audit hash chain:**
    - `row_hash = sha256(prev_hash + "|" + canonical_json)`, chained per tenant;
    - a stateless verifier, `desk/governance.verify_audit_chain(rows)`.

  These are close to what shadowdesk's journal needs.
- **The REST route `POST /api/v1/trades` bypasses the policy gate.** Only MCP calls are gated, so do not copy the REST path.

**Modes.** None directly. As a reference design: the gate in paper and live.

**Integration surface today.**

- **Desk MCP** (`bondfoundry-mcp --mode desk`, stdio): `check_policy`, `verify_audit_chain`, `validate_fix_order`, `build_fix_order`, `aigf_lookup`, and bond analytics tools.
- **CLI:** `bondfoundry-desk policy --tool --actor-kind --notional --json`.
- **Policy file:** `config/policy.yaml`.

**What shadowdesk stores.** Nothing at runtime. If shadowdesk adopts the gate tier model, cite bondfoundry's commit and `gate.py` in the design note.

**Gaps upstream.**

- **"Pluggable tool-tier registry so `evaluate()` works for non-bond tools."**
- **"Gate `POST /api/v1/trades` through the policy gate."**
- **"Policy file sha256 in `check_policy` output and audit rows."**
- **"Durable session aggregate ledger."**
- **"Time-window blackout clause."** Related to #28.
- **"Asset-class-neutral FIX NewOrderSingle validation."** Low priority.

### regllm

**One line.** Turns regulation into fine-tuning and evaluation data for major training services: Azure Foundry, Bedrock, Vertex, TRL, Tinker, NeMo Gym and others.

**Role in shadowdesk.** Later: training or evaluating a **desk compliance model** from two sources:

1. MiCA Title VI and other provisions pulled from lexcore, through regllm's lexcore adapter;
2. shadowdesk's own journal. Each gate decision (proposal, facts, verdict, cited provisions) becomes a `compliance_check` record.

This works partly today. `regllm validate`, `stats`, `export` and `eval` accept any `records.jsonl` and `provisions.jsonl` that pass the schema, so shadowdesk can write them itself.

**Limits.**

- The grader only knows Yes and No, while gate outcomes include escalate and size-down.
- Splits are by citation hash, not by time. A trading dataset must be split by time.
- The `grounded` check rejects rationales full of prices and symbols.
- There is no PII scrubbing. shadowdesk must remove account ids, wallet addresses and keys before export.

**Modes.** post-mortem, and later research (evaluating the agents that propose trades).

**Integration surface today.**

- **CLI** (`regllm/cli.py`):
  - `regllm build --source lexcore --path <lexcore>/corpus -o OUT`;
  - `regllm validate RECORDS --provisions P`;
  - `regllm export RECORDS --to trl-sft|bedrock|vertex|... -o DIR`;
  - `regllm eval PREDICTIONS --records R --json`.
- **Schemas** (`regllm/schema.py`, version 1):
  - `Provision`: `jurisdiction`, `regulator`, `instrument`, `provision_id`, `text`, `position`, and more.
  - `Record`: `id`, `task`, `messages`, `reference`, `citations`, `provenance{citation: "sha256:<hex>"}`, `split`, `generator`, `metadata`.
  - Unknown fields are rejected.
- **Grader:** `regllm/graders.py grade(record, answer)`, deterministic, scoring verdict, citation and grounding.
- **lexcore adapter:** `regllm/sources/lexcore.py`. It loads every text row; `--articles` is ignored.

**What shadowdesk stores.**

- **Knowledge base:** a `dataset` reference item for each exported set: the sha256 of `records.jsonl`, the journal range it came from, and the redaction rules used.
- **Journal:** an `eval_run` entry citing the dataset and model items.

**Gaps upstream.**

- **"Accept externally written decision records in `build` (a RecordSource plug-in)."**
- **"Entry-point plug-ins for sources."**
- **"Multi-label verdict grading (approve, reject, escalate, modify)."**
- **"Time-ordered and grouped splits."**
- **"`generator: human` with its own grounded threshold."**
- **"Document one hash form shared with lexcore."**
- Already open upstream:
  - redaction via regulus: #57, part of #54;
  - lexcore filtering: `--articles` silently ignored, #23.

### eventindex

**One line.** An event-risk toolkit for corporate treasury: model exposures to dated regulatory and macro events, hedge them with yes/no event contracts, check hedge orders against a compliance policy, and simulate outcomes.

**Role in shadowdesk.** **No integration today.**

- **It is not an event calendar.** The only events are five hard-coded demo "surfaces", such as `FED-RATE-MAR-2025` and `CPI-PRINT-Q1-2025`. Their dates are `now + N days`, so they move every day. Replacing this demo data with storage is open as #16.
- **No crypto events:** no token unlocks, listings or network upgrades.
- **Blackout rules are never checked.** The policy has `BlackoutPeriod` and `PreEventFreeze` rule types (`crates/compliance-router/src/policy.rs`), but `ComplianceChecker::check` never evaluates them.
- **The audit ledger uses Rust's `DefaultHasher`**, a 64-bit SipHash. It is not cryptographic and not stable across Rust versions.

Once these change, eventindex is the natural source for a "no new risk into FOMC or CPI" rule and for event-risk notes.

**Modes.** None today. Later: shadow, paper and live (blackout checks), research (event-risk notes).

**Integration surface today.**

- **MCP** (`crates/mcp-server/src/lib.rs`, all read-only): `list_surfaces`, `get_market_snapshot`, `list_hedgers`, `get_portfolio`, `get_portfolio_summary`, `get_unhedged_exposures`, `get_compliance_policy`, `check_order_compliance`, `simulate_hedge_scenario`.
- **OpenAPI:** `openapi/eventindex.openapi.yaml`. It includes `/api/v1/surfaces`, `/api/v1/portfolio/{hedger_id}/timeline` and `/api/v1/analytics/prices/{id}/ohlcv`.
- **Python SDK:** `sdk/python/src/eventindex_client/client.py` (`EventIndexClient`), plus `to_parquet` and `to_duckdb` in `export.py`.

**What shadowdesk stores.** Nothing yet. Later: an `event_set` knowledge item holding the canonical JSON of the scheduled events, its sha256, and the policy hash. Gate decisions inside a blackout window would cite it.

**Gaps upstream.**

- **"Load a scheduled event calendar from a file, with absolute dates."** Related to #16.
- **"Enforce `BlackoutPeriod` and `PreEventFreeze` in `ComplianceChecker`."**
- **"Generic `check_event_window` MCP tool."**
- **"Replace `DefaultHasher` with SHA-256 in the audit ledger and snapshot manifests."**
- **"Content digests for event sets and the policy."**
- **"Crypto and macro event categories."**
- **"Deterministic `simulate_hedge_scenario` ids."**
- Loading the policy from a file is already open as #21.

### governed-by-design

**One line.** An open book series from Esploro Group Press on building compliant AI agents in financial services. The UK banking volume is in draft; other jurisdictions are proposed.

**Role in shadowdesk.** shadowdesk's `docs/controls.md` can map each control to a chapter id and section. Chapter ids such as `GOV-9`, `ARC-8` and `IMP-10` are stable, and the objective keys in `tools.yml`, such as `kill-switch`, `policy-gate` and `backtest-overfitting`, can be cited too.

| shadowdesk control | Chapter and section |
|---|---|
| Signed mandate and authority limits | `GOV-3`: "SM&CR Accountability for AI", "Risk Appetite for AI". `GOV-9`: "Decision Controls", "Transaction Limits". `ARC-5`: "Policy Lifecycle" |
| Deterministic risk gate | `GOV-9`: "Processing Controls". `ARC-3`: "Making Controls Unskippable". `ARC-5`: "Policy Enforcement Model". `IMP-5`. Code: `code/implementation/policies/payment/limits.rego` |
| Kill switch | `GOV-9`: "Kill Switches", "Circuit Breakers". `ARC-8`. `IMP-10`. `IMP-20` runbooks |
| Hash-chained journal | `GOV-10`: "Audit Evidence Requirements", "Evidence Retention". `ARC-3`: "Mandatory Audit Trail". `IMP-16` |
| Model risk and backtest overfitting | `GOV-4` (SS1/23 principles). `IMP-15`. `tools.yml` control `backtest-overfitting` |
| Mode ladder | Closest: `GOV-3` "Governance Intensity: The Tiered Approach", `GOV-12` "Stage 8: Phased Deployment", `ARC-12` "Canary Deployment". There is no shadow or paper stage |
| Segregation of duties | `GOV-3` "Three Lines of Defence"; glossary; exercise ARC-5 5.3 |

**Not covered:** algorithmic trading controls (UK MAR 7A, MiFID RTS 6) and market-abuse surveillance. Both belong to the proposed capital-markets volume, open as #38.

**Licence.** The text is CC BY-NC-SA 4.0, so link and cite it, but do not copy text into shadowdesk. The code under `code/` is Apache-2.0.

**Modes.** Documentation for all modes.

**Integration surface today.** Files only: `latex/<book>/chapters/<ID>.tex`, `tools.yml` (schema `scripts/schema/tools.schema.json`) and `verification/uk/<ID>.yml`.

**What shadowdesk stores.** `control_ref` knowledge items such as `gbd:GOV-9#kill-switches`, pinned to the book commit. A mandate's control list cites them.

**Gaps upstream.**

- **"Machine-readable control catalogue with stable control ids."**
- **"Autonomy ladder: shadow and paper stages before live."**
- **"Tamper-evident journal pattern in IMP-16."**
- **"Segregation of duties as its own GOV-9 subsection."**
- Algorithmic trading controls and market-abuse surveillance belong in #38. Comment there rather than file new issues.

### .github (org profile and notes)

**One line.** The org profile, community files and notes.

**Role in shadowdesk.** Conventions for launch, not a runtime integration:

- an `AGENTS.md` with build, test and lint commands;
- labels: `good first issue`, `help wanted`, `research`, `agent-ready`, `integration`;
- a contributor wall in the README and on the org wall;
- a "not investment advice" line, and no views on specific securities;
- a line in the profile's "Open source" table;
- an entry in `.claude-plugin/marketplace.json` if shadowdesk ships as a plugin.

Integration rules (`notes/contributing-paths.md`):

- each `integration` issue wires one project into another and lands as an adapter in the consuming project, here shadowdesk;
- the upstream change needs an issue in that repo first.

`notes/lean-for-finance.md` sets honesty rules that shadowdesk should follow if it ever proves gate properties in Lean. For example: "the mandate limit is never exceeded" is a claim about the model, not about the running code.

**Modes.** None. **Integration surface.** None. **Stores.** Nothing. **Gaps.** None to file. After launch, add shadowdesk to the profile table and to `notes/ai-in-finance.md`.

### awesome-ai-governance-finance

**One line.** A curated list of regulation, frameworks, tools and research for governing AI in financial services.

**Role.** This is the best place to list shadowdesk once it is public, under "Open-source tooling > Guardrails and runtime controls". The deterministic gate, signed mandate and kill switch fit there. Rules:

- one entry per PR;
- one factual sentence;
- affiliation disclosed;
- the entry ends with "(maintained by the list authors)";
- affiliated entries must not dominate a section.

No integration otherwise.

**Gap (later, do not file now).** The list has nothing on MAR 7A, RTS 6 or MiCA guidance, and no section for trading controls. A new section needs three entries, mostly from outside the org.

### awesome-regulation-as-code

**One line.** A curated list of tools, standards and data for machine-readable and executable financial regulation.

**Role.** Weak fit. shadowdesk would qualify for "Controls as code" only if it publishes its mandate and rule formats as a documented, reusable schema. No integration.

### awesome-formal-methods-finance

**One line.** A curated list of formal methods applied to finance.

**Role.** shadowdesk qualifies only after it ships kernel-checked properties of its gate or mandate. It would then go under "Trading systems and market mechanisms" or "Lean 4 > Markets and DeFi". No integration until then.

---

## Knowledge flow

| Artefact type | Source repo | Where shadowdesk stores it | How it is hashed or pinned | Who reviews it | Decisions that cite it |
|---|---|---|---|---|---|
| Regulatory provision | lexcore | KB `refs/provisions/<id>.md` (front matter only; text only if `store_text`) | `lexcore-sha256:` of whitespace-collapsed text, plus doc `content_digest` and lexcore commit. Reject `e3b0c442…` | Mandate signer when adding to a mandate; compliance reviewer | Gate verdicts, mandates, post-mortems |
| Rule pack | carveout | KB `refs/rule-packs/<pack>-<version>.md` | `pack_digest` (carveout canonical sha256) and carveout commit | Mandate signer; a person approving draft rules | Every carveout check in the journal |
| Rule verdict | carveout (directly, or through regulog) | Journal entry payload | `decision_id`, plus shadowdesk sha256 of the canonical record | Gate (automatic); human on `escalate` | Order approve or reject entries |
| Proof record | regulog | Journal entry payload | No upstream self-hash: shadowdesk sha256 of the canonical JSON; cites `rule_pack_digests` | Gate | Agent-side pre-order checks |
| Signal | sigc | KB `refs/signals/<name>.md` plus the `.sig` file in git | `blake3:` strategy hash, shadowdesk sha256 of the bytes, `ir_format_version`, sigc commit | Strategy owner | Strategy cards; sim to shadow promotion |
| Backtest result | sigc | KB `research/backtests/<id>.md` with JSON attached | shadowdesk sha256 of the JSON; data `blake3`; session ledger head | Strategy owner; mandate signer at promotion | Promotion entries |
| Model | autoxgb | KB `refs/models/<model_id>.md` | `model.pkl.sha256`, `data_sha256`, ledger `entry_sha256` head, inventory sha256 | Model owner; mandate signer for use in paper or live | Shadow and paper decisions that use scores |
| Model card | autoxgb | KB, attached to the model item | shadowdesk sha256 of the Markdown | Model owner | Promotion entries |
| Leakage report | autoxgb | KB `research/` note | shadowdesk sha256 of the JSON | Model owner | Model promotion |
| Event set | eventindex (later) | KB `refs/event-sets/<date>.md` | shadowdesk sha256 of canonical JSON; upstream digest once added | Desk operator | Blackout denials |
| Gate config | closegate (if used) | KB `refs/gate-config/` | shadowdesk sha256 of the map file | Mandate signer | Held-action approvals |
| Audit checkpoint | regulus format | Journal `chain_checkpoint` entry | Journal head hash; external `regulus audit verify` result | Operator | Post-mortems, evidence |
| Control reference | governed-by-design | KB `refs/controls/<id>.md` | Book commit and chapter id (`gbd:GOV-9`) | Maintainers | Mandates, `docs/controls.md` |
| Training or eval set | regllm (built from the journal) | KB `refs/datasets/<id>.md` | sha256 of `records.jsonl`; journal sequence range; redaction rules | Compliance reviewer (redaction check) | Eval runs |
| Mandate | shadowdesk itself | KB `mandates/<id>.md` | git commit plus a detached human signature | The human who signs | Every live order |

---

## Suggested build order

### v0.1 (sim, shadow, paper)

These need nothing from upstream.

1. **lexcore provision references.** Read the corpus JSONL or call `lexcore show --json`, and write `regulatory_provision` knowledge items. Refuse empty-hash container ids. Install from a pinned git commit.
2. **carveout `eu-mica-market-abuse` checks in advisory mode.** Call `carveout.check(..., require_approved=False)` in-process, and write the decision record to the journal, cited by `decision_id`. Label the result advisory: all rules are drafts, and the facts are the agent's own assertions. Start with the insider-dealing and false-signal facts the desk can actually state, for example whether the agent had non-public information (normally `false` with a reason) and whether an order would trade against the desk's own resting order.
3. **sigc for research and sim of cross-sectional ideas.** Use the MCP `run_backtest` and session tools. Write a pivot step from the Parquet cache to sigc's wide panel. Store the `provenance` block with each backtest. Treat Sharpe and turnover as daily-equity scaled until periods per year is configurable. Do not touch `sig_runtime::integrations`.
4. **autoxgb governed experiments.** Use the governed MCP or the Python API with `cv="purged_kfold"`, `label_horizon` and `embargo`. Write `model` knowledge items from the sidecar sha256, data sha256 and ledger head. Load pickles only after the hash matches.
5. **Journal format.** Write journal rows so that a regulus-format verifier could check them: `prev|canonical_json` sha256, genesis of 64 zeros. Document the canonical form (RFC 8785) yourself. bondfoundry's verifier is a second reference.
6. **`docs/controls.md`** mapping controls to governed-by-design chapter ids.

### v0.2 (live)

1. **carveout in blocking mode.** Do this only after a person has reviewed the rules shadowdesk relies on: through a reviewed fork, or upstream once the approval overlay and digest pin exist. Pin `pack_digest` in the mandate.
2. **regulog `RegulogToolGuard` on the agent's order tool**, as a second line inside Claude Code. It needs regulog #59 plus the `facts_from` and `on_decision` gaps fixed first.
3. **Human approvals for actions above the mandate.** shadowdesk signs approvals itself. closegate's tool-call gate is an option only if it gains signed approvals, field-subset binding and a short TTL. Copy its fingerprint-bound, single-use approval design either way.
4. **Kill switch.** Build it in shadowdesk. Copy the regulus scope order and closegate's persistent `actor suspend`. Do not depend on regulus-server until its kill switch is persistent and audited.
5. **External chain check.** An optional scheduled `regulus audit verify` over a journal export, once regulus documents its canonical form.

### Later

1. **eventindex blackout windows**, once it has a real calendar and enforces blackout rules.
2. **regllm evaluation sets** from the journal, once it supports external records, multi-label verdicts and time splits. Redact before export.
3. **lexcore MAR, MiFID RTS 6 and Reg SHO pins, then the matching carveout packs.** These unlock equity venues: IBKR, Alpaca, and Kite (which would also need SEBI).
4. **Listings** in awesome-ai-governance-finance, and the org profile, once shadowdesk is public.
5. **Lean proofs of gate properties.** If done, this opens an awesome-formal-methods-finance listing, under the lean-for-finance honesty rules.

---

## Upstream issue list

All drafts below were checked for duplicates on 2026-12-21. Each repo's open issues and PRs were searched with `gh issue list --search` and `gh pr list --search`, using the main symbol and topic words. Each issue has a status:

- **New**: nothing similar is open.
- **Related #N**: overlaps an open issue. File it as new, but link that issue.
- **Duplicate of #N**: do not file. Comment on the existing issue instead.

Per the org's integration rule, each issue that comes from shadowdesk should say so, and link the shadowdesk integration issue once the repo is public.

### carveout

1. **Deployer approval overlay: approve rules without forking a pack.** Related #26.
   > Every rule in every pack is `status: draft`. With the default `require_approved=True`, every in-scope check returns `escalate`, so a host cannot run a blocking gate without forking the pack. Accept a separate approval file, keyed by rule id, `cited_sha256` and pack digest, that `check()` reads. A rule whose cited text changes drops back to draft, as today.
2. **`load_pack`/`check`: optional expected `pack_digest` pin.** Related #27.
   > `pack_digest` is computed in `src/carveout/provenance.py` but never compared with an expected value. Add `load_pack(..., expect_digest=)` and `carveout check --pack-digest`, and fail closed on a mismatch. This lets a host's knowledge base pin a hashed pack reference.
3. **eu-mica-market-abuse: encode Art 91(3)(a) and Art 91(3)(b)(i)-(iii).** New.
   > The corpus already pins `eurlex:32023R1114:art91(3)(b)(i)`-`(iii)`, but no rule cites them. They cover order placement, cancellation or modification that disrupts a platform, obscures genuine orders or creates false signals. These clauses matter most for agent order flow. Attempts under Art 89(2) and 91(1) are also unencoded.
4. **Docs: which market-abuse facts a pre-trade system can establish.** New.
   > Facts such as `conduct.false_or_misleading_signal` and `info.likely_significant_price_effect` are judgements. Publish a per-fact class for each one: machine-derivable from order data, needs an attestation, or needs a reviewer. Hosts would then not present guesses as certain.
5. **New pack: US Reg SHO (17 CFR 242.200(g), 203(b)(1), 204) and Rule 105.** New. Depends on lexcore issue 6 below.
   > These are per-order equity rules: short marking, locate, close-out, and short sales before offerings. Neither the packs nor the vendored corpus have them. Ingest eCFR part 242 in lexcore first.
6. **New pack: EU MAR 596/2014 Arts 7, 8, 12, 14, 15 (and UK MAR).** New. Depends on lexcore issue 1 below.
   > MiCA Title VI covers crypto-assets only. Market abuse in equities and derivatives has no coverage.
7. **Make `mcp` an optional extra.** New.
   > `mcp>=2.3,<3` is a hard dependency, so embedding `carveout.check` in a trading process pulls in the MCP SDK. Move it to `carveout[mcp]`. Also cache loaded packs in the MCP server, which reloads the pack on every call.
8. Fact schema export. **Duplicate of #1 and #13.** Do not file; comment there with the host use case.

### lexcore

1. **Pin MAR (Regulation (EU) No 596/2014) with the eurlex connector.** Related #8 (the G20 tracker) and #33.
   > Crypto desks that also trade EU-listed instruments need MAR Arts 7, 8, 12, 14, 15 and 16. MAR is neither in the register nor in the corpus. The eurlex connector exists, so this needs an ingest and a register entry.
2. **Pin MiFID II Art 17 and RTS 6 (Delegated Regulation 2017/589).** New.
   > `eu-mifid2` exists only as a register entry. RTS 6 Arts 15-19 (pre-trade controls) and Art 12 (kill functionality) are the EU counterpart of 15c3-5. They are what a deterministic risk gate should cite.
3. **Observations for MiCA Title VI (Arts 89, 91, 92) and Rule 15c3-5.** Related #7.
   > Both are pinned but have no Lean module and no written observations. Observations alone, without proofs, would already give downstream gates a recorded reading of each clause to cite.
4. Container rows hashing to the empty string. **Duplicate of #100.** Do not file.
5. **Versioned corpus releases with a top-level `corpus_digest`.** New.
   > There are no tags or PyPI releases, so consumers can only pin a commit. Add a `corpus_digest` field to `MANIFEST.json` that covers every document's `content_digest`, and attach the corpus tarball to tagged releases.
6. **Pin eCFR 17 CFR part 242 (Reg SHO, Rule 105).** New.
   > This is needed before carveout can have per-order equity short-sale packs. The `ecfr` connector already covers parts 230 and 240.
7. **Stable citation-reference schema (`lexcore-ref/1`) and `lexcore verify-ref`.** Related #77.
   > Downstream knowledge bases (shadowdesk, regulog, regllm) each store `{id, sha256, doc, as_of, content_digest, source_url, licence}` differently. Publish one small schema, and a command that checks a reference file against the corpus.
8. **Filtered export: `lexcore export --jsonl --filter doc=...,path=art8*`.** Related #77.
   > Today consumers either glob the JSONL files or call `show` once per id. A filtered export suits search-index and Parquet ingest.

### sigc

1. **Export target weights per bar (CLI, MCP and pysigc).** Related #32.
   > `SignalPanel.weights` is computed but never emitted, and `BacktestReport.positions` is always `None` (`crates/sig_runtime/src/backtest.rs` line 51). Emit a long-format `date, asset, signal, weight` table so downstream risk gates can turn a signal into proposed orders.
2. **Configurable periods per year and a 24/7 calendar.** New.
   > 252 is hard-coded in `backtest.rs`, in the CLI rigor call, and in `crates/sig_mcp/src/core.rs`. Crypto data, which trades 365 days a year around the clock, and hourly bars get mis-scaled Sharpe, Sortino and turnover. Add a `periods_per_year=` or `calendar=` option on the `backtest` line and in the MCP tool, and record it in provenance.
3. **Long-format OHLCV Parquet input.** New.
   > Accept `timestamp, symbol, open, high, low, close, volume` Parquet, the common cache layout (ccxt and others), and pivot it to the wide close panel inside `data.rs`. This avoids a temporary wide file per run.
4. **Remove or clearly flag the stub broker and data integrations.** New.
   > `YahooFinance::get_ohlcv` returns random data, and `AlpacaBroker` returns hard-coded values (`crates/sig_runtime/src/integrations.rs`). The docs pages `integrations/alpaca.md` and `quant-guide/11-integrations.md` describe them as working. Put them behind an `unstable-stubs` feature or delete them.
5. Canonical strategy hash and IR hash in reports. **Duplicate of #27.** Comment there: the hash should survive comment and whitespace edits.
6. Configurable costs. **Duplicate of #29.**
7. Hash-chained session ledger. **Duplicate of #85.**
8. `compile --emit` writes nothing. **Duplicate of #24.**
9. pysigc on DataFrames. **Duplicate of #32.**

### autoxgb

1. **Market returns and direction template.** New.
   > No template targets trading. Add `markets_return_direction`, a long panel of `timestamp, symbol, features`. The label is the sign or size of the forward return over a horizon. Defaults: `split_by=period`, `cv=purged_kfold`, `label_horizon` equal to the horizon, and an embargo of at least the horizon. Report hit rate and information coefficient next to AUC. Note that `entity_column` would wrongly drop every symbol seen in the test window.
2. **One artefact manifest per model (`artefact.json`).** Related #130.
   > Hashes are spread across `model.pkl.sha256`, `manifest.data_sha256` and the experiment ledger. Emit one canonical JSON per model that ties together the model sha256, data sha256, card sha256, inventory sha256 and ledger head. External systems could then pin one hash.
3. **Machine-readable model card (`model_card.json` and a schema).** Related #130.
   > Cards are Markdown only. A JSON card would let a downstream gate check the validation scheme, holdout window and metrics without parsing Markdown.
4. **Non-pickle model format option.** New.
   > `model.pkl` is a pickle, so loading an untrusted file runs code, and the HMAC helps only when a key is set. Offer XGBoost UBJSON plus a JSON preprocessor spec, or make ONNX a first-class saved output.
5. **`autoxgb predict` CLI with keyed predictions.** New.
   > There is no predict command, and `validate` needs the target. MCP `predict` returns an unkeyed list capped at 100 rows. Add `autoxgb predict MODEL DATA --id-cols timestamp,symbol -o preds.parquet`, with the model hash in the output.
6. Purged CV over MCP. **Duplicate of #69.**
7. Auth for serve and MCP HTTP. **Duplicate of #76.**
8. Leakage checks for forward-return labels. **Covered by #21, #126 and PR #371.** Comment there with the trading use case.

### regulog

1. **Per-call structured facts in `ComplianceGate.guard` and `RegulogToolGuard` (`facts_from=`).** New.
   > Facts reach `CarveoutVerifier` only through its constructor or the `carveout_facts` JSON-in-text envelope. Add a `facts_from(tool_name, tool_input) -> Mapping` hook that is forwarded to `verify(..., facts=)`. An order tool's arguments then become carveout facts directly.
2. **Decision sink callback on gate and guard (`on_decision(record)`).** Related #47.
   > Adapters never save proof records. A callback that receives `make_record(result)` would let a host write each decision into its own append-only journal.
3. **Proof records: `record_sha256` over canonical JSON and a verify-record command.** Related #47.
   > `proof_id` is a timestamp plus a uuid; the docstring wrongly calls it content-addressed. Records are indented, non-canonical JSON with no self-hash. Mirror carveout's `decision_id` and `verify_record`.
4. **`PythonDatalogBackend.parse` fails on rule bodies with multi-argument atoms.** New. Confirm with a failing test before filing.
   > The body is split on `","`, so `a(X,Y), b(Y)` raises `ValueError` (`packages/regulog-core/src/regulog_core/backend.py`). Parse with balanced parentheses.
5. **Deterministic `derivation_steps` order.** New.
   > Steps come out of set iteration over hashed strings, so their order varies between processes. That breaks byte-stable records and diffs. Sort facts and substitutions.
6. Adapters drop carveout evidence. **Duplicate of #59.**
7. `--persist` stores a name instead of a hash. **Duplicate of #7.**
8. Trading example. **Duplicate of #37 and #23.**

### closegate

1. **Hash-chain `audit_events` and make `audit verify` check the chain.** Related #16 (research).
   > `AuditRepo.write` is a plain INSERT. `audit verify` only checks that the triggers fire, and it leaves a permanent probe row each time it runs. Add `prev_hash` and `row_hash` (sha256 over canonical JSON), and verify the chain. Several docs pages already claim this exists (issue 6 below).
2. **Signed human approvals for `toolgate approve` and T2/T3 actions.** Related #95 and #54.
   > Approvals trust `CLOSEGATE_ACTOR_ID`, so one operator can be two humans. Accept a detached Ed25519 or SSH signature over `{request_id, fingerprint, expires_at}`, checked against registered approver keys.
3. **Tool-gate map: per-rule limits, numeric predicates and rolling sums.** Related #94.
   > The map has one global materiality amount and an account list. Add per-rule `max_amount`, comparisons on any field path, and window sums (for example per day, per tool, per key) taken from the audit log. Without these the gate cannot limit order size or daily exposure.
4. **Approval binding on chosen fields, with a configurable TTL.** New.
   > The fingerprint covers the whole input, so any client-generated id or timestamp breaks the retry. The TTL is fixed at 24 hours. Add `bind: [paths]` and `approval_ttl` to the map.
5. **Tool-call gate as a library and Python client, plus a latency benchmark.** New.
   > Each call opens SQLite, re-applies the schema, and scans `audit_events` for approvals. Expose `decide()` without HTTP, index approvals by fingerprint, and publish p50 and p99 for `/gate/tool-call`.
6. **Docs: remove hash-chain claims that the code does not back.** New.
   > Affected pages: `documentation/about/security-review.md` (also wrong trigger names), `documentation/reference/api-stability.md` (`closegate_policy.audit.append` does not exist), `launch-announcement.md`, `data-readiness-checklist.md` and `stakeholder-briefing.md`. Also update the stale README line that says `policy.yaml` is not loaded.
7. Policy fingerprint on decisions. **Covered by #31.** Comment there asking that tool-call gate rows get the policy sha256 and the map sha256 too.

### regulus

1. **Persistent kill-switch store for regulus-server.** Related #87.
   > The server uses `InMemoryKillSwitchStore`, so a restart quietly clears an active switch. Add `--kill-switch-store <path>`, file or SQLite, and load state on start.
2. **Write kill-switch changes into the audit chain.** New.
   > The HTTP activate, deactivate and confirm handlers only `log.warn`. Emit sealed `KILL_SWITCH_*` events that carry the operator and reason.
3. **Pass tool arguments to `/v1/check` and add numeric policy conditions.** New.
   > The TOOL phase sends only the tool name, and `ValueCondition` tests equality only. Add `args` to the check request and `gt`, `lt` and `between` operators, so non-ADK callers can gate by amount.
4. **`regulus-server --policy <file|dir>` to load custom PolicySets.** New.
   > `regulus policy test` already parses rule files, but the server uses only the built-in rules.
5. **Framework-free Python client.** Related #128.
   > `regulus_adk/__init__` imports the ADK plugin, and `google-adk>=2` is a hard dependency. Ship an httpx-only client for non-ADK Python apps.
6. **Written audit-chain canonical form and a Python reference verifier.** New.
   > The hash depends on Jackson's output. Specify it (for example RFC 8785), add test vectors, and ship `verify.py`, so chains written in other languages pass `regulus audit verify`.
7. **JsonlAuditSink: continue the chain across restarts.** New.
   > The sink renames the old file and starts a new genesis chain on every restart. Use the existing `ChainHead` resume, or link files with a head record.
8. **Opt-in auditing of allowed checks.** New.
   > `Recorder.allow` writes nothing, so a caller cannot prove that a given action passed unless it records the pass itself.
9. Authenticated operators and per-event signatures. **Duplicate of #87 and #23.** See also #143 and PR #162.

### bondfoundry

1. **Pluggable tool-tier registry for `bondfoundry_policy.gate.evaluate`.** New.
   > `TOOL_TIER` is a hard-coded dict, and an unregistered tool raises. Allow tiers to be registered from YAML, so other desks can reuse the gate for tools such as `place_order` without forking.
2. **Gate `POST /api/v1/trades`, bulk and CSV upload through the policy gate.** New.
   > REST books trades with tenant and portfolio checks only (`api/routers/trades.py`). That contradicts "every tool call goes through one policy gate".
3. **Policy file sha256 in `check_policy` output and in every audit row.** Related #29.
   > External journals cannot tie a decision to the exact `policy.yaml` that produced it.
4. **Durable session aggregate ledger.** New.
   > `SessionAggregateLedger` lives in process memory, so the split-order defence resets on restart and does not work across several workers.
5. **Time-window blackout clause in the policy gate.** Related #28.
   > Add a clause type that refuses new risk inside listed windows, given as a YAML list or an external calendar hook.
6. **Fix the `audit/chain.py` docstring to match the hash construction (`prev_hash + "|" + json`).** New.
   > Third-party verifiers follow the docstring and get a different hash.

### regllm

1. **Accept externally written decision records in `build` (a RecordSource plug-in).** Related #50.
   > `build` only takes provision sources and always runs the template generator. Add a `RecordSource` protocol and `--records-from DIR`: records skip the templates but still get checks, positions and splits. This lets decision logs feed regllm.
2. **Entry-point plug-ins for sources (`regllm.sources`).** New.
   > `SOURCES` in `regllm/sources/registry.py` is a static dict. Third-party adapters cannot register without a fork.
3. **Multi-label verdict grading (approve, reject, escalate, modify).** New.
   > `graders.py` handles only Yes and No for `compliance_check`. Add a label set in the record and a generic first-token label match in every exported grader.
4. **Time-ordered and grouped splits (`--split-by time|group:<field>`).** Related #64.
   > Splitting by citation hash leaks the future into training on time-ordered data. Add splits that train before a date and evaluate after it, grouped by a field.
5. **`generator: human` and a per-generator grounded threshold.** New.
   > Only `template` and `llm:*` are allowed, and the 60 percent and 30 percent grounding checks reject human rationales that cite figures and names.
6. **Document one hash form shared with lexcore.** Related #13.
   > regllm uses `sha256:` plus NFC, and lexcore uses bare hex without NFC. Consumers that cite both need two verifiers. Write the mapping down in `docs/schema.md`.
7. Redaction before build. **Duplicate of #57 (part of #54).** Comment there: also cover wallet addresses, API-key shapes and exchange account ids.
8. Lexcore adapter ignores `--articles`. **Duplicate of #23.**

### eventindex

1. **Load a scheduled event calendar from a file, with absolute dates.** Related #16.
   > The only events are `with_sample_data()` surfaces dated `now + N days`. Accept JSON or CSV rows `{event_id, name, category, scheduled_at (UTC), source, affected_assets}` through `--events` on the API and MCP binaries.
2. **Enforce `BlackoutPeriod` and `PreEventFreeze` in `ComplianceChecker`.** New.
   > Both rule types exist in `crates/compliance-router/src/policy.rs`, but `checker.rs` never evaluates them. Emit a `BlackoutPeriod` violation when an order falls inside an event's window.
3. **Generic `check_event_window` MCP tool.** New.
   > Given an asset and a time window, return the scheduled events, without needing hedger, committee approval or MNPI context.
4. **Replace `DefaultHasher` with SHA-256 in the audit ledger and snapshot manifests.** New.
   > `crates/audit/src/events.rs` and `data-engine` snapshots use a 64-bit SipHash that is not stable across Rust versions. Ed25519 signatures do not fix the weak chain hash.
5. **Content digests for event sets and the compliance policy.** New.
   > Return `event_set_hash` and `policy_hash` with every `check_order_compliance` result, so callers can pin what they were checked against.
6. **Crypto and macro event categories.** New.
   > Add FOMC, CPI, NFP, token unlock, exchange listing and delisting, and network upgrade to the `SurfaceCategory` and `TimelineEventType` enums, plus an affected-assets field.
7. **Deterministic `simulate_hedge_scenario` ids and an `as_of` input.** New.
   > `build_scenario` uses random UUIDs and `Utc::now()`, so the same seed gives different output.
8. Load the policy from a file. **Duplicate of #21** (see also #3).

### governed-by-design

1. **Machine-readable control catalogue with stable control ids.** New.
   > GOV-9's controls are prose only, and `tools.yml` has 25 coarse objective keys. Publish `controls/uk.yml`, or OSCAL, with ids such as `GBD-GOV9-TXN-LIMITS` linked to chapter sections, so that tools can cite a control by id.
2. **Autonomy ladder: shadow and paper stages before live.** New.
   > GOV-3 has risk tiers and GOV-12 has percentage rollout. Neither covers a sim, shadow, paper, live progression with promotion criteria and evidence for each stage. Add it to GOV-3 "Tier Definitions" or ARC-12.
3. **Tamper-evident journal pattern in IMP-16.** New.
   > ARC-3 calls for an "immutable audit store", but no chapter shows a hash chain with a verifier. Add a worked design, and note the tension with GDPR erasure.
4. **Segregation of duties as its own GOV-9 subsection.** Related #64.
   > Today SoD appears only in the glossary and in exercise ARC-5 5.3. Cover proposer agent versus gate versus mandate signer versus policy author.
5. Algorithmic trading controls (MAR 7A, RTS 6) and market-abuse surveillance. **Covered by #38** (capital-markets volume). Comment there with the shadowdesk mapping rather than filing new issues.

### Awesome lists and .github

Do not file anything now. After shadowdesk is public:

- one `Add shadowdesk to Guardrails and runtime controls` PR to awesome-ai-governance-finance, disclosing affiliation;
- a profile table line and a `notes/ai-in-finance.md` line in `.github`.

The other two lists need a published mandate schema or Lean proofs first.

---

## Honesty notes

- **carveout:** every rule is a draft with no legal review. The market-abuse pack checks facts the caller asserts; it does not detect abuse.
- **Docs overstating the code:** several upstream docs pages claim features the code does not have. Use the "Integration surface today" lines above, not the READMEs. Pages that overstate:
  - sigc's docs site: `sigc validate`, `sigc schedule`, `pysigc.run`;
  - closegate's hash-chain pages;
  - eventindex's "tamper-proof" ledger;
  - bondfoundry's "every tool call" gate claim.
- **Possible bug, not confirmed:** the regulog Datalog parse bug was found by reading the code and has not been run. Confirm it with a test before filing.

---

**Not investment advice. Trading can lose money. shadowdesk is software you run yourself; it is not a fund, adviser or broker. You are responsible for your venue's terms and the rules where you live.**
