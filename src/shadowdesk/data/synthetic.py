"""Seeded synthetic bars for offline demos and tests. **Not real prices.**

Every row carries ``source=synthetic`` and every report built on it says so.
The generator is a random walk with slowly changing drift and volatility, so
momentum rules have something to find and lose; it is not a market model.
"""

from __future__ import annotations

import csv
import math
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

SAMPLES = {
    "crypto": {
        "symbols": {"BTC/USDT": 42_000.0, "ETH/USDT": 2_300.0},
        "start": datetime(2024, 1, 1, tzinfo=UTC),
        "step": timedelta(days=1),
        "bars": 365,
        "weekdays_only": False,
        "vol": 0.032,
        "seed": 7,
    },
    "nse": {
        # Illustrative tickers with synthetic prices. Not real quotes.
        "symbols": {
            "NSE:INFY": 1_500.0,
            "NSE:TCS": 3_700.0,
            "NSE:HDFCBANK": 1_600.0,
            "NSE:RELIANCE": 2_600.0,
        },
        # 09:15 IST is 03:45 UTC: daily bars are stamped with the session open.
        "start": datetime(2024, 1, 1, 3, 45, tzinfo=UTC),
        "step": timedelta(days=1),
        "bars": 250,
        "weekdays_only": True,
        "vol": 0.016,
        "seed": 11,
    },
    "us": {
        # Illustrative ticker with synthetic prices. Not real quotes.
        "symbols": {"SPY": 470.0},
        # 09:30 New York is 14:30 UTC in winter; the sample ignores daylight saving.
        "start": datetime(2024, 1, 1, 14, 30, tzinfo=UTC),
        "step": timedelta(days=1),
        "bars": 250,
        "weekdays_only": True,
        "vol": 0.009,
        "seed": 13,
    },
    "india": {
        # An index level, synthetic. Not the real NIFTY 50.
        "symbols": {"NIFTY": 21_700.0},
        "start": datetime(2024, 1, 1, 3, 45, tzinfo=UTC),
        "step": timedelta(days=1),
        "bars": 250,
        "weekdays_only": True,
        "vol": 0.008,
        "seed": 17,
    },
}


def generate(kind: str) -> list[dict[str, str]]:
    spec = SAMPLES[kind]
    rng = random.Random(int(spec["seed"]))  # type: ignore[call-overload]
    symbols: dict[str, float] = spec["symbols"]  # type: ignore[assignment]
    start: datetime = spec["start"]  # type: ignore[assignment]
    step: timedelta = spec["step"]  # type: ignore[assignment]
    n: int = spec["bars"]  # type: ignore[assignment]
    base_vol: float = spec["vol"]  # type: ignore[assignment]
    stamps: list[datetime] = []
    t = start
    while len(stamps) < n:
        if not (spec["weekdays_only"] and t.weekday() >= 5):
            stamps.append(t)
        t += step
    rows: list[dict[str, str]] = []
    for sym, p0 in symbols.items():
        price = p0
        drift = 0.0
        for i, ts in enumerate(stamps):
            if i % 40 == 0:
                drift = rng.uniform(-0.004, 0.006)
            vol = base_vol * (0.7 + 0.6 * rng.random())
            ret = drift + vol * rng.gauss(0.0, 1.0)
            o = price
            c = max(0.01, o * math.exp(ret))
            hi = max(o, c) * (1 + abs(rng.gauss(0.0, vol / 3)))
            lo = min(o, c) * (1 - abs(rng.gauss(0.0, vol / 3)))
            vol_units = round(1000 * (1 + rng.random()) * (p0 / o), 4)
            rows.append(
                {
                    "timestamp": ts.isoformat().replace("+00:00", "Z"),
                    "symbol": sym,
                    "open": f"{o:.4f}",
                    "high": f"{hi:.4f}",
                    "low": f"{lo:.4f}",
                    "close": f"{c:.4f}",
                    "volume": f"{vol_units:.4f}",
                    "source": "synthetic",
                }
            )
            # Next open gaps a little from this close.
            price = c * math.exp(rng.gauss(0.0, vol / 6))
    rows.sort(key=lambda r: (r["timestamp"], r["symbol"]))
    return rows


def write_sample(kind: str, path: str | Path) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    rows = generate(kind)
    with p.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=["timestamp", "symbol", "open", "high", "low", "close", "volume", "source"],
        )
        w.writeheader()
        w.writerows(rows)
    return p
