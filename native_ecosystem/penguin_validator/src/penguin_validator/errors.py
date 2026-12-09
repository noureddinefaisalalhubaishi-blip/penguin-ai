"""The error shape and the result of a validation.

A refusal is data, not an exception: expected invalid input produces a
:class:`ValidationError` with a field path, a stable machine code and a short
human message. Messages name the field and the rule. They never repeat the
offending value (see ``docs/SECURITY.md``).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable


class codes:
    """Stable machine codes. Callers may match on these strings."""

    WRONG_TYPE = "wrong_type"
    TOO_SHORT = "too_short"
    TOO_LONG = "too_long"
    PATTERN_MISMATCH = "pattern_mismatch"
    CHARSET = "charset"
    EMPTY = "empty"
    TOO_SMALL = "too_small"
    TOO_LARGE = "too_large"
    NOT_FINITE = "not_finite"
    TOO_FEW_ITEMS = "too_few_items"
    TOO_MANY_ITEMS = "too_many_items"
    MISSING = "missing"
    UNKNOWN_KEY = "unknown_key"
    INVALID_KEY = "invalid_key"
    NOT_ALLOWED_VALUE = "not_allowed_value"
    ABSOLUTE_PATH = "absolute_path"
    PARENT_REFERENCE = "parent_reference"
    INVALID_SEGMENT = "invalid_segment"
    INVALID_CHARACTER = "invalid_character"
    NOT_ALLOWED_EXTENSION = "not_allowed_extension"
    TOO_DEEP = "too_deep"
    PAYLOAD_TOO_LARGE = "payload_too_large"
    INVALID_JSON = "invalid_json"
    NO_MATCH = "no_match"
    INVALID_RULE = "invalid_rule"


@dataclass(frozen=True, slots=True)
class ValidationError:
    """One reason why a value was refused."""

    path: str
    code: str
    message: str

    def __str__(self) -> str:
        where = self.path or "<value>"
        return f"{where}: {self.message} [{self.code}]"

    def to_dict(self) -> dict[str, str]:
        return {"path": self.path, "code": self.code, "message": self.message}


@dataclass(frozen=True, slots=True)
class ValidationResult:
    """The outcome of a validation: a value when it passed, errors when not."""

    value: Any = None
    errors: tuple[ValidationError, ...] = field(default=())

    @property
    def ok(self) -> bool:
        return not self.errors

    @property
    def first_error(self) -> ValidationError | None:
        return self.errors[0] if self.errors else None

    @property
    def error_paths(self) -> tuple[str, ...]:
        return tuple(error.path for error in self.errors)

    def __bool__(self) -> bool:
        return self.ok

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "value": self.value,
            "errors": [error.to_dict() for error in self.errors],
        }


def make_result(value: Any, errors: Iterable[ValidationError]) -> ValidationResult:
    """Build a result. The value is kept only when there is no error."""
    collected = tuple(errors)
    return ValidationResult(value=None if collected else value, errors=collected)
