# m9m

[m9m](https://github.com/neul-labs/m9m) is an MIT-licensed workflow engine by
neul-labs that runs n8n-style workflow files. It is an external project, not
part of Esploro Group. shadowdesk ships five example workflows for it in
[`integrations/m9m/`](../integrations/m9m/), written against m9m commit
`de051adb6b645a1df798403598845814017dc1a9`.

```mermaid
flowchart LR
    C["m9m schedule<br/>(or your system cron)"] -->|"shadowdesk doctor, shadow,<br/>report, verify"| SD["shadowdesk"]
    SD -->|"notify.webhook_url<br/>ids and reason codes"| M["m9m alerts and<br/>approval-request"]
    M --> N["Slack, Discord, email"]
    N -->|"a person runs<br/>shadowdesk review / promote"| SD
```

| Workflow | What it does |
|---|---|
| `daily-desk.json` | Weekday mornings: `shadowdesk doctor --json`, a short brief, a Slack message |
| `shadow-session.json` | Every 15 minutes: one shadow cycle; equities only in US market hours; skips if `desk/STOP` exists |
| `end-of-day.json` | `shadowdesk report` and `shadowdesk verify`; alerts if verify fails |
| `alerts.json` | Routes `kill_switch`, `reconcile_mismatch`, `rejection_spike`, `stale_data` and `approval_needed` events |
| `approval-request.json` | Tells approvers which command to run |

`shadowdesk setup` builds m9m at the pinned commit with `go install` (Go
checks the module sums) into `~/.shadowdesk/bin`, and copies the five
workflows to `~/.shadowdesk/m9m/`. Without Go it installs the `v0.2.1` release,
checked against its SHA-256, and `shadowdesk doctor` warns that this release
lacks the `emailSend` and `cliExecute` node types the workflows use.
`shadowdesk install m9m --print` prints the import steps.

## m9m never approves

Approvals stay in the shadowdesk CLI with segregation of duties, because a
webhook has no trustworthy human identity. No workflow runs
`shadowdesk review` or `shadowdesk promote`; the approval workflow only writes
the command into a message for a person to run under their own id. A test
checks this.

## Events from shadowdesk

Off by default. To send events, set in the desk config:

```yaml
notify:
  webhook_url: http://127.0.0.1:5678/webhook/shadowdesk-events
```

- **Loopback only by default.** A URL that is not `127.0.0.1`, `::1` or
  `localhost` is refused unless you also set `notify.allow_remote: true`.
- **Ids and reason codes only.** Each event is
  `{event, desk, run, reason_code, ids, ts}`: no amounts, prices, positions,
  account data or keys.
- **Never blocking.** A failed post is logged and the desk carries on.
- v0.1 sends `kill_switch` and `reconcile_mismatch`. The other event names are
  reserved.

## Register webhooks through the REST API

Register the `alerts.json` and `approval-request.json` webhooks through m9m's
REST API (`POST /api/v1/webhooks`) with an API key. Do not rely on
authentication set on the workflow node. Keep m9m listening on `127.0.0.1`.

## Known limits at the pinned commit

At the pinned commit, schedules stored in m9m do not run, `/webhook/...` routes
are not served, Slack and Discord nodes do not fill in expressions, an IF node
cannot stop a later command node, Switch sends to every branch, and disabled
nodes still run. [`integrations/m9m/README.md`](../integrations/m9m/README.md)
describes the work-arounds the workflows use (system cron, checks inside shell
commands, email for content).

## Tests and CI

`tests/test_m9m.py` checks that every workflow parses, uses only node types in
the vendored `node-types.txt`, uses only `n8n-nodes-base.cron` for schedules,
calls only real shadowdesk commands and options, and never approves. An
optional, manually started CI job builds m9m at the pinned commit with
`go install github.com/neul-labs/m9m/cmd/m9m@de051adb6b645a1df798403598845814017dc1a9`.

**Not investment advice. Trading can lose money. shadowdesk is software you run yourself; it is not a fund, adviser or broker. You are responsible for your venue's terms and the rules where you live.**
