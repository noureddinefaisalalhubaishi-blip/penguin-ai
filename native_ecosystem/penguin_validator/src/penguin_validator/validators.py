"""The entry points: ``Validator`` and ``validate``.

A validator pairs one rule with two hard caps: a size cap measured before the
value is inspected, and a nesting cap enforced while the rule walks it. Both
caps produce normal errors, never exceptions.
"""

from __future__ import annotations

import json
from typing import Any

from .errors import ValidationError, ValidationResult, codes, make_result
from .limits import DEFAULT_MAX_BYTES, DEFAULT_MAX_DEPTH, exceeds_size
from .rules import MISSING, Rule


class Validator:
    """A rule plus its limits. Reusable and free of state between calls."""

    __slots__ = ("rule", "max_bytes", "max_depth")

    def __init__(
        self,
        rule: Rule,
        *,
        max_bytes: int = DEFAULT_MAX_BYTES,
        max_depth: int = DEFAULT_MAX_DEPTH,
    ) -> None:
        if not isinstance(rule, Rule):
            raise ValueError(f"rule must be a Rule, not {type(rule).__name__}")
        if (
            isinstance(max_bytes, bool)
            or not isinstance(max_bytes, int)
            or max_bytes < 1
        ):
            raise ValueError("max_bytes must be a positive integer")
        if (
            isinstance(max_depth, bool)
            or not isinstance(max_depth, int)
            or max_depth < 0
        ):
            raise ValueError("max_depth must be a non-negative integer")
        self.rule = rule
        self.max_bytes = max_bytes
        self.max_depth = max_depth

    def validate(self, value: Any = MISSING) -> ValidationResult:
        """Check one value. Return a result; never raise for bad input."""
        if exceeds_size(value, self.max_bytes):
            return make_result(
                value,
                (
                    ValidationError(
                        path="",
                        code=codes.PAYLOAD_TOO_LARGE,
                        message=f"payload must be at most {self.max_bytes} units",
                    ),
                ),
            )
        checked, errors = self.rule.check(value, "", 0, self.max_depth)
        return make_result(checked, errors)

    def validate_json(self, text: str | bytes | bytearray) -> ValidationResult:
        """Check JSON text: cap the size first, parse second, validate third."""
        if not isinstance(text, (str, bytes, bytearray)):
            return make_result(
                text,
                (
                    ValidationError(
                        path="",
                        code=codes.WRONG_TYPE,
                        message="must be JSON text as str or bytes",
                    ),
                ),
            )
        if len(text) > self.max_bytes:
            return make_result(
                text,
                (
                    ValidationError(
                        path="",
                        code=codes.PAYLOAD_TOO_LARGE,
                        message=f"payload must be at most {self.max_bytes} units",
                    ),
                ),
            )
        try:
            data = json.loads(text)
        except (ValueError, RecursionError):
            return make_result(
                text,
                (
                    ValidationError(
                        path="",
                        code=codes.INVALID_JSON,
                        message="is not valid JSON",
                    ),
                ),
            )
        return self.validate(data)

    def __call__(self, value: Any = MISSING) -> ValidationResult:
        return self.validate(value)


def validate(
    rule: Rule | Validator,
    value: Any = MISSING,
    *,
    max_bytes: int = DEFAULT_MAX_BYTES,
    max_depth: int = DEFAULT_MAX_DEPTH,
) -> ValidationResult:
    """Check ``value`` against ``rule`` and return a :class:`ValidationResult`."""
    if isinstance(rule, Validator):
        return rule.validate(value)
    return Validator(rule, max_bytes=max_bytes, max_depth=max_depth).validate(value)
