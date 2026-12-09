"""The request context: which request, which route, which tool call.

One immutable value travels with a request. Each step that learns something new
returns a new context instead of mutating a shared one, so two concurrent
requests can never see each other's ids. A context variable holds the current
one for code that cannot be given it as an argument.
"""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from types import MappingProxyType
from typing import Iterator, Mapping

from .constants import MAX_CONTEXT_METADATA, MAX_LABEL_LENGTH, MAX_ROUTE_LENGTH
from .errors import ValidationError
from .identifiers import is_valid_id


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class RequestContext:
    """What one request is, and what it belongs to."""

    request_id: str
    route: str = ""
    conversation_id: str | None = None
    task_id: str | None = None
    tool_call_id: str | None = None
    started_at: datetime = field(default_factory=_now)
    metadata: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not is_valid_id(self.request_id):
            raise ValidationError("the request id is not valid")
        if not isinstance(self.route, str) or len(self.route) > MAX_ROUTE_LENGTH:
            raise ValidationError("the route must be short text")
        for name in ("conversation_id", "task_id", "tool_call_id"):
            value = getattr(self, name)
            if value is not None and not is_valid_id(value):
                raise ValidationError(f"the {name} is not valid")
        if self.started_at.tzinfo is None:
            raise ValidationError("started_at must be timezone-aware")
        if not isinstance(self.metadata, Mapping):
            raise ValidationError("metadata must be a mapping")
        if len(self.metadata) > MAX_CONTEXT_METADATA:
            raise ValidationError(
                f"metadata may hold at most {MAX_CONTEXT_METADATA} entries"
            )
        cleaned: dict[str, str] = {}
        for key, value in self.metadata.items():
            text_key = str(key)
            text_value = str(value)
            if not text_key or len(text_key) > MAX_LABEL_LENGTH:
                raise ValidationError("a metadata key must be short text")
            if len(text_value) > MAX_LABEL_LENGTH:
                raise ValidationError("a metadata value must be short text")
            cleaned[text_key] = text_value
        object.__setattr__(self, "metadata", MappingProxyType(cleaned))

    # ------------------------------------------------------------ new values

    def with_route(self, route: str) -> "RequestContext":
        return replace(self, route=route)

    def with_conversation(self, conversation_id: str) -> "RequestContext":
        return replace(self, conversation_id=conversation_id)

    def with_task(self, task_id: str) -> "RequestContext":
        return replace(self, task_id=task_id)

    def with_tool_call(self, tool_call_id: str) -> "RequestContext":
        return replace(self, tool_call_id=tool_call_id)

    def with_metadata(self, **values: str) -> "RequestContext":
        merged = dict(self.metadata)
        merged.update({key: str(value) for key, value in values.items()})
        return replace(self, metadata=merged)

    def to_dict(self) -> dict[str, object]:
        return {
            "request_id": self.request_id,
            "route": self.route,
            "conversation_id": self.conversation_id,
            "task_id": self.task_id,
            "tool_call_id": self.tool_call_id,
            "started_at": self.started_at.isoformat(timespec="seconds"),
            "metadata": dict(self.metadata),
        }


_current: ContextVar[RequestContext | None] = ContextVar(
    "penguin_request_context", default=None
)


def current_context() -> RequestContext | None:
    """The context of the request this code runs inside, if any."""
    return _current.get()


@contextmanager
def use_context(context: RequestContext) -> Iterator[RequestContext]:
    """Make ``context`` current for the block, then restore the previous one."""
    if not isinstance(context, RequestContext):
        raise TypeError("context must be a RequestContext")
    token = _current.set(context)
    try:
        yield context
    finally:
        _current.reset(token)
