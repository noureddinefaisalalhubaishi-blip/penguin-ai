"""PENGUIN API — the native request/response vocabulary for PENGUIN AI.

This package owns the shapes a caller sends, the shapes that come back, and the
rules for both. It is deterministic and free of I/O: no sockets, no storage, no
model calls, and no dependency on FastAPI, Uvicorn, Pydantic or any other tool
in this ecosystem. Validation is injected as a callable, never imported.
"""

from .errors import APIError, ErrorCode, default_status, error, is_api_error
from .headers import (
    MAX_HEADER_BYTES,
    MAX_HEADER_COUNT,
    Headers,
    HeadersResult,
    is_valid_name,
    is_valid_value,
)
from .jsonio import MAX_JSON_BYTES, JsonResult, json_bytes, json_dumps, json_loads
from .method import SAFE_METHODS, Method
from .query import (
    MAX_QUERY_BYTES,
    MAX_QUERY_PARAMS,
    Query,
    QueryResult,
    escapes_are_well_formed,
    percent_decode,
)
from .request import (
    DEFAULT_REQUEST_LIMITS,
    JSON_MEDIA_TYPE,
    MAX_BODY_BYTES,
    MAX_PATH_BYTES,
    Request,
    RequestLimits,
    RequestResult,
)
from .response import MAX_RESPONSE_BODY, Response
from .routing import Route, RouteMatch, Router, routes_for
from .status import (
    Status,
    is_client_error,
    is_error,
    is_informational,
    is_redirect,
    is_server_error,
    is_success,
    meaning,
    phrase,
)

__version__ = "0.1.0"

__all__ = [
    "APIError",
    "ErrorCode",
    "error",
    "default_status",
    "is_api_error",
    "Method",
    "SAFE_METHODS",
    "Status",
    "phrase",
    "meaning",
    "is_success",
    "is_error",
    "is_client_error",
    "is_server_error",
    "is_redirect",
    "is_informational",
    "Headers",
    "HeadersResult",
    "is_valid_name",
    "is_valid_value",
    "MAX_HEADER_COUNT",
    "MAX_HEADER_BYTES",
    "Query",
    "QueryResult",
    "percent_decode",
    "escapes_are_well_formed",
    "MAX_QUERY_PARAMS",
    "MAX_QUERY_BYTES",
    "Request",
    "RequestResult",
    "RequestLimits",
    "DEFAULT_REQUEST_LIMITS",
    "MAX_BODY_BYTES",
    "MAX_PATH_BYTES",
    "JSON_MEDIA_TYPE",
    "Response",
    "MAX_RESPONSE_BODY",
    "Route",
    "Router",
    "RouteMatch",
    "routes_for",
    "json_dumps",
    "json_bytes",
    "json_loads",
    "JsonResult",
    "MAX_JSON_BYTES",
]
