"""A tiny JSON-over-HTTP client with an injectable transport (so tests use fakes).

Execution adapters wrap the transport with a host guard (see
:mod:`shadowdesk.execution.base`); data adapters use it as is. A 429 or 418
reply raises :class:`~shadowdesk.data.ratelimit.SourceBackoff`: shadowdesk
stops rather than retrying hard.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from shadowdesk.data.ratelimit import SourceBackoff


@dataclass(frozen=True)
class HttpRequest:
    method: str
    url: str
    headers: dict[str, str] = field(default_factory=dict)
    body: bytes | None = None


@dataclass(frozen=True)
class HttpResponse:
    status: int
    body: bytes


Transport = Callable[[HttpRequest], HttpResponse]


def urllib_transport(req: HttpRequest, timeout: float = 15.0) -> HttpResponse:
    r = urllib.request.Request(req.url, data=req.body, headers=req.headers, method=req.method)
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return HttpResponse(resp.status, resp.read())
    except urllib.error.HTTPError as exc:
        return HttpResponse(exc.code, exc.read() or b"")


class HttpError(RuntimeError):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(f"HTTP {status}: {message}")
        self.status = status


class JsonClient:
    def __init__(
        self,
        base_url: str,
        headers: dict[str, str] | None = None,
        transport: Transport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._headers = dict(headers or {})
        self._transport = transport or urllib_transport

    def request(
        self, method: str, path: str, *, params: dict[str, Any] | None = None, payload: Any = None
    ) -> Any:
        url = self.base_url + path
        if params:
            q = {k: v for k, v in params.items() if v is not None}
            url += "?" + urllib.parse.urlencode(q)
        headers = {"Accept": "application/json", **self._headers}
        body = None
        if payload is not None:
            body = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        resp = self._transport(HttpRequest(method, url, headers, body))
        if resp.status in (418, 429):
            raise SourceBackoff(
                f"{urllib.parse.urlsplit(url).hostname} replied HTTP "
                f"{resp.status}; stopping instead of retrying"
            )
        if resp.status >= 400:
            text = resp.body.decode("utf-8", "replace")[:300]
            raise HttpError(resp.status, text)
        return json.loads(resp.body) if resp.body else None

    def get(self, path: str, **params: Any) -> Any:
        return self.request("GET", path, params=params)
