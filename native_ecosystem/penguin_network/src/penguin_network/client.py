"""The client: check the destination, send one request, read a bounded reply.

The order is fixed. The policy runs first, on the URL and on every address the
host resolves to. Only then is a socket opened, and it is opened to the address
that was checked, not to the name again. The body is read in chunks with the
cap applied while reading, so a server that never stops cannot fill memory.

Nothing here reads a proxy variable, keeps a cookie, or adds a credential. A
request carries exactly the headers it was given, plus the three the protocol
needs: Host, User-Agent and Content-Length.
"""

from __future__ import annotations

import http.client
import math
import socket
import ssl
import time
from dataclasses import dataclass, field
from typing import Iterable
from urllib.parse import urljoin

from .errors import ErrorCode, NetworkError, Stage
from .headers import Headers
from .limits import (
    DEFAULT_CONNECT_TIMEOUT,
    DEFAULT_READ_TIMEOUT,
    DEFAULT_TOTAL_TIMEOUT,
    MAX_BODY_BYTES,
    MAX_REDIRECTS,
    MAX_REDIRECTS_LIMIT,
    MAX_TIMEOUT,
    READ_CHUNK,
    REDIRECT_STATUSES,
)
from .policy import DestinationPolicy, PolicyResult
from .request import Request, RequestResult
from .response import Response

USER_AGENT = "penguin-network/0.1"


def _check_seconds(name: str, value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number of seconds")
    number = float(value)
    if not math.isfinite(number) or number <= 0 or number > MAX_TIMEOUT:
        raise ValueError(f"{name} must be greater than zero and at most {MAX_TIMEOUT}")
    return number


@dataclass(frozen=True)
class ClientConfig:
    """The bounds and the policy one client works with."""

    policy: DestinationPolicy = field(default_factory=DestinationPolicy)
    connect_timeout: float = DEFAULT_CONNECT_TIMEOUT
    read_timeout: float = DEFAULT_READ_TIMEOUT
    total_timeout: float = DEFAULT_TOTAL_TIMEOUT
    max_body_bytes: int = MAX_BODY_BYTES
    max_redirects: int = MAX_REDIRECTS
    user_agent: str = USER_AGENT

    def __post_init__(self) -> None:
        if not isinstance(self.policy, DestinationPolicy):
            raise ValueError("policy must be a DestinationPolicy")
        object.__setattr__(
            self, "connect_timeout", _check_seconds("connect_timeout", self.connect_timeout)
        )
        object.__setattr__(
            self, "read_timeout", _check_seconds("read_timeout", self.read_timeout)
        )
        object.__setattr__(
            self, "total_timeout", _check_seconds("total_timeout", self.total_timeout)
        )
        if isinstance(self.max_body_bytes, bool) or not isinstance(self.max_body_bytes, int):
            raise ValueError("max_body_bytes must be an integer")
        if not 1 <= self.max_body_bytes <= MAX_BODY_BYTES:
            raise ValueError(f"max_body_bytes must be 1-{MAX_BODY_BYTES}")
        if isinstance(self.max_redirects, bool) or not isinstance(self.max_redirects, int):
            raise ValueError("max_redirects must be an integer")
        if not 0 <= self.max_redirects <= MAX_REDIRECTS_LIMIT:
            raise ValueError(f"max_redirects must be 0-{MAX_REDIRECTS_LIMIT}")
        if not isinstance(self.user_agent, str) or not self.user_agent:
            raise ValueError("user_agent must be text")


class _HTTPSConnection(http.client.HTTPSConnection):
    """An HTTPS connection to a checked address, verified against the name."""

    def __init__(self, host: str, port: int, *, server_hostname: str, timeout: float):
        super().__init__(host, port, timeout=timeout)
        self._server_hostname = server_hostname
        self._context = ssl.create_default_context()

    def connect(self) -> None:
        sock = socket.create_connection((self.host, self.port), self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=self._server_hostname)


class Client:
    """A small HTTP client that refuses more than it accepts."""

    def __init__(self, config: ClientConfig | None = None):
        if config is None:
            config = ClientConfig()
        if not isinstance(config, ClientConfig):
            raise TypeError("config must be a ClientConfig")
        self._config = config

    @property
    def config(self) -> ClientConfig:
        return self._config

    @property
    def policy(self) -> DestinationPolicy:
        return self._config.policy

    # ------------------------------------------------------------- public API

    def request(
        self,
        method: str,
        url: str,
        headers: "Iterable[tuple[str, str]] | Headers | None" = None,
        body: bytes | bytearray | memoryview = b"",
    ) -> Response:
        """Build one request and send it."""
        built: RequestResult = Request.build(method, url, headers, body)
        if built.request is None:
            assert built.error is not None
            raise built.error
        return self.send(built.request)

    def send(self, request: Request) -> Response:
        """Check the destination, send the request, read a bounded response."""
        if not isinstance(request, Request):
            raise TypeError("request must be a Request")
        decision: PolicyResult = self._config.policy.check_url(request.url)
        if decision.error is not None:
            raise decision.error
        assert decision.parsed is not None
        address = decision.addresses[0]

        deadline = time.monotonic() + self._config.total_timeout
        connection = self._open(address, request, deadline)
        try:
            self._write(connection, request, deadline)
            return self._read(connection, request, deadline)
        finally:
            try:
                connection.close()
            except OSError:
                pass

    def follow_redirects(
        self, request: Request, max_redirects: int | None = None
    ) -> Response:
        """Follow a 30x chain, re-checking the policy on every hop."""
        if not isinstance(request, Request):
            raise TypeError("request must be a Request")
        limit = self._config.max_redirects if max_redirects is None else max_redirects
        if isinstance(limit, bool) or not isinstance(limit, int):
            raise ValueError("max_redirects must be an integer")
        if not 0 <= limit <= MAX_REDIRECTS_LIMIT:
            raise ValueError(f"max_redirects must be 0-{MAX_REDIRECTS_LIMIT}")

        current = request
        for hop in range(limit + 1):
            response = self.send(current)
            if response.status not in REDIRECT_STATUSES:
                return response
            if hop >= limit:
                raise NetworkError(
                    ErrorCode.TOO_MANY_REDIRECTS,
                    f"more than {limit} redirects were followed",
                    Stage.POLICY,
                )
            location = response.header("location")
            if not location:
                raise NetworkError(
                    ErrorCode.REDIRECT_WITHOUT_LOCATION,
                    "a redirect must carry a Location header",
                    Stage.PROTOCOL,
                )
            target = urljoin(current.url, location)
            # The next hop is a new destination, so it is checked as one.
            decision = self._config.policy.check_url(target)
            if decision.error is not None:
                raise decision.error
            method = "GET" if response.status == 303 else current.method
            body = b"" if response.status == 303 else current.body
            headers = current.headers.without("host").without("content-length")
            if not body:
                headers = headers.without("content-type")
            built = Request.build(method, target, headers, body)
            if built.request is None:
                assert built.error is not None
                raise built.error
            current = built.request
        raise NetworkError(  # pragma: no cover - the loop always returns or raises
            ErrorCode.TOO_MANY_REDIRECTS,
            "the redirect chain did not end",
            Stage.POLICY,
        )

    # --------------------------------------------------------------- internals

    def _open(self, address: str, request: Request, deadline: float) -> http.client.HTTPConnection:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise NetworkError(
                ErrorCode.TIMEOUT, "the total timeout expired", Stage.TIMEOUT
            )
        timeout = min(self._config.connect_timeout, remaining)
        try:
            if request.scheme == "https":
                connection: http.client.HTTPConnection = _HTTPSConnection(
                    address,
                    request.port,
                    server_hostname=request.host,
                    timeout=timeout,
                )
            else:
                connection = http.client.HTTPConnection(
                    address, request.port, timeout=timeout
                )
            connection.connect()
        except (socket.timeout, TimeoutError):
            raise NetworkError(
                ErrorCode.TIMEOUT, "the connection timed out", Stage.TIMEOUT
            ) from None
        except (OSError, ssl.SSLError):
            raise NetworkError(
                ErrorCode.CONNECT_FAILED, "the connection failed", Stage.CONNECT
            ) from None
        return connection

    def _write(self, connection: http.client.HTTPConnection, request: Request, deadline: float) -> None:
        headers = request.headers
        if "host" not in headers:
            headers = headers.merged(
                Headers.from_pairs((("Host", request.parsed.host_header),)).headers
            )
        if "user-agent" not in headers:
            headers = headers.merged(
                Headers.from_pairs((("User-Agent", self._config.user_agent),)).headers
            )
        if request.body and "content-length" not in headers:
            headers = headers.merged(
                Headers.from_pairs((("Content-Length", str(len(request.body))),)).headers
            )
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise NetworkError(
                ErrorCode.TIMEOUT, "the total timeout expired", Stage.TIMEOUT
            )
        try:
            connection.putrequest(
                request.method,
                request.parsed.target,
                skip_host=True,
                skip_accept_encoding=True,
            )
            for name, value in headers.items():
                connection.putheader(name, value)
            connection.endheaders(request.body or None)
        except (socket.timeout, TimeoutError):
            raise NetworkError(
                ErrorCode.TIMEOUT, "the request timed out", Stage.TIMEOUT
            ) from None
        except (OSError, http.client.HTTPException):
            raise NetworkError(
                ErrorCode.CONNECT_FAILED, "the request could not be sent", Stage.CONNECT
            ) from None

    def _read(
        self, connection: http.client.HTTPConnection, request: Request, deadline: float
    ) -> Response:
        try:
            raw = connection.getresponse()
        except (socket.timeout, TimeoutError):
            raise NetworkError(
                ErrorCode.TIMEOUT, "the response timed out", Stage.TIMEOUT
            ) from None
        except http.client.BadStatusLine:
            raise NetworkError(
                ErrorCode.MALFORMED_RESPONSE,
                "the status line is not an HTTP status line",
                Stage.PROTOCOL,
            ) from None
        except (http.client.HTTPException, OSError):
            raise NetworkError(
                ErrorCode.MALFORMED_RESPONSE,
                "the response could not be read",
                Stage.PROTOCOL,
            ) from None

        declared = raw.getheader("content-length")
        if declared is not None:
            try:
                length = int(declared.strip())
            except (TypeError, ValueError):
                raise NetworkError(
                    ErrorCode.MALFORMED_RESPONSE,
                    "the Content-Length header is not a number",
                    Stage.PROTOCOL,
                ) from None
            if length < 0:
                raise NetworkError(
                    ErrorCode.MALFORMED_RESPONSE,
                    "the Content-Length header is negative",
                    Stage.PROTOCOL,
                )
            if length > self._config.max_body_bytes:
                raise NetworkError(
                    ErrorCode.RESPONSE_TOO_LARGE,
                    f"the body may be at most {self._config.max_body_bytes} bytes",
                    Stage.SIZE,
                )

        chunks: list[bytes] = []
        total = 0
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise NetworkError(
                    ErrorCode.TIMEOUT, "the total timeout expired", Stage.TIMEOUT
                )
            sock = getattr(connection, "sock", None)
            if sock is not None:
                try:
                    sock.settimeout(min(self._config.read_timeout, remaining))
                except OSError:  # pragma: no cover - closed under us
                    pass
            try:
                chunk = raw.read(READ_CHUNK)
            except (socket.timeout, TimeoutError):
                raise NetworkError(
                    ErrorCode.TIMEOUT, "the response timed out", Stage.TIMEOUT
                ) from None
            except http.client.IncompleteRead:
                raise NetworkError(
                    ErrorCode.TRUNCATED_BODY,
                    "the body ended before its declared length",
                    Stage.PROTOCOL,
                ) from None
            except (http.client.HTTPException, OSError):
                raise NetworkError(
                    ErrorCode.MALFORMED_RESPONSE,
                    "the body could not be read",
                    Stage.PROTOCOL,
                ) from None
            if not chunk:
                break
            total += len(chunk)
            if total > self._config.max_body_bytes:
                raise NetworkError(
                    ErrorCode.RESPONSE_TOO_LARGE,
                    f"the body may be at most {self._config.max_body_bytes} bytes",
                    Stage.SIZE,
                )
            chunks.append(chunk)

        body = b"".join(chunks)
        if declared is not None and len(body) < int(declared.strip()):
            raise NetworkError(
                ErrorCode.TRUNCATED_BODY,
                "the body ended before its declared length",
                Stage.PROTOCOL,
            )
        try:
            headers = Headers.from_pairs(raw.getheaders())
        except Exception:  # pragma: no cover - getheaders returns pairs
            headers = None
        if headers is None or headers.headers is None:
            raise NetworkError(
                ErrorCode.MALFORMED_RESPONSE,
                "the response headers are not valid",
                Stage.PROTOCOL,
            )
        return Response(
            status=raw.status,
            reason=raw.reason or "",
            headers=headers.headers,
            body=body,
            url=request.url,
        )
