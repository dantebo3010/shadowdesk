# Integrations

Every integration is optional: an extra you install, off until you configure
it, and tested with fakes so the test suite needs none of them. "Real API"
means shadowdesk calls the upstream project's own code when it is installed.

| Project | What shadowdesk uses | How | Mode | Extra |
|---|---|---|---|---|
| [sigc](https://github.com/esploro-group/sigc) | Signal files (`.sig`): look-ahead compile check, then signal values | Real compiler via `pysigc` or the `sigc` CLI; values from a reference evaluator | research, sim | none (pysigc is not on PyPI) |
| [autoxgb](https://github.com/esploro-group/autoxgb) | Model predictions as a signal; the model card's SHA-256 in each decision | Real `Workspace.get_model` and `predict` | research, sim, shadow | `autoxgb` (Python 3.12+) |
| [eventindex](https://github.com/esploro-group/eventindex) | Event risk: block or cut new exposure ahead of events | Local YAML calendar by default; the eventindex SDK's read calls when configured | sim, shadow, paper | `eventindex` |
| [closegate](https://github.com/esploro-group/closegate) | Per-order sign-off (materiality, always-human symbols, no self-confirm); the approval design for promotions | Real `closegate_policy.gate.evaluate` when installed, a local copy of its rules otherwise | shadow, paper | `closegate` (Python 3.12+) |
| [regulog](https://github.com/esploro-group/regulog) | A proof record per proposal | Real `make_proof_record` and `write_proof` when installed; same JSON shape otherwise | all | `regulog` |
| [carveout](https://github.com/esploro-group/carveout) | MiCA market-abuse rule pack `eu-mica-market-abuse` on crypto orders | Real `carveout.check`, in process | sim, shadow, paper | `carveout` |
| [lexcore](https://github.com/esploro-group/lexcore) | Pinned regulation text as knowledge items (id plus SHA-256) | The `lexcore show ID --json` CLI | research | none (lexcore CLI on PATH) |
| regulus, bondfoundry | Journal chain format `sha256(prev | canonical_json)` | Shared format, no code dependency | all | none |

External, not Esploro Group projects: [m9m](m9m.md) (workflows) and
[grite](grite.md) (work queue, planned).

## carveout: advisory only

With `carveout: {enabled: true}` in the desk config, every crypto order is
described as MiCA facts and checked against carveout's `eu-mica-market-abuse`
pack. The result (`decision_id`, pack digest, outcome) is journalled as a
`compliance` record by `system:carveout`. It never blocks or allows an order:
carveout's rules are drafts, and facts such as "secures an abnormal price"
cannot be known from one order, so it usually answers **escalate**. Reports
count the outcomes.

## lexcore: pins with a real hash

`shadowdesk kb pin-lexcore CONFIG ID` runs `lexcore show ID --json` and writes
a draft `artefact` item with the provision's id, SHA-256, as-of date, licence
and source URL. It refuses a provision whose hash is the SHA-256 of empty text:
lexcore's container rows (chapters, titles) carry that hash and cannot be cited.

## sigc: research and sim only

sigc signals are for research and sim. shadowdesk records the `.sig` file's
SHA-256 and the compile check's result with every decision. Limits to know:
sigc ranks daily cross-sections over a fixed history, its backtester has its
own cost assumption, and shadowdesk's reference evaluator supports only a
documented subset of sigc operators.

## Upstream gaps

What would let shadowdesk use each project more directly:

- **sigc**: `pysigc` exposes only `compile` and `backtest`, with no per-date
  signal or weight panel; it supports Python 3.8 to 3.12 and is not on PyPI;
  comparison operators are documented but not parsed; data paths are embedded
  in the `.sig` file. shadowdesk does not yet record sigc's own blake3
  provenance hash.
- **autoxgb**: needs Python 3.12+; model cards have no stable id; `predict`
  has side effects (it writes to the workspace). shadowdesk does not yet record
  autoxgb's leakage check or sealed holdout as knowledge items.
- **eventindex**: the client mixes read calls with `submit_order` and
  `cancel_order` (shadowdesk wraps it so only reads are reachable); there is no
  macro calendar; data is demo only.
- **closegate**: needs Python 3.12+; its vocabulary is matching and
  reconciliation; its audit log is not hash-chained; it cannot sign mandates;
  identity comes from an environment variable or header.
- **regulog**: proof records use wall-clock time and a random `proof_id`, so
  shadowdesk derives both deterministically.
- **carveout**: every rule is a draft; several facts are unknowable per order,
  so the usual answer is escalate.
- **lexcore**: container rows carry the empty-text hash.

**Not investment advice. Trading can lose money. shadowdesk is software you run yourself; it is not a fund, adviser or broker.**
