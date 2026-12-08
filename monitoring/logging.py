"""Structured logs with secret redaction.

A tool or a model call may put a token in an error message; the log must never
carry it. Everything that looks like a bearer token, an API key or a long secret
is replaced before it is written.
"""

from __future__ import annotations

import json
import logging
import re
import sys

_KEYS = re.compile(r"(?i)\b(token|api[_-]?key|authorization|secret|password)\b")
_BEARER = re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-]+")
_LONG_SECRET = re.compile(r"\b[A-Za-z0-9._\-]{32,}\b")


def redact(value: str) -> str:
    text = _BEARER.sub("Bearer [redacted]", value)
    text = _KEYS.sub(r"\1=[redacted]", text)
    return _LONG_SECRET.sub("[redacted]", text)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": redact(record.getMessage()),
        }
        for key in ("event", "tool", "task_id", "conversation_id"):
            if hasattr(record, key):
                payload[key] = getattr(record, key)
        if record.exc_info:
            payload["error"] = redact(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: str = "info") -> None:
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(getattr(logging, level.upper(), logging.INFO))


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
