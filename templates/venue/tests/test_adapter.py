import json

from shadowdesk_example_venue import ExampleMarketData

from shadowdesk.http import HttpRequest, HttpResponse
from shadowdesk.venues import check_adapter


def fake(req: HttpRequest) -> HttpResponse:
    if "/bars/" in req.url:
        return HttpResponse(
            200, json.dumps([{"t": 0, "o": 1, "h": 2, "l": 0.5, "c": 1.5}]).encode()
        )
    return HttpResponse(200, json.dumps({"last": 1.5}).encode())


def test_read_only_and_capabilities() -> None:
    assert check_adapter(ExampleMarketData).id == "example"


def test_bars_and_price() -> None:
    a = ExampleMarketData(transport=fake)
    assert a.get_bars("ABC")[0].close == 1.5
    assert a.get_last_price("ABC") == 1.5
