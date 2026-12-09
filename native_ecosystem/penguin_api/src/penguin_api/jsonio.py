"""JSON in and out, built on ``json`` alone.

Output is deterministic: keys are sorted, separators are fixed, and non-finite
numbers are refused, so the same value always produces the same bytes. Input is
bounded before the parser sees it; a malformed document becomes an
:class:`APIError`, not an exception.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from .errors import APIError, ErrorCode, error

MAX_JSON_BYTES = 1024 * 1024
MAX_JSON_DEPTH = 64


def json_dumps(value: Any) -> str:
    """Serialise a value deterministically.

    Raises ``TypeError`` for a value ``json`` cannot encode and ``ValueError``
    for a non-finite number. These are programmer errors in a response body,
    not hostile input, so they are not converted to an API error.
    """
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def json_bytes(value: Any) -> bytes:
    """Serialise a value to UTF-8 bytes, deterministically."""
    return json_dumps(value).encode("utf-8")


def json_loads(
    data: str | bytes | bytearray,
    *,
    max_bytes: int = MAX_JSON_BYTES,
    max_depth: int = MAX_JSON_DEPTH,
) -> "JsonResult":
    """Parse JSON with a size cap in front of the parser, never raising."""
    if not isinstance(data, (str, bytes, bytearray)):
        return JsonResult(
            value=None,
            error=error(ErrorCode.INVALID_JSON, "the body must be text", path="body"),
        )
    if len(data) > max_bytes:
        return JsonResult(
            value=None,
            error=error(
                ErrorCode.PAYLOAD_TOO_LARGE,
                f"the JSON body may be at most {max_bytes} bytes",
                path="body",
            ),
        )
    try:
        text = data.decode("utf-8") if isinstance(data, (bytes, bytearray)) else data
    except UnicodeDecodeError:
        return JsonResult(
            value=None,
            error=error(
                ErrorCode.INVALID_JSON,
                "the body is not valid UTF-8",
                path="body",
            ),
        )
    try:
        value = json.loads(text, parse_constant=_refuse_constant)
    except (ValueError, RecursionError):
        return JsonResult(
            value=None,
            error=error(ErrorCode.INVALID_JSON, "the body is not valid JSON", path="body"),
        )
    if _too_deep(value, max_depth):
        return JsonResult(
            value=None,
            error=error(
                ErrorCode.INVALID_JSON,
                f"the body is nested deeper than {max_depth} levels",
                path="body",
            ),
        )
    return JsonResult(value=value, error=None)


def _refuse_constant(name: str) -> Any:
    raise ValueError(f"non-finite number {name} is not JSON")


def _too_deep(value: Any, limit: int) -> bool:
    stack: list[tuple[Any, int]] = [(value, 1)]
    seen = 0
    while stack:
        item, depth = stack.pop()
        seen += 1
        if seen > 1_000_000:
            return True
        if depth > limit:
            return True
        if isinstance(item, dict):
            stack.extend((child, depth + 1) for child in item.values())
        elif isinstance(item, list):
            stack.extend((child, depth + 1) for child in item)
    return False


@dataclass(frozen=True)
class JsonResult:
    """A JSON parse either produced a value or one error."""

    value: Any
    error: APIError | None

    @property
    def ok(self) -> bool:
        return self.error is None
