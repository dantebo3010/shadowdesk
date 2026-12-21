# shadowdesk + m9m

[m9m](https://github.com/neul-labs/m9m) (MIT) is a workflow engine that runs
n8n-style workflow files. These five files let it run your desk on a timer and
pass shadowdesk events to Slack, Discord or email.

Written against m9m commit
`de051adb6b645a1df798403598845814017dc1a9`. The node types they use are listed
in `node-types.txt`, copied from m9m's `internal/nodes/registry.go` at that commit.

## What each workflow does

| File | When it runs | What it does |
|---|---|---|
| `daily-desk.json` | Weekdays 08:30 | Runs `shadowdesk doctor desk/config.yaml --json`, then has Claude Code (inside m9m's sandbox) write the morning brief in under 200 words, then posts the brief to Slack. It does not propose or approve anything. |
| `shadow-session.json` | Every 15 minutes | Runs one crypto shadow cycle (`--strategy crypto-momentum`) around the clock. On weekdays from 09:30 to 16:00 New York time it also runs `--strategy equity-trend` every 30 minutes. If `desk/STOP` exists, it does nothing. |
| `end-of-day.json` | Daily 17:30 | Runs `shadowdesk report` and `shadowdesk verify` on `runs/starter-crypto-momentum-shadow`. If verify fails, it sends a Slack alert. If verify passes, it sends a normal note. |
| `alerts.json` | When shadowdesk posts to `/webhook/shadowdesk-events` | `kill_switch` and `reconcile_mismatch` go to Slack, Discord and email. `rejection_spike` and `stale_data` go to Slack. `approval_needed` gets a short pointer in Slack. |
| `approval-request.json` | When shadowdesk posts to `/webhook/shadowdesk-approvals` | Tells approvers on Slack and by email which command to run, for example `shadowdesk review desk/config.yaml <item_id> --as <your-id>` or `shadowdesk promote desk/config.yaml <item_id> --to paper --as <your-id>`. |

## Approvals stay with people

**m9m never approves: approvals stay in the shadowdesk CLI with segregation of
duties, because a webhook has no trustworthy human identity.**

No workflow here runs `shadowdesk review` or `shadowdesk promote`. The approval
workflow only writes the command into a message. An approver checks the item and
then runs the command under their own id. Before the item id goes into the
message, everything except letters, digits and `._:-` is removed from it.

## Before you import

1. Replace `/path/to/your/desk` with the folder that holds `desk/config.yaml`.
   In `daily-desk.json`, also replace `/path/to/your/home`.
2. Replace the Slack and Discord webhook URLs and the email addresses with your
   own. A webhook URL is a secret, so don't commit it. Each messaging node
   refers to a credential by name (`shadowdesk-slack`, `shadowdesk-discord`,
   `shadowdesk-smtp`).
3. For the morning brief, set up Claude Code in the desk folder with the
   shadowdesk MCP server under the name `shadowdesk`:
   `claude mcp add shadowdesk -- uvx --from git+https://github.com/esploro-group/shadowdesk shadowdesk mcp`.
   To use Codex instead, change the agent node to `codex` with args `["exec", "<prompt>"]`.
4. Times use the time zone of the m9m schedule, and m9m's default is UTC.
   `shadow-session.json` always uses New York time for equities.

## Import into m9m

These commands come from m9m's own help text and docs.

```bash
m9m validate daily-desk.json --check-nodes   # check the file
m9m exec daily-desk.json --dry-run           # show the plan without running
m9m init                                     # once: create a workspace
m9m create --from daily-desk.json            # store it in the workspace
```

You can also use the server API instead of the CLI. Start the server with
`m9m serve`, then send
`POST /api/v1/workflows` with the file as the body. Add the header
`X-API-Key: $M9M_API_KEY`.

## Webhooks

Register the `alerts.json` and `approval-request.json` webhooks through m9m's
REST API (`POST /api/v1/webhooks`) with an API key, not with authentication set
on the workflow node. Keep m9m listening on 127.0.0.1. shadowdesk's own
notifications (`notify.webhook_url`) go to loopback addresses only unless you
allow otherwise, and carry only ids and reason codes.

## Running them at this m9m commit (read this)

At the pinned commit, some parts of m9m that these workflows depend on are not
connected yet:

- **Schedules don't run.** `POST /api/v1/schedules` accepts a schedule, but the
  scheduler never gets its workflow storage (`SetStorage` is never called), so
  every scheduled run fails. For now, run the workflows from your system's
  scheduler, for example with crontab:
  `*/15 * * * * cd /path/to/your/desk && m9m exec /path/to/shadow-session.json --quiet`
- **The `/webhook/...` routes are not served** by `m9m serve`. To trigger
  `alerts.json` or `approval-request.json`, wrap the event in `body` and pass it
  as input:
  `m9m exec alerts.json --input '{"body": {"event": "kill_switch", "desk": "main", "run": "r1", "reason_code": null, "ids": [], "ts": "2026-12-21T10:00:00Z"}}'`
  Or call `POST /api/v1/workflows/<id>/execute` with
  `{"inputData": [{"json": {"body": {...}}}]}`.
- **Slack and Discord messages are sent exactly as written.** These nodes don't
  fill in `{{ $json.message }}`, so the message arrives as that literal text.
  Email does carry the real text, because the message node puts it in the item's
  `body` field. Until m9m fills in these fields, use email for content that
  matters.
- **An IF node can't stop a command node.** A command later in the workflow
  still runs. For that reason the STOP-file check and the market-hours check
  are inside the shell commands. IF nodes are only used before messages.
- **Switch sends every output to every branch.** In `alerts.json`, an IF guard
  after each Switch output repeats the test, so only the right channel gets the
  message.
- **Disabled nodes still run**, so the alternatives are described in node notes
  rather than added as disabled nodes.

Commands use only `shadowdesk doctor`, `shadow`, `report` and `verify`. Results
are hypothetical (shadow mode), not investment advice.
