"""The request: a method, a URL, headers and bytes.

A request is built once and checked once. The URL is parsed into its parts so
the policy can look at the host without guessing, and so the client can send a
request line that is exactly what was checked. A URL that carries credentials
is refused: this layer has no place to keep them and no wish to send them.
"""

from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from typing import Iterable
from urllib.parse import urlsplit

from .errors import ErrorCode, NetworkError, Stage
from .headers import Headers
from .limits import MAX_REQUEST_BODY_BYTES, MAX_URL_BYTES

_METHOD = re.compile(r"^[A-Z]{1,16}$")
_FORBIDDEN_URL = re.compile(r"[\x00-\x20\x7f]")
DEFAULT_PORTS = {"http": 80, "https": 443}


@dataclass(frozen=True)
class ParsedURL:
    """The parts of a URL this layer is willing to look at."""

    scheme: str
    host: str
    port: int
    path: str
    query: str
    url: str

    @property
    def target(self) -> str:
        return f"{self.path}?{self.query}" if self.query else self.path

    @property
    def is_ip_literal(self) -> bool:
        try:
            ipaddress.ip_address(self.host)
        except ValueError:
            return False
        return True

    @property
    def host_header(self) -> str:
        host = f"[{self.host}]" if ":" in self.host else self.host
        default = DEFAULT_PORTS.get(self.scheme)
        return host if self.port == default else f"{host}:{self.port}"


def parse_url(url: object) -> ParsedURL:
    """Parse a URL or raise :class:`NetworkError`. Never echoes the value."""
    if not isinstance(url, str):
        raise NetworkError(ErrorCode.INVALID_URL, "the URL must be text", Stage.POLICY)
    if not url:
        raise NetworkError(ErrorCode.INVALID_URL, "the URL is empty", Stage.POLICY)
    if len(url) > MAX_URL_BYTES:
        raise NetworkError(
            ErrorCode.INVALID_URL,
            f"the URL may be at most {MAX_URL_BYTES} bytes",
            Stage.POLICY,
        )
    if _FORBIDDEN_URL.search(url):
        raise NetworkError(
            ErrorCode.INVALID_URL,
            "the URL must not contain spaces or control characters",
            Stage.POLICY,
        )
    try:
        parts = urlsplit(url)
    except ValueError:
        raise NetworkError(
            ErrorCode.INVALID_URL, "the URL cannot be parsed", Stage.POLICY
        ) from None
    scheme = parts.scheme.lower()
    if not scheme:
        raise NetworkError(
            ErrorCode.INVALID_SCHEME, "the URL must name a scheme", Stage.POLICY
        )
    if scheme not in DEFAULT_PORTS:
        raise NetworkError(
            ErrorCode.INVALID_SCHEME,
            "the scheme must be http or https",
            Stage.POLICY,
        )
    if "@" in parts.netloc:
        raise NetworkError(
            ErrorCode.INVALID_URL,
            "the URL must not carry credentials",
            Stage.POLICY,
        )
    try:
        host = parts.hostname
    except ValueError:
        raise NetworkError(
            ErrorCode.INVALID_HOST, "the host cannot be read", Stage.POLICY
        ) from None
    if not host:
        raise NetworkError(ErrorCode.INVALID_HOST, "the URL has no host", Stage.POLICY)
    if len(host) > 253:
        raise NetworkError(
            ErrorCode.INVALID_HOST, "the host is too long", Stage.POLICY
        )
    try:
        port = parts.port
    except ValueError:
        raise NetworkError(
            ErrorCode.INVALID_PORT, "the port must be a number", Stage.POLICY
        ) from None
    if port is None:
        port = DEFAULT_PORTS[scheme]
    if not 1 <= port <= 65535:
        raise NetworkError(
            ErrorCode.INVALID_PORT, "the port must be 1-65535", Stage.POLICY
        )
    path = parts.path or "/"
    if not path.startswith("/"):
        raise NetworkError(
            ErrorCode.INVALID_URL, "the path must start with '/'", Stage.POLICY
        )
    return ParsedURL(
        scheme=scheme,
        host=host,
        port=port,
        path=path,
        query=parts.query,
        url=f"{scheme}://{parts.netloc}{path}"
        + (f"?{parts.query}" if parts.query else ""),
    )


@dataclass(frozen=True)
class Request:
    """One request, already checked. Immutable."""

    method: str
    url: str
    headers: Headers
    body: bytes
    parsed: ParsedURL

    @property
    def host(self) -> str:
        return self.parsed.host

    @property
    def port(self) -> int:
        return self.parsed.port

    @property
    def scheme(self) -> str:
        return self.parsed.scheme

    def header(self, name: str, default: str | None = None) -> str | None:
        return self.headers.get(name, default)

    @classmethod
    def build(
        cls,
        method: object,
        url: object,
        headers: "Iterable[tuple[str, str]] | Headers | None" = None,
        body: bytes | bytearray | memoryview = b"",
    ) -> "RequestResult":
        """Build a request, returning one error instead of raising."""
        text = method.strip().upper() if isinstance(method, str) else None
        if text is None or not _METHOD.match(text):
            return RequestResult(
                request=None,
                error=NetworkError(
                    ErrorCode.INVALID_METHOD,
                    "the method must be 1-16 upper-case letters",
                    Stage.POLICY,
                ),
            )
        try:
            parsed = parse_url(url)
        except NetworkError as failure:
            return RequestResult(request=None, error=failure)

        if headers is None:
            collected = Headers.empty()
        elif isinstance(headers, Headers):
            collected = headers
        else:
            built = Headers.from_pairs(headers)
            if built.headers is None:
                return RequestResult(request=None, error=built.error)
            collected = built.headers

        if not isinstance(body, (bytes, bytearray, memoryview)):
            return RequestResult(
                request=None,
                error=NetworkError(
                    ErrorCode.INVALID_BODY, "the body must be bytes", Stage.POLICY
                ),
            )
        payload = bytes(body)
        if len(payload) > MAX_REQUEST_BODY_BYTES:
            return RequestResult(
                request=None,
                error=NetworkError(
                    ErrorCode.REQUEST_TOO_LARGE,
                    f"the body may be at most {MAX_REQUEST_BODY_BYTES} bytes",
                    Stage.SIZE,
                ),
            )
        return RequestResult(
            request=cls(
                method=text,
                url=parsed.url,
                headers=collected,
                body=payload,
                parsed=parsed,
            ),
            error=None,
        )


@dataclass(frozen=True)
class RequestResult:
    """A request build either produced a request or one error."""

    request: Request | None
    error: NetworkError | None

    @property
    def ok(self) -> bool:
        return self.error is None
