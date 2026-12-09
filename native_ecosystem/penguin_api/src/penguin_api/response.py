"""The response vocabulary: what comes back.

A response is a status, headers and bytes, plus the one JSON path the API
offers. Serialisation is deterministic: the same response always produces the
same bytes, and the length is computed, never trusted from input.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .errors import APIError
from .headers import Headers
from .jsonio import json_bytes
from .status import Status, is_error, phrase

MAX_RESPONSE_BODY = 8 * 1024 * 1024
JSON_CONTENT_TYPE = "application/json; charset=utf-8"
TEXT_CONTENT_TYPE = "text/plain; charset=utf-8"


@dataclass(frozen=True)
class Response:
    """One response. Immutable; built by the API, sent by a server."""

    status: int = int(Status.OK)
    headers: Headers = field(default_factory=Headers.empty)
    body: bytes = b""

    def __post_init__(self) -> None:
        if isinstance(self.status, bool) or not isinstance(self.status, int):
            raise ValueError("status must be an integer")
        if not 100 <= self.status <= 599:
            raise ValueError("status must be between 100 and 599")
        if not isinstance(self.headers, Headers):
            raise ValueError("headers must be a Headers value")
        body = self.body
        if not isinstance(body, (bytes, bytearray, memoryview)):
            raise ValueError("body must be bytes")
        body = bytes(body)
        if len(body) > MAX_RESPONSE_BODY:
            raise ValueError(f"body may be at most {MAX_RESPONSE_BODY} bytes")
        object.__setattr__(self, "body", body)

    @property
    def content_type(self) -> str | None:
        return self.headers.get("content-type")

    @property
    def ok(self) -> bool:
        return not is_error(self.status)

    @classmethod
    def json(
        cls,
        payload: object,
        status: int = int(Status.OK),
        headers: Headers | None = None,
    ) -> "Response":
        """A JSON response. Serialisation errors are programmer errors."""
        base = Headers.from_pairs(
            (("Content-Type", JSON_CONTENT_TYPE),)
        ).headers
        assert base is not None
        merged = base if headers is None else base.merged(headers)
        return cls(status=status, headers=merged, body=json_bytes(payload))

    @classmethod
    def text(
        cls,
        text: str,
        status: int = int(Status.OK),
        headers: Headers | None = None,
    ) -> "Response":
        """A plain-text response."""
        base = Headers.from_pairs(
            (("Content-Type", TEXT_CONTENT_TYPE),)
        ).headers
        assert base is not None
        merged = base if headers is None else base.merged(headers)
        return cls(status=status, headers=merged, body=text.encode("utf-8"))

    @classmethod
    def empty(cls, status: int = int(Status.NO_CONTENT)) -> "Response":
        """A response with no body."""
        return cls(status=status, headers=Headers.empty(), body=b"")

    @classmethod
    def error(cls, failure: APIError) -> "Response":
        """The one error shape, as a JSON body with the mapped status."""
        return cls.json({"error": failure.to_dict()}, status=failure.status)

    def to_bytes(self) -> bytes:
        """Serialise to HTTP/1.1 wire bytes, deterministically."""
        lines = [f"HTTP/1.1 {self.status} {phrase(self.status)}\r\n"]
        for name, value in self.headers.items():
            lines.append(f"{name}: {value}\r\n")
        if "content-length" not in self.headers:
            lines.append(f"Content-Length: {len(self.body)}\r\n")
        lines.append("\r\n")
        return "".join(lines).encode("latin-1", "strict") + self.body
