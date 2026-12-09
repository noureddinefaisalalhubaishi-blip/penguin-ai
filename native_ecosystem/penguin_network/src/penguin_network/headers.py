"""Headers: case-insensitive lookup, duplicates kept in order.

The same type is used on the way out and on the way in, so a header that cannot
be written cannot be read either. A name is a token; a value is visible text
with tabs, no CR, LF or NUL, and must fit in latin-1 because that is what goes
on the wire.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

from .errors import ErrorCode, NetworkError, Stage
from .limits import MAX_HEADER_BYTES, MAX_HEADER_COUNT

_NAME = re.compile(r"^[!#$%&'*+\-.^_`|~0-9A-Za-z]+$")
_FORBIDDEN_VALUE = re.compile(r"[\x00-\x08\x0a-\x1f\x7f]")


def is_valid_name(name: object) -> bool:
    return isinstance(name, str) and bool(_NAME.match(name))


def is_valid_value(value: object) -> bool:
    if not isinstance(value, str):
        return False
    if _FORBIDDEN_VALUE.search(value):
        return False
    try:
        value.encode("latin-1")
    except UnicodeEncodeError:
        return False
    return True


@dataclass(frozen=True)
class Headers:
    """An ordered list of name and value pairs, looked up without case."""

    _pairs: tuple[tuple[str, str], ...] = ()

    @classmethod
    def empty(cls) -> "Headers":
        return cls(())

    @classmethod
    def from_pairs(
        cls,
        pairs: Iterable[tuple[str, str]],
        *,
        max_count: int = MAX_HEADER_COUNT,
        max_bytes: int = MAX_HEADER_BYTES,
    ) -> "HeadersResult":
        collected: list[tuple[str, str]] = []
        total = 0
        for entry in pairs:
            if not isinstance(entry, (tuple, list)) or len(entry) != 2:
                return HeadersResult(
                    headers=None,
                    error=NetworkError(
                        ErrorCode.INVALID_HEADER,
                        "a header must be a name and a value",
                        Stage.POLICY,
                    ),
                )
            name, value = entry
            if not is_valid_name(name):
                return HeadersResult(
                    headers=None,
                    error=NetworkError(
                        ErrorCode.INVALID_HEADER,
                        "a header name must be a token",
                        Stage.POLICY,
                    ),
                )
            if not is_valid_value(value):
                return HeadersResult(
                    headers=None,
                    error=NetworkError(
                        ErrorCode.INVALID_HEADER,
                        "a header value must be visible text without line breaks",
                        Stage.POLICY,
                    ),
                )
            total += len(name) + len(value) + 4
            if len(collected) + 1 > max_count:
                return HeadersResult(
                    headers=None,
                    error=NetworkError(
                        ErrorCode.INVALID_HEADER,
                        f"at most {max_count} headers are allowed",
                        Stage.POLICY,
                    ),
                )
            if total > max_bytes:
                return HeadersResult(
                    headers=None,
                    error=NetworkError(
                        ErrorCode.INVALID_HEADER,
                        f"headers may be at most {max_bytes} bytes",
                        Stage.POLICY,
                    ),
                )
            collected.append((name, value))
        return HeadersResult(headers=cls(tuple(collected)), error=None)

    def get(self, name: str, default: str | None = None) -> str | None:
        lowered = name.lower()
        for key, value in self._pairs:
            if key.lower() == lowered:
                return value
        return default

    def get_all(self, name: str) -> tuple[str, ...]:
        lowered = name.lower()
        return tuple(value for key, value in self._pairs if key.lower() == lowered)

    def items(self) -> tuple[tuple[str, str], ...]:
        return self._pairs

    def names(self) -> tuple[str, ...]:
        return tuple(key for key, _ in self._pairs)

    def merged(self, other: "Headers") -> "Headers":
        return Headers(self._pairs + other._pairs)

    def without(self, name: str) -> "Headers":
        lowered = name.lower()
        return Headers(tuple(pair for pair in self._pairs if pair[0].lower() != lowered))

    def to_bytes(self) -> bytes:
        return "".join(f"{key}: {value}\r\n" for key, value in self._pairs).encode(
            "latin-1"
        )

    def __len__(self) -> int:
        return len(self._pairs)

    def __iter__(self):
        return iter(self._pairs)

    def __contains__(self, name: object) -> bool:
        return isinstance(name, str) and self.get(name) is not None

    def __getitem__(self, name: str) -> str:
        value = self.get(name)
        if value is None:
            raise KeyError(name)
        return value


@dataclass(frozen=True)
class HeadersResult:
    """A header build either produced a collection or one error."""

    headers: Headers | None
    error: NetworkError | None

    @property
    def ok(self) -> bool:
        return self.error is None
