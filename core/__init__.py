"""PENGUIN CORE — the shared types every layer uses.

One place for the request context, the error shape, the result type, the clock,
the ids, the events and the layer protocols. This package imports the standard
library only: it must not import any other package in this repository, so it can
never become a second copy of the application.
"""

from .clock import Clock, FixedClock
from .constants import (
    API_VERSION,
    CORE_VERSION,
    DEFAULT_PAGE_SIZE,
    ID_PREFIXES,
    ID_TOKEN_BYTES,
    MAX_CONTEXT_METADATA,
    MAX_ERROR_DETAILS,
    MAX_EVENT_PAYLOAD_BYTES,
    MAX_GOAL_LENGTH,
    MAX_LABEL_LENGTH,
    MAX_MESSAGE_LENGTH,
    MAX_PAGE_SIZE,
    MAX_ROUTE_LENGTH,
    MAX_SUBSCRIBERS_PER_KIND,
    MAX_TITLE_LENGTH,
)
from .context import RequestContext, current_context, use_context
from .errors import (
    AccessDeniedError,
    ConflictError,
    CoreError,
    InvalidStateError,
    NotFoundError,
    RateLimitedError,
    UnavailableError,
    ValidationError,
    error_response,
)
from .events import Event, EventBus, EventKind
from .identifiers import Identifiers, is_valid_id, kind_of, parse_id
from .interfaces import ClockLike, Engine, EventSink, ModelProvider, Store
from .result import Result, failed, ok

__all__ = [
    "Clock",
    "FixedClock",
    "CORE_VERSION",
    "API_VERSION",
    "DEFAULT_PAGE_SIZE",
    "MAX_PAGE_SIZE",
    "MAX_MESSAGE_LENGTH",
    "MAX_TITLE_LENGTH",
    "MAX_GOAL_LENGTH",
    "MAX_ROUTE_LENGTH",
    "MAX_LABEL_LENGTH",
    "MAX_ERROR_DETAILS",
    "MAX_CONTEXT_METADATA",
    "MAX_EVENT_PAYLOAD_BYTES",
    "MAX_SUBSCRIBERS_PER_KIND",
    "ID_PREFIXES",
    "ID_TOKEN_BYTES",
    "RequestContext",
    "current_context",
    "use_context",
    "CoreError",
    "ValidationError",
    "NotFoundError",
    "ConflictError",
    "InvalidStateError",
    "AccessDeniedError",
    "RateLimitedError",
    "UnavailableError",
    "error_response",
    "Event",
    "EventBus",
    "EventKind",
    "Identifiers",
    "is_valid_id",
    "kind_of",
    "parse_id",
    "ClockLike",
    "Engine",
    "EventSink",
    "ModelProvider",
    "Store",
    "Result",
    "ok",
    "failed",
]
