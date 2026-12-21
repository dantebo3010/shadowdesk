# Venue adapter template

A starting point for a read-only market-data adapter, shipped as its own
package and found by shadowdesk through the `shadowdesk.venues` entry point.

1. Copy this folder and rename `shadowdesk_example_venue` and the `example` id.
2. Read the venue's API terms first. Record what you found in
   [docs/venue-terms.md](../../docs/venue-terms.md) format and set
   `requires_user_terms_ack=True` if the terms need the user's own check.
   If the terms forbid third-party software, stop: the venue goes on the
   avoid list in [docs/venues.md](../../docs/venues.md).
3. Fill in `capabilities`: regions, asset classes, data kinds, rate limits
   (stay at 80% of the published limit), and `data_execution_same_venue` if the
   venue's data may only be used for orders on that venue.
4. Implement `get_bars`, `get_last_price` and, if the venue has them,
   `get_holdings`. Nothing else. A data adapter must not have any method that
   places, changes or cancels orders: shadowdesk refuses to load one that does.
5. Read keys only through `ctx.secrets.get("SHADOWDESK_<VENUE>_...")`. Never
   log a key, never store a password or a one-time code.
6. Test with a fake transport (see `tests/test_adapter.py`). No test may reach
   the network.

Then `pip install -e .` (or `uv pip install -e .`) next to shadowdesk and run
`shadowdesk venues`: your adapter is listed with its capabilities.

Order placement (paper or live) is a separate `Execution` class under
`shadowdesk.execution` and needs a maintainer's review; open an issue first.
