"""Query parameters and percent decoding.

A query string is decoded once, into an ordered multi-value map. Decoding is
strict about the shape of an escape and forgiving about the bytes: a malformed
``%`` sequence is reported as data, and invalid UTF-8 becomes U+FFFD instead of
an exception. The result is bounded by parameter count and total length.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Iterator
from urllib.parse import unquote

from .errors import APIError, ErrorCode, error

MAX_QUERY_PARAMS = 64
MAX_QUERY_BYTES = 8192

_HEX = frozenset("0123456789abcdefABCDEF")


def escapes_are_well_formed(text: str) -> bool:
    """True when every ``%`` in the text starts a two-digit hex escape."""
    index = 0
    length = len(text)
    while index < length:
        if text[index] != "%":
            index += 1
            continue
        if index + 2 >= length:
            return False
        if text[index + 1] not in _HEX or text[index + 2] not in _HEX:
            return False
        index += 3
    return True


def percent_decode(text: str, *, plus_as_space: bool = False) -> tuple[str, bool]:
    """Decode percent escapes. Return ``(text, well_formed)``; never raise.

    ``plus_as_space`` applies the form-encoded rule used by query strings.
    Invalid UTF-8 is replaced, so a hostile byte sequence cannot raise here.
    """
    if plus_as_space:
        text = text.replace("+", " ")
    well_formed = escapes_are_well_formed(text)
    return unquote(text, encoding="utf-8", errors="replace"), well_formed


@dataclass(frozen=True)
class Query:
    """An immutable, ordered, multi-value query map."""

    _pairs: tuple[tuple[str, str], ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        index: dict[str, list[int]] = {}
        for position, (name, _value) in enumerate(self._pairs):
            index.setdefault(name, []).append(position)
        object.__setattr__(self, "_index", {key: tuple(v) for key, v in index.items()})

    @classmethod
    def empty(cls) -> "Query":
        return cls(())

    @classmethod
    def from_pairs(
        cls,
        pairs: Iterable[tuple[str, str]],
        *,
        max_params: int = MAX_QUERY_PARAMS,
        max_bytes: int = MAX_QUERY_BYTES,
    ) -> "QueryResult":
        """Build a query map, reporting count, size and shape problems."""
        collected: list[tuple[str, str]] = []
        errors: list[APIError] = []
        size = 0
        for name, value in pairs:
            size += len(name) + len(value) + 2
            if "\x00" in name or "\x00" in value:
                errors.append(
                    error(
                        ErrorCode.INVALID_QUERY,
                        "a query name or value must not contain NUL",
                        path="query",
                    )
                )
                continue
            collected.append((name, value))
        if len(collected) > max_params:
            errors.append(
                error(
                    ErrorCode.TOO_MANY_QUERY_PARAMS,
                    f"a request may carry at most {max_params} query parameters",
                    path="query",
                )
            )
        if size > max_bytes:
            errors.append(
                error(
                    ErrorCode.QUERY_TOO_LARGE,
                    f"the query may total at most {max_bytes} bytes",
                    path="query",
                )
            )
        if errors:
            return QueryResult(query=None, errors=tuple(errors))
        return QueryResult(query=cls(tuple(collected)), errors=())

    @classmethod
    def from_string(
        cls,
        text: str,
        *,
        max_params: int = MAX_QUERY_PARAMS,
        max_bytes: int = MAX_QUERY_BYTES,
    ) -> "QueryResult":
        """Decode a raw query string (the part after ``?``), never raising."""
        if not isinstance(text, str):
            return QueryResult(
                query=None,
                errors=(
                    error(
                        ErrorCode.INVALID_QUERY,
                        "the query must be text",
                        path="query",
                    ),
                ),
            )
        if len(text) > max_bytes:
            return QueryResult(
                query=None,
                errors=(
                    error(
                        ErrorCode.QUERY_TOO_LARGE,
                        f"the query may total at most {max_bytes} bytes",
                        path="query",
                    ),
                ),
            )
        pieces = [piece for piece in text.split("&") if piece]
        if len(pieces) > max_params:
            return QueryResult(
                query=None,
                errors=(
                    error(
                        ErrorCode.TOO_MANY_QUERY_PARAMS,
                        f"a request may carry at most {max_params} "
                        "query parameters",
                        path="query",
                    ),
                ),
            )
        pairs: list[tuple[str, str]] = []
        for piece in pieces:
            raw_name, separator, raw_value = piece.partition("=")
            name, name_ok = percent_decode(raw_name, plus_as_space=True)
            value, value_ok = percent_decode(raw_value, plus_as_space=True)
            if not (name_ok and value_ok):
                return QueryResult(
                    query=None,
                    errors=(
                        error(
                            ErrorCode.INVALID_QUERY,
                            "the query contains a malformed percent escape",
                            path="query",
                        ),
                    ),
                )
            if "\x00" in name or "\x00" in value:
                return QueryResult(
                    query=None,
                    errors=(
                        error(
                            ErrorCode.INVALID_QUERY,
                            "a query name or value must not contain NUL",
                            path="query",
                        ),
                    ),
                )
            pairs.append((name, value))
            if not separator:
                pairs[-1] = (name, "")
        return cls.from_pairs(
            pairs, max_params=max_params, max_bytes=max_bytes
        )

    def get(self, name: str, default: str | None = None) -> str | None:
        positions = self._index.get(name)
        if not positions:
            return default
        return self._pairs[positions[0]][1]

    def get_all(self, name: str) -> tuple[str, ...]:
        positions = self._index.get(name, ())
        return tuple(self._pairs[position][1] for position in positions)

    def names(self) -> tuple[str, ...]:
        return tuple(name for name, _value in self._pairs)

    def items(self) -> tuple[tuple[str, str], ...]:
        return self._pairs

    def to_dict(self) -> dict[str, list[str]]:
        return {name: list(self.get_all(name)) for name in dict.fromkeys(self.names())}

    def __getitem__(self, name: str) -> str:
        value = self.get(name)
        if value is None:
            raise KeyError(name)
        return value

    def __contains__(self, name: object) -> bool:
        return isinstance(name, str) and name in self._index

    def __iter__(self) -> Iterator[str]:
        return iter(self._index)

    def __len__(self) -> int:
        return len(self._pairs)


@dataclass(frozen=True)
class QueryResult:
    """A query build either produced a map or a list of errors."""

    query: Query | None
    errors: tuple[APIError, ...]

    @property
    def ok(self) -> bool:
        return not self.errors

    @property
    def first_error(self) -> APIError | None:
        return self.errors[0] if self.errors else None
