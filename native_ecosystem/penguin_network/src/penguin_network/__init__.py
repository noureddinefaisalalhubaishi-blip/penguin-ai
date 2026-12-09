"""PENGUIN NETWORK — the native HTTP communication layer.

It speaks HTTP on PENGUIN's own terms: build a request, check the destination,
send it, read a bounded response, and refuse what must never be fetched. It does
not decide what a response means and it does not validate a body.

Standard library only. The destination policy runs before any socket exists, and
the environment's proxy variables are never read.
"""

from .client import Client, ClientConfig, USER_AGENT
from .errors import ErrorCode, NetworkError, Stage, is_network_error
from .headers import Headers, HeadersResult, is_valid_name, is_valid_value
from .limits import (
    DEFAULT_CONNECT_TIMEOUT,
    DEFAULT_READ_TIMEOUT,
    DEFAULT_TOTAL_TIMEOUT,
    MAX_BODY_BYTES,
    MAX_HEADER_BYTES,
    MAX_HEADER_COUNT,
    MAX_REDIRECTS,
    MAX_REDIRECTS_LIMIT,
    MAX_REQUEST_BODY_BYTES,
    MAX_TIMEOUT,
    MAX_URL_BYTES,
    REDIRECT_STATUSES,
)
from .policy import (
    ALLOWED_SCHEMES,
    METADATA_ADDRESSES,
    DestinationPolicy,
    PolicyResult,
    classify_address,
    default_resolver,
)
from .request import ParsedURL, Request, RequestResult, parse_url
from .response import Response, parse_status_line

__version__ = "0.1.0"

__all__ = [
    "Client",
    "ClientConfig",
    "USER_AGENT",
    "DestinationPolicy",
    "PolicyResult",
    "classify_address",
    "default_resolver",
    "METADATA_ADDRESSES",
    "ALLOWED_SCHEMES",
    "Request",
    "RequestResult",
    "ParsedURL",
    "parse_url",
    "Response",
    "parse_status_line",
    "Headers",
    "HeadersResult",
    "is_valid_name",
    "is_valid_value",
    "NetworkError",
    "ErrorCode",
    "Stage",
    "is_network_error",
    "MAX_BODY_BYTES",
    "MAX_REQUEST_BODY_BYTES",
    "MAX_HEADER_COUNT",
    "MAX_HEADER_BYTES",
    "MAX_URL_BYTES",
    "MAX_REDIRECTS",
    "MAX_REDIRECTS_LIMIT",
    "MAX_TIMEOUT",
    "DEFAULT_CONNECT_TIMEOUT",
    "DEFAULT_READ_TIMEOUT",
    "DEFAULT_TOTAL_TIMEOUT",
    "REDIRECT_STATUSES",
]
