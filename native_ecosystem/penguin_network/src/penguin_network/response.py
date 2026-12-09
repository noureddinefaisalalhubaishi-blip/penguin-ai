"""The response: status, reason, headers and bytes.

A response is data. This module does not decide what the status means beyond
"is it 2xx", and it does not parse the body. The text accessor decodes with the
declared charset when it is usable, falls back to UTF-8, and replaces bad bytes
instead of raising: a caller reading a page must not crash on one stray byte.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .errors import ErrorCode, NetworkError, Stage
from .headers import Headers

_STATUS_LINE = re.compile(r"^HTTP/\d(?:\.\d)?\s+(\d{3})(?:\s+(.*))?$")
_CHARSET = re.compile(r";\s*charset\s*=\s*\"?([A-Za-z0-9._-]+)\"?", re.IGNORECASE)


def parse_status_line(line: object) -> tuple[int, str]:
    """Read ``HTTP/1.1 200 OK`` into a status and a reason, or refuse it."""
    if not isinstance(line, str):
        raise NetworkError(
            ErrorCode.MALFORMED_RESPONSE,
            "the status line must be text",
            Stage.PROTOCOL,
        )
    match = _STATUS_LINE.match(line.strip())
    if not match:
        raise NetworkError(
            ErrorCode.MALFORMED_RESPONSE,
            "the status line is not an HTTP status line",
            Stage.PROTOCOL,
        )
    status = int(match.group(1))
    if not 100 <= status <= 599:
        raise NetworkError(
            ErrorCode.MALFORMED_RESPONSE,
            "the status code must be 100-599",
            Stage.PROTOCOL,
        )
    return status, (match.group(2) or "").strip()


@dataclass(frozen=True)
class Response:
    """One response. Immutable and free of I/O."""

    status: int
    reason: str
    headers: Headers
    body: bytes
    url: str

    def __post_init__(self) -> None:
        if isinstance(self.status, bool) or not isinstance(self.status, int):
            raise ValueError("status must be an integer")
        if not 100 <= self.status <= 599:
            raise ValueError("status must be 100-599")
        if not isinstance(self.reason, str) or "\r" in self.reason or "\n" in self.reason:
            raise ValueError("reason must be one line of text")
        if not isinstance(self.headers, Headers):
            raise ValueError("headers must be a Headers value")
        if not isinstance(self.body, (bytes, bytearray, memoryview)):
            raise ValueError("body must be bytes")
        object.__setattr__(self, "body", bytes(self.body))
        if not isinstance(self.url, str):
            raise ValueError("url must be text")

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300

    @property
    def content_type(self) -> str | None:
        return self.headers.get("content-type")

    @property
    def charset(self) -> str | None:
        value = self.content_type
        if value is None:
            return None
        match = _CHARSET.search(value)
        return match.group(1).lower() if match else None

    @property
    def text(self) -> str:
        """Decode the body. Never raises, whatever the bytes are."""
        charset = self.charset or "utf-8"
        try:
            return self.body.decode(charset, "replace")
        except (LookupError, UnicodeError):
            return self.body.decode("utf-8", "replace")

    def header(self, name: str, default: str | None = None) -> str | None:
        return self.headers.get(name, default)

    @classmethod
    def from_parts(
        cls,
        status: int,
        reason: str,
        headers: "Headers | list[tuple[str, str]]",
        body: bytes,
        url: str,
    ) -> "Response":
        """Build a response from the parts a client read."""
        if isinstance(headers, Headers):
            collected = headers
        else:
            built = Headers.from_pairs(headers)
            if built.headers is None:
                assert built.error is not None
                raise built.error
            collected = built.headers
        return cls(status=status, reason=reason, headers=collected, body=body, url=url)
