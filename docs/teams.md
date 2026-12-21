# Teams

A desk can be one person or a small team. `desk/team.yaml` says who holds
which role.

```yaml
people:
  alice: [researcher]
  bob: [risk, approver]
  carol: [admin]
```

| Role | Can |
|---|---|
| researcher | Write strategy cards, research notes and hypotheses; request promotions |
| risk | Review strategy cards and mandate changes |
| approver | Approve promotions and mandate changes |
| admin | Everything |

`shadowdesk init` writes `mode: solo`: single-user mode, where you hold every
role.

## Segregation of duties

- Whoever wrote an item or requested a promotion or mandate change cannot
  approve it.
- An approval is tied to a **fingerprint**: the SHA-256 of what is approved,
  the item's id and SHA-256, and the fields being changed. Change the item and
  the old approval no longer matches.
- An approval is **single-use**: the same fingerprint cannot be approved twice
  (the desk journal is checked).
- In single-user mode, approving your own work needs `--solo`. The journal
  records the self-approval, so anyone reading it later can see it.

This follows closegate's approval design (fingerprint, single-use, another
person), implemented inside shadowdesk. It is not a call to closegate.

## Every record has an actor

Every journal record has an `actor`: `human:<name>`, `agent:<name>` or
`system:<component>`. Agent-written knowledge items start as drafts, and an
agent cannot review or promote anything.

## Agents and people working together

```mermaid
flowchart LR
    A["Agent<br/>(Claude Code, Codex)"] -->|"drafts: notes,<br/>strategy cards"| KB["Knowledge base"]
    A -->|"propose_orders"| G["Risk gate"]
    H["Researcher"] -->|"edits, requests promotion"| KB
    R["Risk / approver"] -->|"review, promote,<br/>approve mandate"| KB
    G --> J[("Journal")]
    KB --> J
    R --> J
```

- The agent does research, writes drafts and proposes orders. Its proposals go
  through the same gate as anyone's.
- People review drafts, approve promotions and sign the mandate.
- The knowledge base is shared through git, so a team reviews changes the way
  it reviews code.
- A work queue and agent memory shared across machines is planned through grite
  (see [grite.md](grite.md)). Until then, use your usual issue tracker.

**Not investment advice. Trading can lose money. shadowdesk is software you run yourself; it is not a fund, adviser or broker. You are responsible for your venue's terms and the rules where you live.**
