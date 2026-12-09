"""One base error type and a small set of domain errors.

Every error carries a stable machine code, a short human message, and the HTTP
status it maps to, so any layer can turn it into one API error response without
knowing which layer raised it. The message names the rule, never the value.
"""

from __future__ import annotations

from typing import Mapping

from .constants import MAX_ERROR_DETAILS


class CoreError(Exception):
    """The base error. Every domain error is one of these."""

    code = "core_error"
    status = 500

    def __init__(self, message: str, *, details: Mapping[str, str] | None = None):
        self.message = str(message)
        self.details = _clean_details(details)
        super().__init__(f"{self.code}: {self.message}")

    @property
    def http_status(self) -> int:
        return self.status

    def to_dict(self) -> dict[str, object]:
        return {
            "code": self.code,
            "message": self.message,
            "details": dict(self.details),
        }

    def as_response(self) -> dict[str, object]:
        """The one error shape an API caller sees."""
        return {
            "error": {
                "code": self.code,
                "message": self.message,
                "details": dict(self.details),
                "status": self.status,
            }
        }

    def __repr__(self) -> str:
        return f"{type(self).__name__}(code={self.code!r}, status={self.status})"


class ValidationError(CoreError):
    """The input does not meet a rule."""

    code = "validation_error"
    status = 422


class NotFoundError(CoreError):
    """The thing asked for does not exist."""

    code = "not_found"
    status = 404


class ConflictError(CoreError):
    """The request conflicts with the current state."""

    code = "conflict"
    status = 409


class InvalidStateError(ConflictError):
    """The operation is not allowed in the current state."""

    code = "invalid_state"


class AccessDeniedError(CoreError):
    """The caller may not do this."""

    code = "access_denied"
    status = 403


class RateLimitedError(CoreError):
    """Too many requests; try again later."""

    code = "rate_limited"
    status = 429


class UnavailableError(CoreError):
    """A component this request needs is not available."""

    code = "unavailable"
    status = 503


def _clean_details(details: Mapping[str, str] | None) -> dict[str, str]:
    if details is None:
        return {}
    if not isinstance(details, Mapping):
        raise TypeError("details must be a mapping")
    cleaned: dict[str, str] = {}
    for key, value in details.items():
        if len(cleaned) >= MAX_ERROR_DETAILS:
            break
        cleaned[str(key)[:64]] = str(value)[:200]
    return cleaned


def error_response(error: CoreError) -> dict[str, object]:
    """Turn any :class:`CoreError` into the one API error response."""
    if not isinstance(error, CoreError):
        raise TypeError("error must be a CoreError")
    return error.as_response()
