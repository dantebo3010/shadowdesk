"""Optional event notifications to a webhook (for example m9m's alerts workflow).

Off by default. Configure in the desk config::

    notify:
      webhook_url: http://127.0.0.1:8080/webhook/shadowdesk-events

Only loopback addresses are allowed unless ``notify.allow_remote: true``.
Each event is JSON with ``event``, ``desk``, ``run``, ``reason_code``, ``ids``
and ``ts``: no amounts, prices, positions, account data or secrets. A failed
post is logged and never stops the desk.
"""

from __future__ import annotations

import ipaddress
import json
import logging
import urllib.parse
from collections.abc import Callable
from datetime import datetime
from typing import Any

from shadowdesk.http import HttpRequest, HttpResponse, Transport, urllib_transport
from shadowdesk.models import iso

EVENTS = ("kill_switch", "rejection_spike", "reconcile_mismatch", "stale_data", "approval_needed")
log = logging.getLogger("shadowdesk.notify")


class NotifyConfigError(ValueError):
    pass


def _is_loopback(url: str) -> bool:
    host = urllib.parse.urlsplit(url).hostname or ""
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class Notifier:
    def __init__(
        self, url: str, *, allow_remote: bool = False, transport: Transport | None = None
    ) -> None:
        if urllib.parse.urlsplit(url).scheme not in ("http", "https"):
            raise NotifyConfigError("notify.webhook_url must be http(s)")
        if not allow_remote and not _is_loopback(url):
            raise NotifyConfigError(
                "notify.webhook_url must be a loopback address (127.0.0.1 or localhost) "
                "unless notify.allow_remote is true"
            )
        self.url = url
        self._send: Callable[[HttpRequest], HttpResponse] = transport or urllib_transport

    def send(
        self,
        event: str,
        *,
        desk: str,
        run: str,
        at: datetime,
        reason_code: str | None = None,
        ids: list[str] | None = None,
    ) -> bool:
        if event not in EVENTS:
            raise ValueError(f"unknown event {event!r}")
        body = {
            "event": event,
            "desk": desk,
            "run": run,
            "reason_code": reason_code,
            "ids": [str(i) for i in (ids or [])],
            "ts": iso(at),
        }
        try:
            r = self._send(
                HttpRequest(
                    "POST",
                    self.url,
                    {"Content-Type": "application/json"},
                    json.dumps(body).encode(),
                )
            )
            return 200 <= r.status < 300
        except Exception as exc:  # a notification must never stop the desk
            log.warning("notify failed: %s", type(exc).__name__)
            return False


def build_notifier(raw: dict[str, Any], transport: Transport | None = None) -> Notifier | None:
    sec = raw.get("notify") or {}
    if not isinstance(sec, dict) or not sec.get("webhook_url"):
        return None
    return Notifier(
        str(sec["webhook_url"]), allow_remote=bool(sec.get("allow_remote")), transport=transport
    )
