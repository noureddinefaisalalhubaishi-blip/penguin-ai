"""Request and response headers: case-insensitive, multi-value, bounded.

Header names are matched case-insensitively and duplicates are kept in order,
so a caller that sends the same name twice can be read fully. Names and values
are checked against the HTTP token and field-value grammar; CR, LF and NUL are
refused, which is what stops header injection before it reaches a wire.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable, Iterator

from .errors import APIError, ErrorCode, error

MAX_HEADER_COUNT = 64
MAX_HEADER_BYTES = 8192

_NAME = re.compile(r"^[!#$%&'*+\-.^_`|~0-9A-Za-z]+$")
# Field values may contain visible ASCII, obs-text and horizontal tab. Every
# other control character, CR, LF and NUL in particular, is refused.
_VALUE = re.compile(r"^[^\x00-\x08\x0a-\x1f\x7f]*$")


def is_valid_name(name: object) -> bool:
    return isinstance(name, str) and bool(_NAME.match(name))


def is_valid_value(value: object) -> bool:
    if not isinstance(value, str) or not _VALUE.match(value):
        return False
    try:
        value.encode("latin-1")
    except UnicodeEncodeError:
        return False
    return True


@dataclass(frozen=True)
class Headers:
    """An immutable, ordered, case-insensitive header collection."""

    _pairs: tuple[tuple[str, str], ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        index: dict[str, list[int]] = {}
        for position, (name, _value) in enumerate(self._pairs):
            index.setdefault(name.lower(), []).append(position)
        object.__setattr__(self, "_index", {key: tuple(v) for key, v in index.items()})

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
        """Build headers from wire pairs, returning errors instead of raising."""
        collected: list[tuple[str, str]] = []
        errors: list[APIError] = []
        size = 0
        for entry in pairs:
            if not isinstance(entry, (tuple, list)) or len(entry) != 2:
                errors.append(
                    error(
                        ErrorCode.INVALID_HEADER,
                        "each header must be a name and a value",
                        path="headers",
                    )
                )
                continue
            name, value = entry
            if not is_valid_name(name) or not is_valid_value(value):
                errors.append(
                    error(
                        ErrorCode.INVALID_HEADER,
                        "a header name or value contains a refused character",
                        path="headers",
                    )
                )
                continue
            size += len(name) + len(value) + 4
            collected.append((name, value))

        if len(collected) > max_count:
            errors.append(
                error(
                    ErrorCode.TOO_MANY_HEADERS,
                    f"a request may carry at most {max_count} headers",
                    path="headers",
                )
            )
        if size > max_bytes:
            errors.append(
                error(
                    ErrorCode.HEADERS_TOO_LARGE,
                    f"headers may total at most {max_bytes} bytes",
                    path="headers",
                )
            )
        if errors:
            return HeadersResult(headers=None, errors=tuple(errors))
        return HeadersResult(headers=cls(tuple(collected)), errors=())

    def get(self, name: str, default: str | None = None) -> str | None:
        """The first value for a name, or ``default``."""
        positions = self._index.get(name.lower())
        if not positions:
            return default
        return self._pairs[positions[0]][1]

    def get_all(self, name: str) -> tuple[str, ...]:
        """Every value for a name, in the order sent."""
        positions = self._index.get(name.lower(), ())
        return tuple(self._pairs[position][1] for position in positions)

    def names(self) -> tuple[str, ...]:
        return tuple(name for name, _value in self._pairs)

    def items(self) -> tuple[tuple[str, str], ...]:
        return self._pairs

    def merged(self, other: "Headers") -> "Headers":
        """A new collection with ``other``'s headers appended."""
        return Headers(self._pairs + other._pairs)

    def __getitem__(self, name: str) -> str:
        value = self.get(name)
        if value is None:
            raise KeyError(name)
        return value

    def __contains__(self, name: object) -> bool:
        return isinstance(name, str) and name.lower() in self._index

    def __iter__(self) -> Iterator[str]:
        return iter(self._index)

    def __len__(self) -> int:
        return len(self._pairs)

    def to_bytes(self) -> bytes:
        """Serialise as wire header lines, each ending in CRLF."""
        lines = [f"{name}: {value}\r\n" for name, value in self._pairs]
        return "".join(lines).encode("latin-1", "strict")


@dataclass(frozen=True)
class HeadersResult:
    """A header build either produced headers or a list of errors."""

    headers: Headers | None
    errors: tuple[APIError, ...]

    @property
    def ok(self) -> bool:
        return not self.errors

    @property
    def first_error(self) -> APIError | None:
        return self.errors[0] if self.errors else None
