"""Per-source request pacing, and the error that stops a session on a rate-limit reply."""

from __future__ import annotations

import time
from collections.abc import Callable


class SourceBackoff(RuntimeError):
    """A data source said "slow down" (HTTP 429) or "banned" (HTTP 418).

    shadowdesk does not retry hard: the adapter refuses further calls and the
    session stops, so an exchange never sees a burst of retries from you.
    """


class MinInterval:
    """At most ``per_second`` calls per second, by sleeping between calls."""

    def __init__(
        self,
        per_second: float,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.interval = 1.0 / per_second
        self._clock = clock
        self._sleep = sleep
        self._last: float | None = None

    def wait(self) -> None:
        now = self._clock()
        if self._last is not None:
            gap = self._last + self.interval - now
            if gap > 0:
                self._sleep(gap)
                now += gap
        self._last = now
