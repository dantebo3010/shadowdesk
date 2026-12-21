# grite (planned)

[grite](https://github.com/tokenshore/grite) is an MIT-licensed, git-backed
work tracker by tokenshore (it moved there from neul-labs): an external
project, not part of Esploro Group. `shadowdesk setup` installs the `v0.5.4`
release, checked against the SHA-256 GitHub publishes, and `shadowdesk doctor`
checks that it runs. **No grite integration is built in v0.1.** This page
records the design so the work can be picked up as issues.

## The boundary

| Record | Holds |
|---|---|
| grite | The work queue and agent memory: what to do next, who is on it, what an agent noticed along the way |
| Knowledge base | Reviewed artefacts the desk relies on |
| Journal | What happened |

See the diagram in [knowledge.md](knowledge.md).

## Planned design

- **Optional everywhere.** Nothing in shadowdesk will need grite. Tests use a
  fake `grite` CLI; an optional CI job installs grite at a pinned commit.
- **`shadowdesk init --with-grite`** sets up a grite queue next to the desk.
- **Locks** around strategy promotion and mandate edits, so two people or
  agents cannot change them at once.
- **Signed approvals.** An approval counts as signed only if:
  1. it was created on the approver's own machine, under their own grite actor,
     and arrived through git;
  2. shadowdesk verifies its Ed25519 signature itself, against the approver's
     public key **pinned in `desk/team.yaml`**, never against grite's local
     actor store;
  3. after writing, the event is present in `refs/grite/wal`; otherwise the
     write is treated as failed.

  An approval without a signature, or signed by a key not pinned in
  `team.yaml`, is recorded in the journal as **unsigned**. Live mode (v0.2)
  will need signed approvals for the mandate and for promotion to live.

## Today

Approvals in v0.1 are local: fingerprinted, single-use, by someone other than
the requester, and journalled under the approver's id (see
[teams.md](teams.md)). They are not cryptographically signed; anyone who can
run the CLI as a team member's id can approve as them. Use git commit signing
on the knowledge base if you need more until signed approvals land.

**Not investment advice. Trading can lose money. shadowdesk is software you run yourself; it is not a fund, adviser or broker. You are responsible for your venue's terms and the rules where you live.**
