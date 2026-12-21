# Security

## Reporting a problem

Please report security problems privately through GitHub's
[private vulnerability reporting](https://github.com/esploro-group/shadowdesk/security/advisories/new)
for this repository, not in a public issue. Include what you found, how to
reproduce it, and what it affects. We aim to reply within a week.

Please do not post exploit details, proof-of-concept code or working keys in
issues, pull requests or discussions, even after a fix. We will credit you in
the advisory unless you ask us not to.

Especially important:

- any way for shadowdesk to send an order outside paper test accounts, or in
  shadow mode;
- any way for an agent, through the MCP server or otherwise, to approve, promote
  or change limits;
- a key, token or password reaching a log, journal, report or error message;
- a way to change a journal without `shadowdesk verify` noticing.

## Handling keys

- Keys come from environment variables or the git-ignored
  `.shadowdesk.secrets` file. Never put them in a desk config you share.
- Use read-only keys for data and separate testnet or paper keys for paper
  mode. Turn withdrawals off on every key.
- shadowdesk never stores passwords or one-time codes.

## Supported versions

Only the latest commit on `main` is supported while shadowdesk is pre-1.0.
