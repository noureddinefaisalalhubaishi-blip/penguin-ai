"""HTTP status codes with their meanings.

One named constant per status the API can return, plus the standard phrase and
the class tests a caller needs. The numbers are HTTP's; the meanings are the
API's promise about what a caller should do next.
"""

from __future__ import annotations

from enum import IntEnum


class Status(IntEnum):
    """Status codes the API uses. Numeric values are the HTTP values."""

    CONTINUE = 100
    OK = 200
    CREATED = 201
    ACCEPTED = 202
    NO_CONTENT = 204
    MOVED_PERMANENTLY = 301
    FOUND = 302
    NOT_MODIFIED = 304
    BAD_REQUEST = 400
    UNAUTHORIZED = 401
    FORBIDDEN = 403
    NOT_FOUND = 404
    METHOD_NOT_ALLOWED = 405
    CONFLICT = 409
    GONE = 410
    UNSUPPORTED_MEDIA_TYPE = 415
    UNPROCESSABLE_ENTITY = 422
    REQUEST_HEADER_FIELDS_TOO_LARGE = 431
    INTERNAL_SERVER_ERROR = 500
    NOT_IMPLEMENTED = 501
    BAD_GATEWAY = 502
    SERVICE_UNAVAILABLE = 503
    GATEWAY_TIMEOUT = 504


_PHRASES: dict[int, str] = {
    100: "Continue",
    200: "OK",
    201: "Created",
    202: "Accepted",
    204: "No Content",
    301: "Moved Permanently",
    302: "Found",
    304: "Not Modified",
    400: "Bad Request",
    401: "Unauthorized",
    403: "Forbidden",
    404: "Not Found",
    405: "Method Not Allowed",
    409: "Conflict",
    410: "Gone",
    415: "Unsupported Media Type",
    422: "Unprocessable Entity",
    431: "Request Header Fields Too Large",
    500: "Internal Server Error",
    501: "Not Implemented",
    502: "Bad Gateway",
    503: "Service Unavailable",
    504: "Gateway Timeout",
}

_MEANINGS: dict[int, str] = {
    200: "the request succeeded and the body carries the result",
    201: "a resource was created; its location is in the body or headers",
    202: "the request was accepted and will be handled later",
    204: "the request succeeded and there is no body",
    400: "the request is malformed and must be corrected before retrying",
    401: "the caller must authenticate",
    403: "the caller is known and is not allowed to do this",
    404: "no resource exists at this path",
    405: "the path exists but not for this method",
    415: "the body's declared content type is not accepted here",
    422: "the request is well formed but its content fails the declared rules",
    431: "the request headers exceed the allowed count or size",
    500: "the server failed and the caller should retry later",
    501: "this capability is declared but not implemented",
    503: "the server is not ready to serve this request",
}


def phrase(status: int) -> str:
    """The standard reason phrase for a status, or ``"Unknown"``."""
    return _PHRASES.get(int(status), "Unknown")


def meaning(status: int) -> str:
    """A one-line meaning of a status from the API's point of view."""
    return _MEANINGS.get(int(status), "no meaning is assigned to this status")


def is_informational(status: int) -> bool:
    return 100 <= int(status) <= 199


def is_success(status: int) -> bool:
    return 200 <= int(status) <= 299


def is_redirect(status: int) -> bool:
    return 300 <= int(status) <= 399


def is_client_error(status: int) -> bool:
    return 400 <= int(status) <= 499


def is_server_error(status: int) -> bool:
    return 500 <= int(status) <= 599


def is_error(status: int) -> bool:
    return int(status) >= 400
