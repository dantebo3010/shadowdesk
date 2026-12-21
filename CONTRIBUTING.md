# Contributing to shadowdesk

Thank you for helping. Start with the organisation's
[contributing guide](https://github.com/esploro-group/.github/blob/main/CONTRIBUTING.md):
how to claim an issue, how reviews work, and the code of conduct.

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

One topic per pull request, with tests and a line in `CHANGELOG.md` under
"Unreleased". CI runs `make lint`, `make typecheck`, `make test`, the plugin
check and `make try` on Python 3.11 to 3.13.

**Not investment advice. Trading can lose money. shadowdesk is software you run yourself; it is not a fund, adviser or broker.**
