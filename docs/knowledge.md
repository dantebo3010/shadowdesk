# Knowledge base

shadowdesk keeps two records of its own, and works next to a third:

| Record | Holds | Where | Changes |
|---|---|---|---|
| **Journal** | What happened: proposals, decisions, orders, fills, approvals | `runs/<run>/journal.jsonl` | Append-only, hash-chained |
| **Knowledge base** | Reviewed artefacts: strategy cards, research notes, hypotheses, post-mortems, the mandate, pins to outside artefacts | `desk/knowledge/` (Markdown with YAML front matter, in git) | Edited through git; reviewed by a person |
| **Work queue and agent memory** | What to do next, who is on it, what an agent learned along the way | grite (external, planned) or your issue tracker | Free-form |

A market-data cache (Parquet) is planned; v0.1 reads files and venues directly.

```mermaid
flowchart LR
    Q["Work queue, agent memory<br/>(grite, planned)"] -->|"finished work becomes<br/>a draft item"| KB["Knowledge base<br/>reviewed artefacts"]
    KB -->|"decisions cite<br/>id + sha256"| J[("Journal<br/>what happened")]
    J -->|"post-mortems cite<br/>run + record"| KB
    J -.->|"events to follow up"| Q
```

The rule of thumb: if it is a plan or a thought, it belongs in the queue; if a
person has reviewed it and the desk relies on it, it belongs in the knowledge
base; if it happened, it is in the journal.

## Items

One Markdown file per item, with front matter:

```yaml
---
id: strategy-crypto-momentum
kind: strategy-card
title: Crypto momentum
status: reviewed          # draft | reviewed | retired
author: human:alice       # or agent:<name>
created: 2026-12-20
reviewed: 2026-12-21
reviewed_by: human:bob
stage: shadow             # strategy cards: sim | shadow | paper | live
links: [mandate-default]
---
Free text.
```

Kinds: `strategy-card`, `research-note`, `hypothesis`, `post-mortem`,
`mandate` and `artefact`. An `artefact` item points to something outside the
knowledge base (a sigc signal file, an autoxgb model, a lexcore provision, a
carveout rule pack) with its SHA-256 and, where upstream has one, upstream's
own hash.

## Citations

Every gate decision cites the items behind it (the strategy card, the
mandate, any signal or model) by id and the SHA-256 of the file.
`shadowdesk verify RUN` reports any cited item whose file has changed since.
A strategy card must be `reviewed` before its strategy can be promoted past
shadow.

## Agents

Through the MCP server an agent can `search_knowledge`, read items and
`write_note`. Items an agent writes are always drafts with
`author: agent:<name>`. Only a person can mark an item reviewed
(`shadowdesk review`).

## Commands

```bash
shadowdesk kb check CONFIG                         # front matter, links, artefact hashes
shadowdesk kb search CONFIG "drawdown"             # SQLite FTS5, local, no network
shadowdesk kb new CONFIG --kind research-note --title "..." --as alice
shadowdesk kb pin-lexcore CONFIG PROVISION_ID      # needs the lexcore CLI; refuses an empty hash
shadowdesk review CONFIG ITEM --as bob
```

**Not investment advice. Trading can lose money. shadowdesk is software you run yourself; it is not a fund, adviser or broker. You are responsible for your venue's terms and the rules where you live.**
