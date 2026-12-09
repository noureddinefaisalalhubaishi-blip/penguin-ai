"""The bounds this layer works inside.

Every value is a hard cap, not a hint. A caller may lower one; raising one is a
deliberate change to this file, so the limit is visible in review.
"""

MAX_BODY_BYTES = 1024 * 1024
MAX_REQUEST_BODY_BYTES = 1024 * 1024
MAX_HEADER_COUNT = 100
MAX_HEADER_BYTES = 64 * 1024
MAX_URL_BYTES = 2048
MAX_REDIRECTS = 5
MAX_REDIRECTS_LIMIT = 10
MAX_TIMEOUT = 300.0

DEFAULT_CONNECT_TIMEOUT = 5.0
DEFAULT_READ_TIMEOUT = 10.0
DEFAULT_TOTAL_TIMEOUT = 30.0

READ_CHUNK = 64 * 1024

REDIRECT_STATUSES = (301, 302, 303, 307, 308)
