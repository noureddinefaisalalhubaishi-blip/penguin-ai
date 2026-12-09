"""Internal events: plan, tool, token, validation.

An event is data: a kind, a name, a small payload and the time it happened. The
bus delivers an event to the handlers subscribed to its kind, in subscription
order, and turns a handler failure into a result instead of an exception, so one
bad listener cannot break the request that published the event.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from types import MappingProxyType
from typing import Callable, Mapping

from .clock import Clock
from .constants import (
    MAX_EVENT_PAYLOAD_BYTES,
    MAX_LABEL_LENGTH,
    MAX_SUBSCRIBERS_PER_KIND,
)
from .errors import CoreError, ValidationError
from .result import Result


class EventKind(str, Enum):
    """The four kinds of internal event."""

    PLAN = "plan"
    TOOL = "tool"
    TOKEN = "token"
    VALIDATION = "validation"


@dataclass(frozen=True)
class Event:
    """One thing that happened, as data."""

    kind: EventKind
    name: str
    payload: Mapping[str, object] = field(default_factory=dict)
    at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    request_id: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.kind, EventKind):
            raise ValidationError("the event kind is not known")
        if not isinstance(self.name, str) or not self.name:
            raise ValidationError("the event name must be text")
        if len(self.name) > MAX_LABEL_LENGTH:
            raise ValidationError("the event name is too long")
        if not isinstance(self.payload, Mapping):
            raise ValidationError("the event payload must be a mapping")
        if self.at.tzinfo is None:
            raise ValidationError("the event time must be timezone-aware")
        try:
            encoded = json.dumps(dict(self.payload), sort_keys=True)
        except (TypeError, ValueError):
            raise ValidationError("the event payload cannot be encoded") from None
        if len(encoded.encode("utf-8")) > MAX_EVENT_PAYLOAD_BYTES:
            raise ValidationError(
                f"the event payload may be at most {MAX_EVENT_PAYLOAD_BYTES} bytes"
            )
        object.__setattr__(self, "payload", MappingProxyType(dict(self.payload)))

    def to_dict(self) -> dict[str, object]:
        return {
            "kind": self.kind.value,
            "name": self.name,
            "payload": dict(self.payload),
            "at": self.at.isoformat(timespec="seconds"),
            "request_id": self.request_id,
        }


Handler = Callable[[Event], object]


class EventBus:
    """A small synchronous bus with a bounded number of subscribers."""

    def __init__(self, clock: Clock | None = None):
        self._clock = clock or Clock()
        self._handlers: dict[EventKind, list[tuple[int, Handler]]] = {
            kind: [] for kind in EventKind
        }
        self._next_token = 1

    def subscribe(self, kind: EventKind, handler: Handler) -> int:
        """Add a handler and return the token that removes it again."""
        if not isinstance(kind, EventKind):
            raise ValidationError("the event kind is not known")
        if not callable(handler):
            raise TypeError("handler must be callable")
        if len(self._handlers[kind]) >= MAX_SUBSCRIBERS_PER_KIND:
            raise ValidationError(
                f"at most {MAX_SUBSCRIBERS_PER_KIND} handlers may subscribe to one kind"
            )
        token = self._next_token
        self._next_token += 1
        self._handlers[kind].append((token, handler))
        return token

    def unsubscribe(self, token: int) -> bool:
        """Remove a handler by token. True when one was removed."""
        for kind, entries in self._handlers.items():
            for index, (candidate, _) in enumerate(entries):
                if candidate == token:
                    entries.pop(index)
                    return True
        return False

    def subscribers(self, kind: EventKind) -> int:
        return len(self._handlers[kind])

    def publish(self, event: Event) -> tuple[Result[object], ...]:
        """Deliver an event. One result per handler, in subscription order."""
        if not isinstance(event, Event):
            raise TypeError("event must be an Event")
        results: list[Result[object]] = []
        for _, handler in list(self._handlers[event.kind]):
            try:
                results.append(Result.success(handler(event)))
            except CoreError as failure:
                results.append(Result.failure(failure))
            except Exception:  # noqa: BLE001 - a listener must not break the caller
                results.append(
                    Result.failure(
                        CoreError("an event handler failed", details={"name": event.name})
                    )
                )
        return tuple(results)

    def now(self) -> datetime:
        return self._clock.now()
