"""One place that generates ids for conversations, tasks and approvals.

An id is a known prefix, an underscore, and a random hex token. The prefix says
what the id names, so a task id can never be mistaken for a conversation id. The
token source is injectable, so a test can make ids predictable.
"""

from __future__ import annotations

import re
import secrets
from typing import Callable

from .constants import ID_PREFIXES, ID_TOKEN_BYTES
from .errors import ValidationError

_TOKEN = re.compile(r"^[0-9a-f]{16}$")


def _default_token() -> str:
    return secrets.token_hex(ID_TOKEN_BYTES)


class Identifiers:
    """Generate ids with a prefix that names the kind of thing."""

    def __init__(self, token_factory: Callable[[], str] | None = None):
        self._token_factory = token_factory or _default_token

    def new(self, kind: str) -> str:
        """A new id for ``kind``, or a :class:`ValidationError`."""
        prefix = ID_PREFIXES.get(kind)
        if prefix is None:
            raise ValidationError("the id kind is not known")
        token = str(self._token_factory())
        if not _TOKEN.match(token):
            raise ValidationError("the id token must be 16 lower-case hex digits")
        return f"{prefix}_{token}"

    def new_conversation(self) -> str:
        return self.new("conversation")

    def new_task(self) -> str:
        return self.new("task")

    def new_approval(self) -> str:
        return self.new("approval")

    def new_event(self) -> str:
        return self.new("event")

    def new_request(self) -> str:
        return self.new("request")


def is_valid_id(value: object) -> bool:
    """True for a well-formed id of a known kind."""
    return parse_id(value) is not None


def parse_id(value: object) -> tuple[str, str] | None:
    """Split an id into its kind and token, or return ``None``."""
    if not isinstance(value, str) or len(value) > 64:
        return None
    prefix, separator, token = value.partition("_")
    if separator != "_" or not _TOKEN.match(token):
        return None
    for kind, known in ID_PREFIXES.items():
        if known == prefix:
            return kind, token
    return None


def kind_of(value: object) -> str | None:
    """The kind an id names, or ``None`` when it is not a valid id."""
    parsed = parse_id(value)
    return parsed[0] if parsed else None
