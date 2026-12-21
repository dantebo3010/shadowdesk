## What and why

Fixes #

## How I tested it

<!-- Commands you ran, and their output if relevant. `make check` runs what CI runs. -->

## Checklist

- [ ] `make check` passes (lint, types, tests, plugin check and `make try`)
- [ ] Tests added or updated for any behaviour change; tests make no network calls
- [ ] A line in `CHANGELOG.md` under the top, unreleased version
- [ ] No order method outside `src/shadowdesk/execution/`, and paper still reaches test accounts only
- [ ] Every new gate rejection has a reason code, a test and a row in `docs/risk-config.md`
- [ ] Wording follows `docs/language.md`; no performance claims
- [ ] No keys, account ids or real-feed data in code, fixtures, docs or this description
- [ ] If a coding agent helped, I've read and understood the whole change
