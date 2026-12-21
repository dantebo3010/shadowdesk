# Architecture

```mermaid
flowchart TB
    subgraph inputs["Inputs"]
      CFG["desk/config.yaml<br/>strategies, data, costs"]
      MAN["desk/mandate.yaml<br/>risk and options limits"]
      TEAM["desk/team.yaml<br/>people and roles"]
      KB["desk/knowledge/<br/>cards, notes, pins"]
    end
    subgraph core["shadowdesk"]
      FEED["Market data adapter<br/>read-only"]
      AG["Agent or strategy"]
      GATE["Desk gate<br/>risk engine, options gate,<br/>event risk, advisory checks"]
      OMS["Order manager<br/>state machine"]
      EXE["Execution<br/>sim, paper"]
    end
    J[("Journal<br/>hash-chained JSONL")]
    REP["Reports<br/>Markdown, JSON"]
    CFG --> FEED --> AG --> GATE
    MAN --> GATE
    KB --> GATE
    TEAM --> GATE
    GATE --> OMS --> EXE
    GATE --> J
    OMS --> J
    EXE --> J
    J --> REP
```

## Parts

| Module | Job |
|---|---|
| `config.py` | Loads the desk config, the mandate file and the selected strategy; records the mandate's SHA-256 |
| `data/` | Read-only market data adapters. Registering one with an order method raises `ReadOnlyViolation` |
| `venues.py`, `venue_types.py` | The venue protocol, capability flags and the `shadowdesk.venues` entry point group |
| `agents.py` | The built-in strategies (momentum) and the agent interface |
| `risk.py` | The risk engine: fixed checks, one reason code each |
| `options/` | Contracts, pricing, synthetic chains, templates, the options gate and the options simulator |
| `gate.py` | The desk gate: risk, options, event risk, sign-off, carveout advice, citations |
| `oms.py` | Order state machine, idempotent client order ids, reconciliation |
| `execution/` | Paper execution: Alpaca paper, IB paper, ccxt testnets. The only code allowed to call order methods |
| `journal.py`, `verify.py` | The hash-chained journal and its checker |
| `knowledge.py` | The knowledge base and its search index |
| `team.py` | Roles, segregation of duties and approvals |
| `terms.py`, `keycheck.py` | Venue terms acknowledgements, residency checks and API key scope checks |
| `mcp_server.py` | The MCP server |
| `report.py` | Markdown and JSON reports |

## The journal

Each run writes `runs/<desk>-<strategy>-<mode>/journal.jsonl`. Every line is one
record:

```json
{"seq": 12, "ts": "2026-12-01T00:00:00Z", "kind": "decision", "actor": "system:shadowdesk",
 "data": {...}, "prev": "<64 hex>", "hash": "<64 hex>"}
```

`hash = sha256(prev + "|" + canonical_json({seq, ts, kind, actor, data}))`.
The first record's `prev` is 64 zeros. This is the chain format regulus and
bondfoundry use, so their checkers can read shadowdesk journals.

Canonical JSON: keys sorted, no spaces, UTF-8 (not ASCII-escaped), floats
rounded to 10 significant digits, floats with an integral value below 1e15
written as integers, NaN and infinity written as `null`.

Record kinds include `session`, `snapshot`, `proposal`, `decision`, `order`,
`fill`, `mark`, `option_fill`, `option_event`, `reconcile`, `kill_switch`,
`kill_switch_reset`, `compliance`, `approval`, `knowledge`, `proof` and `note`. Every record has an
`actor`: `system:shadowdesk`, `agent:<name>`, `human:<name>` or
`system:<integration>`.

`shadowdesk verify RUN` recomputes every hash, checks the sequence, and reports
any knowledge item a decision cites whose content has changed since. Secrets are
redacted before anything is written; a test proves it.

## Determinism

sim takes no wall-clock time and no randomness: synthetic data uses fixed
seeds, and the clock is the bar time. Two runs of the same config give the
same journal head.

**Not investment advice. Trading can lose money. shadowdesk is software you run yourself; it is not a fund, adviser or broker. You are responsible for your venue's terms and the rules where you live.**
