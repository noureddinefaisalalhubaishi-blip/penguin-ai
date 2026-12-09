"""The HTTP method as a closed enum.

A caller sends text; the API keeps a small, known set. A method that is not in
the set is refused with data, not an exception.
"""

from __future__ import annotations

from enum import Enum


class Method(str, Enum):
    """Methods the API vocabulary knows. The value is the wire spelling."""

    GET = "GET"
    POST = "POST"
    PUT = "PUT"
    PATCH = "PATCH"
    DELETE = "DELETE"
    HEAD = "HEAD"
    OPTIONS = "OPTIONS"

    @classmethod
    def parse(cls, value: object) -> "Method | None":
        """Parse a method name case-insensitively, or return ``None``."""
        if isinstance(value, Method):
            return value
        if not isinstance(value, str):
            return None
        try:
            return cls(value.strip().upper())
        except ValueError:
            return None

    @property
    def is_safe(self) -> bool:
        """True when the method is not expected to change server state."""
        return self in (Method.GET, Method.HEAD, Method.OPTIONS)

    @property
    def has_body(self) -> bool:
        """True when the method commonly carries a request body."""
        return self in (Method.POST, Method.PUT, Method.PATCH)


SAFE_METHODS: tuple[Method, ...] = (Method.GET, Method.HEAD, Method.OPTIONS)
