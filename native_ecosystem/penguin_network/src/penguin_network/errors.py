"""One error shape for everything this layer can refuse or fail.

An error carries a stable machine code, a short human message, and the stage
that failed. The message names the rule, never the value: a refused host is
"the host is not allowed", not the host itself.
"""

from __future__ import annotations

from enum import Enum


class Stage(str, Enum):
    """Where in the request a failure happened."""

    POLICY = "policy"
    CONNECT = "connect"
    TIMEOUT = "timeout"
    SIZE = "size"
    PROTOCOL = "protocol"


class ErrorCode(str, Enum):
    """A stable machine code. Callers may branch on these."""

    INVALID_SCHEME = "invalid_scheme"
    INVALID_URL = "invalid_url"
    INVALID_HOST = "invalid_host"
    INVALID_PORT = "invalid_port"
    INVALID_METHOD = "invalid_method"
    INVALID_HEADER = "invalid_header"
    INVALID_BODY = "invalid_body"
    HOST_NOT_ALLOWED = "host_not_allowed"
    ADDRESS_FORBIDDEN = "address_forbidden"
    RESOLVE_FAILED = "resolve_failed"
    CONNECT_FAILED = "connect_failed"
    TIMEOUT = "timeout"
    REQUEST_TOO_LARGE = "request_too_large"
    RESPONSE_TOO_LARGE = "response_too_large"
    MALFORMED_RESPONSE = "malformed_response"
    TRUNCATED_BODY = "truncated_body"
    TOO_MANY_REDIRECTS = "too_many_redirects"
    REDIRECT_WITHOUT_LOCATION = "redirect_without_location"


class NetworkError(Exception):
    """A refusal or a failure, with a code and the stage that produced it."""

    def __init__(self, code: ErrorCode, message: str, stage: Stage):
        if not isinstance(code, ErrorCode):
            raise TypeError("code must be an ErrorCode")
        if not isinstance(stage, Stage):
            raise TypeError("stage must be a Stage")
        self.code = code
        self.stage = stage
        self.message = str(message)
        super().__init__(f"{code.value} ({stage.value}): {self.message}")

    def to_dict(self) -> dict[str, str]:
        return {
            "code": self.code.value,
            "message": self.message,
            "stage": self.stage.value,
        }

    def __repr__(self) -> str:
        return f"NetworkError(code={self.code.value!r}, stage={self.stage.value!r})"


def is_network_error(value: object) -> bool:
    return isinstance(value, NetworkError)
