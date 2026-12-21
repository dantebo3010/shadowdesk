"""The adapter template in templates/venue stays loadable and read-only."""

import sys
from pathlib import Path

from shadowdesk.http import HttpRequest, HttpResponse
from shadowdesk.venues import check_adapter

SRC = Path(__file__).resolve().parents[1] / "templates" / "venue" / "src"


def test_template_adapter(monkeypatch) -> None:
    monkeypatch.syspath_prepend(str(SRC))
    from shadowdesk_example_venue import ExampleMarketData

    assert check_adapter(ExampleMarketData).id == "example"

    def fake(req: HttpRequest) -> HttpResponse:
        return HttpResponse(200, b'{"last": 2.5}')

    assert ExampleMarketData(transport=fake).get_last_price("ABC") == 2.5
    sys.modules.pop("shadowdesk_example_venue", None)
