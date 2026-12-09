"""Global constants: versions and limits.

One place for the numbers the layers share. A limit here is a hard cap, not a
hint; a caller may lower one, and raising one is a deliberate change to this
file so it shows up in review.
"""

from __future__ import annotations

from types import MappingProxyType

CORE_VERSION = "0.1.0"
API_VERSION = "v1"

DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 500

MAX_MESSAGE_LENGTH = 32000
MAX_TITLE_LENGTH = 200
MAX_GOAL_LENGTH = 4000
MAX_ROUTE_LENGTH = 200
MAX_LABEL_LENGTH = 200
MAX_ERROR_DETAILS = 8
MAX_CONTEXT_METADATA = 16
MAX_EVENT_PAYLOAD_BYTES = 8192
MAX_SUBSCRIBERS_PER_KIND = 32

ID_TOKEN_BYTES = 8
ID_PREFIXES = MappingProxyType(
    {
        "conversation": "conv",
        "task": "task",
        "approval": "appr",
        "event": "evt",
        "request": "req",
    }
)
