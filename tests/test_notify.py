from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest

from shadowdesk.http import HttpRequest, HttpResponse
from shadowdesk.notify import Notifier, NotifyConfigError, build_notifier

AT = datetime(2026, 12, 1, tzinfo=UTC)


def test_off_by_default() -> None:
    assert build_notifier({}) is None
    assert build_notifier({"notify": {}}) is None


def test_loopback_only_unless_allowed() -> None:
    with pytest.raises(NotifyConfigError):
        Notifier("https://hooks.example.com/x")
    Notifier("https://hooks.example.com/x", allow_remote=True)
    Notifier("http://127.0.0.1:8080/webhook/x")
    Notifier("http://localhost:8080/webhook/x")
    Notifier("http://[::1]:8080/webhook/x")


def test_event_body_has_ids_and_reason_only() -> None:
    sent: list[HttpRequest] = []

    def fake(req: HttpRequest) -> HttpResponse:
        sent.append(req)
        return HttpResponse(200, b"")

    n = build_notifier({"notify": {"webhook_url": "http://127.0.0.1:9/h"}}, transport=fake)
    assert n is not None
    assert n.send("kill_switch", desk="d", run="r", at=AT, reason_code="KILL_SWITCH_DRAWDOWN")
    body = json.loads(sent[0].body or b"{}")
    assert set(body) == {"event", "desk", "run", "reason_code", "ids", "ts"}


def test_failure_never_raises() -> None:
    def boom(req: HttpRequest) -> HttpResponse:
        raise OSError("down")

    n = Notifier("http://127.0.0.1:9/h", transport=boom)
    assert n.send("stale_data", desk="d", run="r", at=AT) is False
