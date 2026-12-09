"""The request vocabulary: what a caller sends.

A request is a method, a target, headers and bytes. It is built once, bounded
and decoded: body size is checked before anything is parsed, headers and query
parameters are capped, and a bad escape or a parent reference in the path is
reported as data. Building a request never touches a socket.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .errors import APIError, ErrorCode, error
from .headers import MAX_HEADER_BYTES, MAX_HEADER_COUNT, Headers, HeadersResult
from .method import Method
from .query import (
    MAX_QUERY_BYTES,
    MAX_QUERY_PARAMS,
    Query,
    QueryResult,
    percent_decode,
)

MAX_PATH_BYTES = 2048
MAX_BODY_BYTES = 1024 * 1024
JSON_MEDIA_TYPE = "application/json"


@dataclass(frozen=True, slots=True)
class RequestLimits:
    """The hard caps a request is built against."""

    max_body_bytes: int = MAX_BODY_BYTES
    max_headers: int = MAX_HEADER_COUNT
    max_header_bytes: int = MAX_HEADER_BYTES
    max_query_params: int = MAX_QUERY_PARAMS
    max_query_bytes: int = MAX_QUERY_BYTES
    max_path_bytes: int = MAX_PATH_BYTES

    def __post_init__(self) -> None:
        for name in (
            "max_body_bytes",
            "max_headers",
            "max_header_bytes",
            "max_query_params",
            "max_query_bytes",
            "max_path_bytes",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")


DEFAULT_REQUEST_LIMITS = RequestLimits()


@dataclass(frozen=True)
class Request:
    """One decoded request. Immutable and free of I/O."""

    method: Method
    raw_target: str
    raw_path: str
    path: str
    query: Query
    headers: Headers
    body: bytes = b""
    content_type: str | None = None
    limits: RequestLimits = DEFAULT_REQUEST_LIMITS

    @property
    def is_json(self) -> bool:
        """True for ``application/json`` and any ``+json`` media type."""
        if self.content_type is None:
            return False
        media = self.content_type.split(";", 1)[0].strip().lower()
        return media == JSON_MEDIA_TYPE or media.endswith("+json")

    def header(self, name: str, default: str | None = None) -> str | None:
        return self.headers.get(name, default)

    @classmethod
    def build(
        cls,
        method: "str | Method",
        target: str,
        headers: "Iterable[tuple[str, str]] | Headers | None" = None,
        body: bytes | bytearray | memoryview = b"",
        limits: RequestLimits | None = None,
    ) -> "RequestResult":
        """Build a request, returning errors instead of raising on bad input."""
        active = DEFAULT_REQUEST_LIMITS if limits is None else limits
        resolved, errors = _parse_method(method)
        if errors:
            return RequestResult(request=None, errors=tuple(errors))
        assert resolved is not None

        raw_body = _body_bytes(body)
        if len(raw_body) > active.max_body_bytes:
            return RequestResult(
                request=None,
                errors=(
                    error(
                        ErrorCode.PAYLOAD_TOO_LARGE,
                        f"the body may be at most {active.max_body_bytes} bytes",
                        path="body",
                        status=413,
                    ),
                ),
            )

        parsed_headers, header_errors = _parse_headers(headers, active)
        errors.extend(header_errors)
        if parsed_headers is None:
            return RequestResult(request=None, errors=tuple(errors))

        parsed_target = _parse_target(target, active)
        if parsed_target is None:
            errors.append(
                error(
                    ErrorCode.INVALID_TARGET,
                    "the request target must be text starting with '/'",
                    path="target",
                )
            )
            return RequestResult(request=None, errors=tuple(errors))
        raw_path, raw_query = parsed_target

        query_result: QueryResult = Query.from_string(
            raw_query,
            max_params=active.max_query_params,
            max_bytes=active.max_query_bytes,
        )
        if not query_result.ok:
            errors.extend(query_result.errors)
            return RequestResult(request=None, errors=tuple(errors))
        assert query_result.query is not None

        decoded, path_errors = _decode_path(raw_path, active)
        errors.extend(path_errors)
        if decoded is None:
            return RequestResult(request=None, errors=tuple(errors))

        content_type = parsed_headers.get("content-type")
        return RequestResult(
            request=cls(
                method=resolved,
                raw_target=target,
                raw_path=raw_path,
                path=decoded,
                query=query_result.query,
                headers=parsed_headers,
                body=raw_body,
                content_type=content_type,
                limits=active,
            ),
            errors=(),
        )


@dataclass(frozen=True)
class RequestResult:
    """A request build either produced a request or a list of errors."""

    request: Request | None
    errors: tuple[APIError, ...]

    @property
    def ok(self) -> bool:
        return not self.errors

    @property
    def first_error(self) -> APIError | None:
        return self.errors[0] if self.errors else None


def _body_bytes(body: object) -> bytes:
    if isinstance(body, bytes):
        return body
    if isinstance(body, (bytearray, memoryview)):
        return bytes(body)
    raise TypeError("body must be bytes-like")


def _parse_method(value: object) -> tuple[Method | None, list[APIError]]:
    method = Method.parse(value)
    if method is None:
        return None, [
            error(
                ErrorCode.INVALID_METHOD,
                "the method is not one this API knows",
                path="method",
            )
        ]
    return method, []


def _parse_headers(
    headers: object, limits: RequestLimits
) -> tuple[Headers | None, list[APIError]]:
    if headers is None:
        return Headers.empty(), []
    if isinstance(headers, Headers):
        return headers, []
    if not isinstance(headers, Iterable):
        return None, [
            error(
                ErrorCode.INVALID_HEADER,
                "headers must be a list of name and value pairs",
                path="headers",
            )
        ]
    result: HeadersResult = Headers.from_pairs(
        headers,
        max_count=limits.max_headers,
        max_bytes=limits.max_header_bytes,
    )
    return result.headers, list(result.errors)


def _parse_target(
    target: object, limits: RequestLimits
) -> tuple[str, str] | None:
    if not isinstance(target, str) or not target.startswith("/"):
        return None
    if len(target) > limits.max_path_bytes + limits.max_query_bytes + 1:
        return None
    raw_path, _separator, raw_query = target.partition("?")
    return raw_path, raw_query


def _decode_path(
    raw_path: str, limits: RequestLimits
) -> tuple[str | None, list[APIError]]:
    if len(raw_path) > limits.max_path_bytes:
        return None, [
            error(
                ErrorCode.INVALID_PATH,
                f"the path may be at most {limits.max_path_bytes} bytes",
                path="path",
            )
        ]
    if "\\" in raw_path:
        return None, [
            error(
                ErrorCode.INVALID_PATH,
                "the path must not contain backslashes",
                path="path",
            )
        ]
    stripped = raw_path[1:]
    if stripped == "":
        return "/", []
    segments: list[str] = []
    for raw_segment in stripped.split("/"):
        if raw_segment == "":
            return None, [
                error(
                    ErrorCode.INVALID_PATH,
                    "the path must not contain empty segments",
                    path="path",
                )
            ]
        segment, well_formed = percent_decode(raw_segment)
        if not well_formed:
            return None, [
                error(
                    ErrorCode.INVALID_PATH,
                    "the path contains a malformed percent escape",
                    path="path",
                )
            ]
        if "\x00" in segment:
            return None, [
                error(
                    ErrorCode.INVALID_PATH,
                    "the path must not contain NUL",
                    path="path",
                )
            ]
        if "/" in segment:
            # An encoded slash must not be able to invent a segment boundary.
            return None, [
                error(
                    ErrorCode.INVALID_PATH,
                    "an encoded slash must not appear inside a path segment",
                    path="path",
                )
            ]
        if segment in (".", ".."):
            return None, [
                error(
                    ErrorCode.INVALID_PATH,
                    "the path must not contain '.' or '..' segments",
                    path="path",
                )
            ]
        segments.append(segment)
    return "/" + "/".join(segments), []
