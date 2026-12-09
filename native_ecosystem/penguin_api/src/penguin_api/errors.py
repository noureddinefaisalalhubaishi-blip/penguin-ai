"""The one error shape the API returns.

Every refusal PENGUIN API produces — a bad request line, a missing route, a
failed body validation, a route with no validator — is an :class:`APIError`.
It carries a stable machine code, a short message, an optional field path and
the HTTP status it maps to. A message names the rule; it never repeats the
hostile value (see ``docs/SECURITY.md``).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any


class ErrorCode(str, Enum):
    """Stable machine codes. The value string is part of the contract."""

    INVALID_METHOD = "invalid_method"
    INVALID_TARGET = "invalid_target"
    INVALID_PATH = "invalid_path"
    INVALID_HEADER = "invalid_header"
    TOO_MANY_HEADERS = "too_many_headers"
    HEADERS_TOO_LARGE = "headers_too_large"
    INVALID_QUERY = "invalid_query"
    TOO_MANY_QUERY_PARAMS = "too_many_query_params"
    QUERY_TOO_LARGE = "query_too_large"
    PAYLOAD_TOO_LARGE = "payload_too_large"
    INVALID_ROUTE = "invalid_route"
    NOT_FOUND = "not_found"
    METHOD_NOT_ALLOWED = "method_not_allowed"
    UNSUPPORTED_MEDIA_TYPE = "unsupported_media_type"
    MISSING_BODY = "missing_body"
    INVALID_JSON = "invalid_json"
    VALIDATION_FAILED = "validation_failed"
    NO_VALIDATOR = "no_validator"
    NO_HANDLER = "no_handler"
    INTERNAL_ERROR = "internal_error"


_DEFAULT_STATUS: dict[ErrorCode, int] = {
    ErrorCode.INVALID_METHOD: 400,
    ErrorCode.INVALID_TARGET: 400,
    ErrorCode.INVALID_PATH: 400,
    ErrorCode.INVALID_HEADER: 400,
    ErrorCode.TOO_MANY_HEADERS: 431,
    ErrorCode.HEADERS_TOO_LARGE: 431,
    ErrorCode.INVALID_QUERY: 400,
    ErrorCode.TOO_MANY_QUERY_PARAMS: 400,
    ErrorCode.QUERY_TOO_LARGE: 400,
    ErrorCode.PAYLOAD_TOO_LARGE: 413,
    ErrorCode.INVALID_ROUTE: 500,
    ErrorCode.NOT_FOUND: 404,
    ErrorCode.METHOD_NOT_ALLOWED: 405,
    ErrorCode.UNSUPPORTED_MEDIA_TYPE: 415,
    ErrorCode.MISSING_BODY: 400,
    ErrorCode.INVALID_JSON: 400,
    ErrorCode.VALIDATION_FAILED: 422,
    ErrorCode.NO_VALIDATOR: 501,
    ErrorCode.NO_HANDLER: 501,
    ErrorCode.INTERNAL_ERROR: 500,
}


@dataclass(frozen=True, slots=True)
class APIError:
    """One reason the API refused or could not serve a request."""

    code: ErrorCode
    message: str
    path: str | None = None
    status: int = 400

    @property
    def code_value(self) -> str:
        return self.code.value

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code.value,
            "message": self.message,
            "path": self.path,
            "status": self.status,
        }

    def __str__(self) -> str:
        where = f" at {self.path}" if self.path else ""
        return f"{self.code.value}: {self.message}{where} ({self.status})"


def error(
    code: ErrorCode,
    message: str,
    *,
    path: str | None = None,
    status: int | None = None,
) -> APIError:
    """Build an error, taking the status from the code unless one is given."""
    resolved = _DEFAULT_STATUS[code] if status is None else status
    if not 100 <= resolved <= 599:
        raise ValueError("status must be between 100 and 599")
    return APIError(code=code, message=message, path=path, status=resolved)


def default_status(code: ErrorCode) -> int:
    """The HTTP status a code maps to when no explicit status is given."""
    return _DEFAULT_STATUS[code]


def is_api_error(value: object) -> bool:
    """True for an :class:`APIError`; useful for duck-typed call boundaries."""
    return isinstance(value, APIError)
