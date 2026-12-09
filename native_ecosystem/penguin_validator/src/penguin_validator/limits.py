"""Hard limits and the checks that enforce them.

Everything here is defence against hostile input: a size cap measured before a
value is inspected, a nesting cap that stops recursion early, and a pattern
check that refuses catastrophic backtracking shapes before ``re`` sees them.
"""

from __future__ import annotations

import re

MAX_PATTERN_LENGTH = 512
MAX_MEASURE_DEPTH = 100
DEFAULT_MAX_PATTERN_SUBJECT = 8192
DEFAULT_MAX_BYTES = 64 * 1024
DEFAULT_MAX_DEPTH = 32
_BACKREFERENCE = re.compile(r"\\[1-9]|\(\?P=")
_NAMED_BACKREFERENCE = "(?P="


def exceeds_size(value: object, limit: int) -> bool:
    """Return True when a value is larger than ``limit`` logical units.

    The walk is iterative, so a deeply nested payload cannot exhaust the Python
    stack, and it stops as soon as the limit is crossed. The unit is one per
    character of text and one per scalar or container entry; it is a cap, not a
    byte count of some encoding.
    """
    if limit < 0:
        return True
    size = 0
    stack: list[tuple[object, int]] = [(value, 0)]
    while stack:
        item, depth = stack.pop()
        if depth > MAX_MEASURE_DEPTH:
            return True
        size += 1
        if size > limit:
            return True
        if isinstance(item, str):
            size += len(item)
        elif isinstance(item, (bytes, bytearray)):
            size += len(item)
        elif isinstance(item, dict):
            size += len(item) * 2
            for key, child in item.items():
                stack.append((key, depth + 1))
                stack.append((child, depth + 1))
        elif isinstance(item, (list, tuple)):
            size += len(item)
            for child in item:
                stack.append((child, depth + 1))
        if size > limit:
            return True
    return False


def compile_safe_pattern(pattern: str) -> re.Pattern[str]:
    """Compile a regular expression, or refuse it.

    Refused shapes: overly long patterns, backreferences, and a quantified
    group whose body already contains a quantifier (``(a+)+b``), because that
    shape can backtrack exponentially. A refused pattern raises ``ValueError``
    when the rule is built, not when input arrives.
    """
    if not isinstance(pattern, str):
        raise ValueError("pattern must be a string")
    if len(pattern) > MAX_PATTERN_LENGTH:
        raise ValueError(
            f"pattern must be at most {MAX_PATTERN_LENGTH} characters"
        )
    if _BACKREFERENCE.search(pattern) or _NAMED_BACKREFERENCE in pattern:
        raise ValueError("pattern must not contain backreferences")
    if has_nested_quantifier(pattern):
        raise ValueError(
            "pattern must not put an unbounded quantifier on a group that "
            "already contains a quantifier"
        )
    try:
        return re.compile(pattern)
    except re.error as exc:  # pragma: no cover - message text varies by Python
        raise ValueError(f"pattern is not a valid regular expression: {exc}") from None


def has_nested_quantifier(pattern: str) -> bool:
    """Detect a group that repeats, where the group body also repeats."""
    stack: list[list[bool]] = [[False]]
    index = 0
    length = len(pattern)
    while index < length:
        char = pattern[index]
        if char == "\\":
            index += 2
            continue
        if char == "[":
            index = _skip_char_class(pattern, index)
            continue
        if char == "(":
            # Comments and inline flags hold no repetition we must track.
            stack.append([False])
            index += 1
            continue
        if char == ")":
            closed = stack.pop() if len(stack) > 1 else [False]
            repeated = _unbounded_quantifier_at(pattern, index + 1)
            if repeated and closed[0]:
                return True
            if closed[0] and stack:
                stack[-1][0] = True
            index += 1
            continue
        if char in "*+":
            stack[-1][0] = True
            index += 1
            continue
        if char == "{":
            if _unbounded_quantifier_at(pattern, index):
                stack[-1][0] = True
            index += 1
            continue
        index += 1
    return False


def _unbounded_quantifier_at(pattern: str, index: int) -> bool:
    if index >= len(pattern):
        return False
    if pattern[index] in "*+":
        return True
    if pattern[index] != "{":
        return False
    close = pattern.find("}", index + 1)
    if close == -1:
        return False
    body = pattern[index + 1 : close]
    return body.endswith(",") and body[:-1].isdigit()


def _skip_char_class(pattern: str, index: int) -> int:
    index += 1
    while index < len(pattern):
        char = pattern[index]
        if char == "\\":
            index += 2
            continue
        if char == "]":
            return index + 1
        index += 1
    return index
