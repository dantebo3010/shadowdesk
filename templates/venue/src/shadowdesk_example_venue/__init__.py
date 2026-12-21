"""An example read-only venue adapter. Copy and rename; see README.md."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from shadowdesk.http import JsonClient, Transport
from shadowdesk.models import Bar
from shadowdesk.secrets import Secret
from shadowdesk.venue_types import VenueCapabilities, VenueContext

BASE_URL = "https://api.example.com"


class ExampleMarketData:
    name = "example"
    capabilities = VenueCapabilities(
        "example",
        "Example venue",
        region=("global",),
        asset_classes=("equity",),
        data_kinds=("bars", "quotes"),
        currency="USD",
        # Requests per second: 80% of the venue's published limit.
        rate_limits={"rest": 4.0},
        needs_keys=True,
        requires_user_terms_ack=False,
        docs="https://api.example.com/docs",
        notes="Template only.",
    )

    def __init__(self, api_key: Secret | None = None, transport: Transport | None = None) -> None:
        headers = {"Authorization": f"Bearer {api_key.reveal()}"} if api_key else {}
        self._http = JsonClient(BASE_URL, headers, transport)

    @classmethod
    def from_config(cls, ctx: VenueContext) -> ExampleMarketData:
        return cls(ctx.secrets.get("SHADOWDESK_EXAMPLE_API_KEY"))

    def get_bars(self, symbol: str, timeframe: str = "1d", limit: int = 200) -> list[Bar]:
        rows = self._http.get(f"/bars/{symbol}", tf=timeframe, limit=limit)
        return [
            Bar(
                datetime.fromtimestamp(r["t"], UTC),
                symbol,
                float(r["o"]),
                float(r["h"]),
                float(r["l"]),
                float(r["c"]),
                float(r.get("v", 0.0)),
                source=self.name,
            )
            for r in rows
        ]

    def get_last_price(self, symbol: str) -> float:
        return float(self._http.get(f"/quote/{symbol}")["last"])

    def get_holdings(self) -> dict[str, Any] | None:
        return None
