"""The rule vocabulary.

A rule is a frozen, side-effect-free object. It receives a value and a field
path, and returns the (possibly normalised) value plus a list of errors. Rules
compose: a list holds an item rule, a mapping holds per-key rules, and
``all_of`` / ``any_of`` hold other rules.

Every constructor returns a rule; none of them touch the clock, the disk or
the network. A bad pattern is refused here, when the rule is built, not later
when data arrives.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping as _TypingMapping

from .errors import ValidationError, codes
from .limits import DEFAULT_MAX_DEPTH, DEFAULT_MAX_PATTERN_SUBJECT, compile_safe_pattern
from .paths import check_relative_path, index_path, join_path

NO_DEFAULT = object()


class _Missing:
    """Sentinel for an absent key. Never exposed to callers."""

    __slots__ = ()

    def __repr__(self) -> str:  # pragma: no cover - debugging only
        return "<missing>"


MISSING = _Missing()


def _error(path: str, code: str, message: str) -> ValidationError:
    return ValidationError(path=path, code=code, message=message)


class Rule:
    """Base class. Subclasses implement ``_check``."""

    __slots__ = ()

    def check(
        self,
        value: Any,
        path: str = "",
        depth: int = 0,
        max_depth: int = DEFAULT_MAX_DEPTH,
    ) -> tuple[Any, list[ValidationError]]:
        if depth > max_depth:
            return value, [
                _error(
                    path,
                    codes.TOO_DEEP,
                    f"must not be nested deeper than {max_depth} levels",
                )
            ]
        return self._check(value, path, depth, max_depth)

    def _check(
        self,
        value: Any,
        path: str,
        depth: int,
        max_depth: int,
    ) -> tuple[Any, list[ValidationError]]:  # pragma: no cover - abstract
        raise NotImplementedError


# --------------------------------------------------------------------------
# Scalars
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class StringRule(Rule):
    min_length: int | None = None
    max_length: int | None = None
    pattern: Any = None
    charset: frozenset[str] | None = None
    allow_empty: bool = True

    def _check(self, value, path, depth, max_depth):
        if not isinstance(value, str):
            return value, [_error(path, codes.WRONG_TYPE, "must be a string")]

        if value == "" and not self.allow_empty:
            return value, [_error(path, codes.EMPTY, "must not be empty")]
        if self.min_length is not None and len(value) < self.min_length:
            return value, [
                _error(
                    path,
                    codes.TOO_SHORT,
                    f"must be at least {self.min_length} characters",
                )
            ]
        if self.max_length is not None and len(value) > self.max_length:
            return value, [
                _error(
                    path,
                    codes.TOO_LONG,
                    f"must be at most {self.max_length} characters",
                )
            ]
        if self.charset is not None:
            for char in value:
                if char not in self.charset:
                    return value, [
                        _error(
                            path,
                            codes.CHARSET,
                            "contains a character that is not allowed",
                        )
                    ]
        if self.pattern is not None:
            # A hard cap on the text handed to ``re``: the pattern is checked
            # for hostile shape, and the subject is bounded here as well.
            if len(value) > DEFAULT_MAX_PATTERN_SUBJECT:
                return value, [
                    _error(
                        path,
                        codes.TOO_LONG,
                        f"must be at most {DEFAULT_MAX_PATTERN_SUBJECT} "
                        "characters when a pattern is used",
                    )
                ]
            if self.pattern.fullmatch(value) is None:
                return value, [
                    _error(path, codes.PATTERN_MISMATCH, "has an invalid format")
                ]
        return value, []


@dataclass(frozen=True, slots=True)
class IntegerRule(Rule):
    min_value: int | None = None
    max_value: int | None = None

    def _check(self, value, path, depth, max_depth):
        if isinstance(value, bool) or not isinstance(value, int):
            return value, [_error(path, codes.WRONG_TYPE, "must be an integer")]
        if self.min_value is not None and value < self.min_value:
            return value, [
                _error(
                    path,
                    codes.TOO_SMALL,
                    f"must be at least {self.min_value}",
                )
            ]
        if self.max_value is not None and value > self.max_value:
            return value, [
                _error(path, codes.TOO_LARGE, f"must be at most {self.max_value}")
            ]
        return value, []


@dataclass(frozen=True, slots=True)
class NumberRule(Rule):
    min_value: float | None = None
    max_value: float | None = None
    finite: bool = True

    def _check(self, value, path, depth, max_depth):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return value, [_error(path, codes.WRONG_TYPE, "must be a number")]
        if self.finite and isinstance(value, float):
            if value != value or value in (float("inf"), float("-inf")):
                return value, [
                    _error(path, codes.NOT_FINITE, "must be a finite number")
                ]
        if self.min_value is not None and value < self.min_value:
            return value, [
                _error(path, codes.TOO_SMALL, f"must be at least {self.min_value}")
            ]
        if self.max_value is not None and value > self.max_value:
            return value, [
                _error(path, codes.TOO_LARGE, f"must be at most {self.max_value}")
            ]
        return value, []


@dataclass(frozen=True, slots=True)
class BooleanRule(Rule):
    def _check(self, value, path, depth, max_depth):
        if not isinstance(value, bool):
            return value, [_error(path, codes.WRONG_TYPE, "must be a boolean")]
        return value, []


# --------------------------------------------------------------------------
# Containers
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ListRule(Rule):
    item: Rule
    min_items: int | None = None
    max_items: int | None = None

    def _check(self, value, path, depth, max_depth):
        if not isinstance(value, list):
            return value, [_error(path, codes.WRONG_TYPE, "must be a list")]
        if self.min_items is not None and len(value) < self.min_items:
            return value, [
                _error(
                    path,
                    codes.TOO_FEW_ITEMS,
                    f"must have at least {self.min_items} items",
                )
            ]
        if self.max_items is not None and len(value) > self.max_items:
            return value, [
                _error(
                    path,
                    codes.TOO_MANY_ITEMS,
                    f"must have at most {self.max_items} items",
                )
            ]
        output: list[Any] = []
        errors: list[ValidationError] = []
        for position, item in enumerate(value):
            checked, item_errors = self.item.check(
                item, index_path(path, position), depth + 1, max_depth
            )
            if item_errors:
                errors.extend(item_errors)
            else:
                output.append(checked)
        if errors:
            return value, errors
        return output, []


@dataclass(frozen=True, slots=True)
class MappingRule(Rule):
    required: tuple[str, ...] = ()
    fields: _TypingMapping[str, Rule] = field(default_factory=dict)
    allow_unknown: bool = False

    def _check(self, value, path, depth, max_depth):
        if not isinstance(value, dict):
            return value, [_error(path, codes.WRONG_TYPE, "must be an object")]

        errors: list[ValidationError] = []

        for key in value:
            if not isinstance(key, str):
                errors.append(
                    _error(
                        join_path(path, key),
                        codes.INVALID_KEY,
                        "object keys must be strings",
                    )
                )
            elif not self.allow_unknown and key not in self.fields:
                errors.append(
                    _error(
                        join_path(path, key),
                        codes.UNKNOWN_KEY,
                        "is not an allowed key",
                    )
                )
        if errors:
            return value, errors

        output: dict[str, Any] = {}
        for key, rule in self.fields.items():
            child_path = join_path(path, key)
            if key in value:
                checked, child_errors = rule.check(
                    value[key], child_path, depth + 1, max_depth
                )
                if child_errors:
                    errors.extend(child_errors)
                else:
                    output[key] = checked
                continue

            if isinstance(rule, OptionalRule):
                if rule.default is not NO_DEFAULT:
                    output[key] = rule.default
                continue
            if key in self.required:
                errors.append(
                    _error(child_path, codes.MISSING, "is required")
                )

        for key in self.required:
            if key not in self.fields and key not in value:
                errors.append(
                    _error(join_path(path, key), codes.MISSING, "is required")
                )

        if errors:
            return value, errors
        return output, []


# --------------------------------------------------------------------------
# Choices and paths
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class EnumRule(Rule):
    options: tuple[Any, ...]

    def _check(self, value, path, depth, max_depth):
        for option in self.options:
            if value == option and type(value) is type(option):
                return value, []
        listed = ", ".join(str(option) for option in self.options)
        return value, [
            _error(path, codes.NOT_ALLOWED_VALUE, f"must be one of: {listed}")
        ]


@dataclass(frozen=True, slots=True)
class RelativePathRule(Rule):
    allowed_extensions: tuple[str, ...] = ()
    allow_empty: bool = False
    max_length: int = 4096

    def _check(self, value, path, depth, max_depth):
        if not isinstance(value, str):
            return value, [_error(path, codes.WRONG_TYPE, "must be a string")]
        return check_relative_path(
            value,
            path,
            allowed_extensions=self.allowed_extensions,
            allow_empty=self.allow_empty,
            max_length=self.max_length,
        )


# --------------------------------------------------------------------------
# Composition
# --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class AllOfRule(Rule):
    rules: tuple[Rule, ...]

    def _check(self, value, path, depth, max_depth):
        current = value
        for rule in self.rules:
            current, errors = rule.check(current, path, depth, max_depth)
            if errors:
                return value, errors
        return current, []


@dataclass(frozen=True, slots=True)
class AnyOfRule(Rule):
    rules: tuple[Rule, ...]

    def _check(self, value, path, depth, max_depth):
        collected: list[ValidationError] = []
        for rule in self.rules:
            checked, errors = rule.check(value, path, depth, max_depth)
            if not errors:
                return checked, []
            collected.extend(errors)
        if not collected:
            collected.append(
                _error(path, codes.NO_MATCH, "does not match any allowed rule")
            )
        return value, collected


@dataclass(frozen=True, slots=True)
class OptionalRule(Rule):
    inner: Rule
    default: Any = NO_DEFAULT

    def _check(self, value, path, depth, max_depth):
        if value is MISSING:
            if self.default is not NO_DEFAULT:
                return self.default, []
            return None, []
        return self.inner.check(value, path, depth, max_depth)


# --------------------------------------------------------------------------
# Constructors
# --------------------------------------------------------------------------


def _check_length(name: str, value: int | None) -> int | None:
    if value is None:
        return None
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ValueError(f"{name} must be a non-negative integer or None")
    return value


def string(
    *,
    min_length: int | None = None,
    max_length: int | None = None,
    pattern: str | None = None,
    charset: str | Iterable[str] | None = None,
    allow_empty: bool = True,
) -> StringRule:
    """A text rule: length bounds, a full-match pattern, and an allowed charset."""
    min_length = _check_length("min_length", min_length)
    max_length = _check_length("max_length", max_length)
    if (
        min_length is not None
        and max_length is not None
        and min_length > max_length
    ):
        raise ValueError("min_length must not be greater than max_length")
    if not allow_empty and min_length == 0:
        raise ValueError("allow_empty=False conflicts with min_length=0")
    compiled = None if pattern is None else compile_safe_pattern(pattern)
    allowed = None
    if charset is not None:
        if isinstance(charset, str):
            allowed = frozenset(charset)
        else:
            allowed = frozenset(charset)
        if not allowed:
            raise ValueError("charset must not be empty")
    return StringRule(
        min_length=min_length,
        max_length=max_length,
        pattern=compiled,
        charset=allowed,
        allow_empty=allow_empty,
    )


def integer(
    *,
    min_value: int | None = None,
    max_value: int | None = None,
) -> IntegerRule:
    """An integer rule. Booleans are refused even though ``bool`` is an ``int``."""
    for name, bound in (("min_value", min_value), ("max_value", max_value)):
        if bound is not None and (
            not isinstance(bound, int) or isinstance(bound, bool)
        ):
            raise ValueError(f"{name} must be an integer or None")
    if min_value is not None and max_value is not None and min_value > max_value:
        raise ValueError("min_value must not be greater than max_value")
    return IntegerRule(min_value=min_value, max_value=max_value)


def number(
    *,
    min_value: float | None = None,
    max_value: float | None = None,
    finite: bool = True,
) -> NumberRule:
    """A float rule. NaN and infinity are refused unless ``finite=False``."""
    for name, bound in (("min_value", min_value), ("max_value", max_value)):
        if bound is not None and (
            isinstance(bound, bool) or not isinstance(bound, (int, float))
        ):
            raise ValueError(f"{name} must be a number or None")
    if min_value is not None and max_value is not None and min_value > max_value:
        raise ValueError("min_value must not be greater than max_value")
    return NumberRule(min_value=min_value, max_value=max_value, finite=finite)


def boolean() -> BooleanRule:
    """A strict boolean rule. ``0`` and ``"true"`` are not booleans."""
    return BooleanRule()


def list_of(
    item: Rule,
    *,
    min_items: int | None = None,
    max_items: int | None = None,
) -> ListRule:
    """A list rule with one item rule and optional item-count bounds."""
    _require_rule(item, "item")
    min_items = _check_length("min_items", min_items)
    max_items = _check_length("max_items", max_items)
    if (
        min_items is not None
        and max_items is not None
        and min_items > max_items
    ):
        raise ValueError("min_items must not be greater than max_items")
    return ListRule(item=item, min_items=min_items, max_items=max_items)


def mapping(
    *,
    required: Iterable[str] = (),
    fields: _TypingMapping[str, Rule] | None = None,
    allow_unknown: bool = False,
) -> MappingRule:
    """An object rule: required keys, per-key rules, and unknown-key policy."""
    if fields is None:
        fields = {}
    if not isinstance(fields, dict):
        raise ValueError("fields must be a mapping of key to rule")
    rules: dict[str, Rule] = {}
    for key, rule in fields.items():
        if not isinstance(key, str):
            raise ValueError("field keys must be strings")
        _require_rule(rule, f"field {key!r}")
        rules[key] = rule
    required_tuple = tuple(required)
    for key in required_tuple:
        if not isinstance(key, str):
            raise ValueError("required keys must be strings")
    return MappingRule(
        required=required_tuple,
        fields=rules,
        allow_unknown=allow_unknown,
    )


def enum(options: Iterable[Any] | Any, *more: Any) -> EnumRule:
    """A closed set of allowed values. Both ``enum("a", "b")`` and
    ``enum(["a", "b"])`` work."""
    if more:
        values: tuple[Any, ...] = (options, *more)
    elif isinstance(options, (list, tuple, set, frozenset)):
        values = tuple(options)
    else:
        values = (options,)
    if not values:
        raise ValueError("enum needs at least one option")
    return EnumRule(options=values)


def relative_path(
    *,
    allowed_extensions: Iterable[str] = (),
    allow_empty: bool = False,
    max_length: int = 4096,
) -> RelativePathRule:
    """A relative path rule: no absolute paths, no ``..``, listed extensions only."""
    extensions = tuple(
        extension.lower() if extension.startswith(".") else f".{extension.lower()}"
        for extension in allowed_extensions
    )
    for extension in extensions:
        if len(extension) < 2 or "/" in extension or "\\" in extension:
            raise ValueError(f"invalid extension {extension!r}")
    max_length = _check_length("max_length", max_length)
    if max_length is None or max_length == 0:
        raise ValueError("max_length must be a positive integer")
    return RelativePathRule(
        allowed_extensions=extensions,
        allow_empty=allow_empty,
        max_length=max_length,
    )


def all_of(*rules: Rule) -> AllOfRule:
    """Every rule must accept the value."""
    if not rules:
        raise ValueError("all_of needs at least one rule")
    for rule in rules:
        _require_rule(rule, "all_of")
    return AllOfRule(rules=tuple(rules))


def any_of(*rules: Rule) -> AnyOfRule:
    """At least one rule must accept the value."""
    if not rules:
        raise ValueError("any_of needs at least one rule")
    for rule in rules:
        _require_rule(rule, "any_of")
    return AnyOfRule(rules=tuple(rules))


def optional(rule: Rule, *, default: Any = NO_DEFAULT) -> OptionalRule:
    """A key may be absent. With ``default``, the absent key gets that value."""
    _require_rule(rule, "optional")
    return OptionalRule(inner=rule, default=default)


def _require_rule(rule: object, where: str) -> None:
    if not isinstance(rule, Rule):
        raise ValueError(f"{where} must be a Rule, not {type(rule).__name__}")
