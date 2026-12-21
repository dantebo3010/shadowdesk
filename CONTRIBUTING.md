# Contributing to shadowdesk

Thank you for helping. This file covers what is specific to shadowdesk. The
organisation's [contributing guide](https://github.com/esploro-group/.github/blob/main/CONTRIBUTING.md)
covers how reviews work and how contributions are credited.

## Claim an issue first

1. Pick an open, unassigned issue. [Good first issues](https://github.com/esploro-group/shadowdesk/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22+no%3Aassignee)
   are small and self-contained.
2. Comment on it to claim it, and wait until a maintainer assigns you.
3. Hold **one open claim at a time** across this repository. Finish or release
   it before you claim another.
4. If you go quiet for two weeks, the issue may be reassigned.

Questions about an issue go in the issue. Larger changes, and anything that
touches the order path or live mode, start with a discussion in the issue
before any code.

No CLA or DCO sign-off is needed. By opening a pull request you agree that
your contribution is licensed under Apache-2.0, like the rest of the project.
The [code of conduct](https://github.com/esploro-group/.github/blob/main/CODE_OF_CONDUCT.md)
applies everywhere in the project.

## Set up

```bash
git clone https://github.com/esploro-group/shadowdesk
cd shadowdesk
uv sync
make check      # lint, types, tests, plugin check and `make try`
```

## Rules for this repository

- **Words.** Follow the [language guide](docs/language.md). shadowdesk is
  software for your own account, never a fund. No performance claims.
  `tests/test_language.py` checks the README and docs.
- **No order path outside `execution/`.** Data adapters are read-only. Paper
  execution reaches test accounts only. Live mode is v0.2 and needs a
  maintainer-led design.
- **Every rejection has a reason code.** A new gate check adds a `Reason`, its
  text, a test and a row in [docs/risk-config.md](docs/risk-config.md).
- **sim stays deterministic.** No wall-clock time or unseeded randomness in sim.
- **Secrets never reach logs or the journal.** Use `Secret` and `SecretStore`.
- **Tests never reach the network.** Use fakes; see `tests/`.
- **Synthetic data only** in fixtures, tests and docs. Never commit data from a
  real feed.
- **New venues** start from [`templates/venue/`](templates/venue/) and a read of
  the venue's terms ([docs/venues.md](docs/venues.md)).
- **Optional integrations stay optional**: an extra, off by default, tested with
  a fake.

## Pull requests

One topic per pull request, linked to its issue (`Fixes #123`), with tests
and a line in `CHANGELOG.md` under the top, unreleased version. If a coding agent helped,
say so; you are still responsible for reading and understanding the change. CI runs `make lint`, `make typecheck`, `make test`, the plugin
check and `make try` on Python 3.11 to 3.13.

**Not investment advice. Trading can lose money. shadowdesk is software you run yourself; it is not a fund, adviser or broker. You are responsible for your venue's terms and the rules where you live.**
