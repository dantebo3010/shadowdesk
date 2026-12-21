"""Secrets: read from the environment or a local file, never logged or journalled.

Keys come from environment variables, or from a ``KEY=value`` file that git
ignores (``.shadowdesk.secrets`` by default). Every value loaded here is
registered with the redactor, so if it ever reaches a log line or a journal
record it is replaced by ``[REDACTED]``. Keys whose *names* look secret
(``api_key``, ``secret``, ``token``, ``password`` ...) are dropped from
journal payloads whatever their value.
"""

from __future__ import annotations

import logging
import os
import re
import stat
from collections.abc import Mapping
from pathlib import Path
from typing import Any

REDACTED = "[REDACTED]"
DEFAULT_SECRETS_FILE = ".shadowdesk.secrets"

#: Names that are always treated as secret when they appear as a mapping key.
SECRET_KEY_PATTERN = re.compile(
    r"(api[_-]?key|api[_-]?secret|secret|token|password|passphrase|private[_-]?key|access[_-]?code)",
    re.IGNORECASE,
)

_registered: set[str] = set()
log = logging.getLogger("shadowdesk.secrets")


class Secret:
    """A string that never shows its value in ``repr``/``str``/f-strings."""

    __slots__ = ("_value",)

    def __init__(self, value: str) -> None:
        self._value = value
        register_secret(value)

    def reveal(self) -> str:
        return self._value

    def __repr__(self) -> str:
        return "Secret('[REDACTED]')"

    __str__ = __repr__

    def __format__(self, spec: str) -> str:
        return REDACTED

    def __bool__(self) -> bool:
        return bool(self._value)


def register_secret(value: str) -> None:
    """Remember a value so :func:`redact_text` can scrub it."""
    if value and len(value) >= 4:
        _registered.add(value)


def clear_registered_secrets() -> None:
    """For tests."""
    _registered.clear()


def redact_text(text: str) -> str:
    for value in sorted(_registered, key=len, reverse=True):
        if value in text:
            text = text.replace(value, REDACTED)
    return text


def redact(obj: Any) -> Any:
    """Return a copy of ``obj`` with secret-named keys and known values removed."""
    if isinstance(obj, Secret):
        return REDACTED
    if isinstance(obj, Mapping):
        out: dict[str, Any] = {}
        for k, v in obj.items():
            key = str(k)
            out[key] = REDACTED if SECRET_KEY_PATTERN.search(key) else redact(v)
        return out
    if isinstance(obj, list | tuple):
        return [redact(v) for v in obj]
    if isinstance(obj, str):
        return redact_text(obj)
    return obj


class RedactingFilter(logging.Filter):
    """A logging filter that scrubs registered secrets from every record."""

    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        clean = redact_text(msg)
        if clean != msg:
            record.msg = clean
            record.args = None
        return True


def install_log_redaction(logger: logging.Logger | None = None) -> None:
    target = logger or logging.getLogger()
    if not any(isinstance(f, RedactingFilter) for f in target.filters):
        target.addFilter(RedactingFilter())
    for handler in target.handlers:
        if not any(isinstance(f, RedactingFilter) for f in handler.filters):
            handler.addFilter(RedactingFilter())


def _read_secrets_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    mode = path.stat().st_mode
    if os.name == "posix" and mode & (stat.S_IRGRP | stat.S_IROTH):
        log.warning("%s is readable by other users; run: chmod 600 %s", path, path)
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


class SecretStore:
    """Look up secrets by name: environment first, then the secrets file."""

    def __init__(self, path: str | Path | None = None, env: Mapping[str, str] | None = None):
        self.path = Path(path or os.environ.get("SHADOWDESK_SECRETS_FILE", DEFAULT_SECRETS_FILE))
        self._env = env if env is not None else os.environ
        self._file = _read_secrets_file(self.path)
        for v in self._file.values():
            register_secret(v)

    def get(self, name: str) -> Secret | None:
        value = self._env.get(name) or self._file.get(name)
        return Secret(value) if value else None

    def names_present(self, names: list[str]) -> dict[str, bool]:
        """Which of ``names`` are set, without revealing any value."""
        return {n: bool(self._env.get(n) or self._file.get(n)) for n in names}
