"""Field paths and safe relative file paths.

Two jobs, both free of I/O:

- build the dotted/indexed path that an error carries (``user.tags[2]``);
- decide whether a relative path is acceptable, before anything opens it.

A relative path must stay inside the tree it names. Absolute paths, parent
references (``..``), NUL bytes, backslashes and unlisted extensions are refused.
The check is textual and deterministic: it never touches the filesystem, so it
cannot resolve a symlink and it does not claim to.
"""

from __future__ import annotations

import re

from .errors import ValidationError, codes

MAX_PATH_LENGTH = 4096
MAX_PATH_DEPTH = 64

_DRIVE = re.compile(r"^[A-Za-z]:")


def join_path(base: str, key: object) -> str:
    """Append a mapping key to a path: ``("user", "email") -> "user.email"``."""
    text = str(key)
    if not base:
        return text
    return f"{base}.{text}"


def index_path(base: str, index: int) -> str:
    """Append a list index to a path: ``("tags", 2) -> "tags[2]"``."""
    return f"{base}[{index}]" if base else f"[{index}]"


def check_relative_path(
    value: str,
    path: str,
    *,
    allowed_extensions: tuple[str, ...] = (),
    allow_empty: bool = False,
    max_length: int = MAX_PATH_LENGTH,
) -> tuple[str, list[ValidationError]]:
    """Check a path string. Return the unchanged text, or the reasons to refuse."""
    from .rules import _error  # local import keeps the module graph acyclic

    errors: list[ValidationError] = []

    if not allow_empty and value == "":
        return value, [_error(path, codes.EMPTY, "must not be empty")]

    if len(value) > max_length:
        return value, [
            _error(
                path,
                codes.TOO_LONG,
                f"must be at most {max_length} characters",
            )
        ]

    if "\x00" in value:
        return value, [
            _error(path, codes.INVALID_CHARACTER, "must not contain NUL bytes")
        ]

    if "\\" in value:
        return value, [
            _error(
                path,
                codes.INVALID_CHARACTER,
                "must use '/' as the separator and must not contain backslashes",
            )
        ]

    if value.startswith("/") or _DRIVE.match(value):
        return value, [
            _error(path, codes.ABSOLUTE_PATH, "must be a relative path")
        ]

    segments = value.split("/")
    if len(segments) > MAX_PATH_DEPTH:
        return value, [
            _error(
                path,
                codes.TOO_DEEP,
                f"must have at most {MAX_PATH_DEPTH} segments",
            )
        ]

    for segment in segments:
        if segment == "":
            return value, [
                _error(path, codes.INVALID_SEGMENT, "must not have empty segments")
            ]
        if segment == "..":
            return value, [
                _error(
                    path,
                    codes.PARENT_REFERENCE,
                    "must not contain '..' segments",
                )
            ]
        if segment == ".":
            return value, [
                _error(path, codes.INVALID_SEGMENT, "must not contain '.' segments")
            ]

    if allowed_extensions:
        suffix = _extension(segments[-1])
        if suffix is None or suffix not in allowed_extensions:
            allowed = ", ".join(sorted(allowed_extensions))
            return value, [
                _error(
                    path,
                    codes.NOT_ALLOWED_EXTENSION,
                    f"must have one of these extensions: {allowed}",
                )
            ]

    return value, errors


def _extension(name: str) -> str | None:
    dot = name.rfind(".")
    if dot <= 0 or dot == len(name) - 1:
        return None
    return name[dot:].lower()
