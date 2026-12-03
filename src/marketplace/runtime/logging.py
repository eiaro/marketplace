"""Structured logging to stderr with secret redaction (AGENTS.md sections 10, 11, 14)."""

from __future__ import annotations

import json
import logging
import re
import sys
from collections.abc import Iterable
from datetime import UTC, datetime

_REDACTED = "[REDACTED]"
_PATTERNS = (
    re.compile(r"(?i)(authorization\s*[:=]\s*)(\S+\s+)?\S+"),
    re.compile(r"(?i)\b(token|bearer)\s+[A-Za-z0-9._~+/=-]{8,}"),
    re.compile(r"(?i)([?&](?:token|api_key|apikey|access_token|key)=)[^&\s]+"),
)


def redact(text: str, secrets: Iterable[str] = ()) -> str:
    """Remove known secret values and common credential patterns from text."""
    for secret in secrets:
        if secret:
            text = text.replace(secret, _REDACTED)
    text = _PATTERNS[0].sub(lambda m: f"{m.group(1)}{_REDACTED}", text)
    text = _PATTERNS[1].sub(lambda m: f"{m.group(1)} {_REDACTED}", text)
    text = _PATTERNS[2].sub(lambda m: f"{m.group(1)}{_REDACTED}", text)
    return text


class RedactingFilter(logging.Filter):
    def __init__(self, secrets: Iterable[str] = ()) -> None:
        super().__init__()
        self._secrets = tuple(s for s in secrets if s)

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact(record.getMessage(), self._secrets)
        record.args = None
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        if record.exc_info:
            entry["exc"] = self.formatException(record.exc_info)
        return json.dumps(entry, ensure_ascii=False)


def configure_logging(level: str, fmt: str, secrets: Iterable[str] = ()) -> None:
    handler = logging.StreamHandler(sys.stderr)
    handler.addFilter(RedactingFilter(secrets))
    if fmt == "json":
        handler.setFormatter(JsonFormatter())
    else:
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)
    # httpx logs full request URLs at INFO; keep it quiet unless debugging.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
