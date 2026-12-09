"""Routing: method plus path pattern, matched deterministically.

A route table is built once. ``add`` refuses duplicate and ambiguous patterns
while the table is built; ``match`` answers with a match, a structured
"not found", or a structured "method not allowed". Nothing here raises for
caller input, and nothing here touches the filesystem.

Validation is injected, never imported: a route may declare what it expects and
hold a callable. If the callable is missing, the router says so with an error;
it does not accept the body quietly.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Callable, Iterable, Mapping

from .errors import APIError, ErrorCode, error
from .jsonio import json_loads
from .method import Method
from .request import Request
from .response import Response

MAX_ROUTE_SEGMENTS = 16
MAX_VALIDATION_ERRORS = 32
MAX_MESSAGE_LENGTH = 300

_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
_LITERAL = re.compile(r"^[A-Za-z0-9._~!$&'()*+,;=:@%-]+$")

Handler = Callable[[Request, Mapping[str, str], Any], Response]
Validator = Callable[[Any], Any]


@dataclass(frozen=True, slots=True)
class _Segment:
    literal: str | None = None
    name: str | None = None

    @property
    def is_parameter(self) -> bool:
        return self.name is not None

    def accepts(self, text: str) -> bool:
        return self.literal is None or self.literal == text


@dataclass(frozen=True)
class Route:
    """One method plus one path pattern, with injected behaviour."""

    method: Method
    pattern: str
    name: str = ""
    validator: Validator | None = None
    handler: Handler | None = None
    expects: str | None = None

    def __post_init__(self) -> None:
        method = Method.parse(self.method)
        if method is None:
            raise ValueError("route method must be a known HTTP method")
        segments = _parse_pattern(self.pattern)
        if not self.name:
            object.__setattr__(self, "name", f"{method.value} {self.pattern}")
        object.__setattr__(self, "method", method)
        object.__setattr__(self, "_segments", segments)

    @property
    def segments(self) -> tuple[_Segment, ...]:
        return self._segments

    @property
    def parameters(self) -> tuple[str, ...]:
        return tuple(segment.name for segment in self.segments if segment.name)

    @property
    def declares_body(self) -> bool:
        return self.expects is not None or self.validator is not None

    def __str__(self) -> str:
        return f"{self.method.value} {self.pattern}"


@dataclass(frozen=True)
class RouteMatch:
    """A matched route plus the named segments it captured."""

    route: Route
    params: Mapping[str, str]

    def get(self, name: str, default: str | None = None) -> str | None:
        return self.params.get(name, default)


@dataclass(frozen=True)
class Router:
    """A route table with build-time checks and a bounded match."""

    _routes: tuple[Route, ...] = ()

    def __post_init__(self) -> None:
        for route in self._routes:
            if not isinstance(route, Route):
                raise ValueError("a router holds Route values only")

    @classmethod
    def empty(cls) -> "Router":
        return cls(())

    @property
    def routes(self) -> tuple[Route, ...]:
        return self._routes

    def add(self, route: Route) -> Route:
        """Add a route, refusing a duplicate or ambiguous pattern."""
        if not isinstance(route, Route):
            raise ValueError("a router holds Route values only")
        for existing in self._routes:
            if existing.method is not route.method:
                continue
            if _ambiguous(existing, route):
                raise ValueError(
                    f"route {route!s} is ambiguous with {existing!s}"
                )
        object.__setattr__(self, "_routes", self._routes + (route,))
        return route

    def match(self, method: "str | Method", path: str) -> "RouteMatch | APIError":
        """Match a method and a decoded path. Return data, never raise."""
        resolved = Method.parse(method)
        if resolved is None:
            return error(
                ErrorCode.INVALID_METHOD,
                "the method is not one this API knows",
                path="method",
            )
        segments = _split_path(path)
        if segments is None:
            return error(ErrorCode.NOT_FOUND, "no route matches this path", path="path")
        matched = [
            (route, params)
            for route in self._routes
            if (params := _capture(route, segments)) is not None
        ]
        if not matched:
            return error(ErrorCode.NOT_FOUND, "no route matches this path", path="path")
        for route, params in matched:
            if route.method is resolved:
                return RouteMatch(route=route, params=params)
        allowed = ", ".join(sorted(route.method.value for route, _ in matched))
        return error(
            ErrorCode.METHOD_NOT_ALLOWED,
            f"this path allows: {allowed}",
            path="method",
        )

    def handle(self, request: Request) -> Response:
        """Run one request through the table and return a response."""
        match = self.match(request.method, request.path)
        if isinstance(match, APIError):
            return Response.error(match)

        route = match.route
        payload: Any = None
        failures: list[APIError] = []

        if route.declares_body:
            payload, failures = _read_body(route, request)
            if failures:
                return Response.error(failures[0])

        if route.handler is None:
            return Response.error(
                error(
                    ErrorCode.NO_HANDLER,
                    f"route '{route.name}' has no handler",
                    path="route",
                )
            )
        outcome = route.handler(request, match.params, payload)
        if not isinstance(outcome, Response):
            raise TypeError("a route handler must return a Response")
        return outcome


def _parse_pattern(pattern: object) -> tuple[_Segment, ...]:
    if not isinstance(pattern, str) or not pattern.startswith("/"):
        raise ValueError("a route pattern must be text starting with '/'")
    if len(pattern) > 512 or "\x00" in pattern or "\\" in pattern:
        raise ValueError("a route pattern contains a refused character")
    if pattern in ("/", ""):
        return ()
    pieces = pattern[1:].split("/")
    if len(pieces) > MAX_ROUTE_SEGMENTS:
        raise ValueError(f"a route may have at most {MAX_ROUTE_SEGMENTS} segments")
    segments: list[_Segment] = []
    names: set[str] = set()
    for piece in pieces:
        if piece == "":
            raise ValueError("a route pattern must not contain empty segments")
        if piece.startswith("{") and piece.endswith("}"):
            name = piece[1:-1]
            if not _NAME.match(name):
                raise ValueError("a named segment must be a simple identifier")
            if name in names:
                raise ValueError("a named segment must not repeat in one route")
            names.add(name)
            segments.append(_Segment(name=name))
            continue
        if not _LITERAL.match(piece):
            raise ValueError("a literal segment contains a refused character")
        segments.append(_Segment(literal=piece))
    return tuple(segments)


def _split_path(path: object) -> tuple[str, ...] | None:
    if not isinstance(path, str) or not path.startswith("/"):
        return None
    if "\x00" in path or "\\" in path or "?" in path or "#" in path:
        return None
    if path == "/":
        return ()
    pieces = path[1:].split("/")
    if len(pieces) > MAX_ROUTE_SEGMENTS:
        return None
    for piece in pieces:
        if piece in ("", ".", ".."):
            return None
    return tuple(pieces)


def _capture(route: Route, segments: tuple[str, ...]) -> dict[str, str] | None:
    if len(route.segments) != len(segments):
        return None
    params: dict[str, str] = {}
    for index, pattern in enumerate(route.segments):
        text = segments[index]
        if not pattern.accepts(text):
            return None
        if pattern.name is not None:
            params[pattern.name] = text
    return params


def _ambiguous(one: Route, other: Route) -> bool:
    if len(one.segments) != len(other.segments):
        return False
    for left, right in zip(one.segments, other.segments):
        if left.is_parameter or right.is_parameter:
            continue
        if left.literal != right.literal:
            return False
    return True


def _read_body(route: Route, request: Request) -> tuple[Any, list[APIError]]:
    if route.validator is None:
        return None, [
            error(
                ErrorCode.NO_VALIDATOR,
                f"route '{route.name}' declares a body but no validator "
                "is injected",
                path="body",
            )
        ]
    if not request.is_json:
        return None, [
            error(
                ErrorCode.UNSUPPORTED_MEDIA_TYPE,
                "this route accepts application/json only",
                path="content-type",
            )
        ]
    if not request.body:
        return None, [
            error(ErrorCode.MISSING_BODY, "the request body is empty", path="body")
        ]
    parsed = json_loads(request.body, max_bytes=request.limits.max_body_bytes)
    if not parsed.ok:
        assert parsed.error is not None
        return None, [parsed.error]
    return _apply_validator(route, parsed.value)


def _apply_validator(route: Route, payload: Any) -> tuple[Any, list[APIError]]:
    assert route.validator is not None
    result = route.validator(payload)
    if isinstance(result, bool):
        ok, value, raw_errors = result, payload, ()
    else:
        ok = bool(getattr(result, "ok", False))
        value = getattr(result, "value", payload)
        raw_errors = getattr(result, "errors", ())
    if ok:
        return value, []
    failures: list[APIError] = []
    for item in list(raw_errors)[:MAX_VALIDATION_ERRORS]:
        message = getattr(item, "message", None) or "the body failed validation"
        path = getattr(item, "path", None)
        failures.append(
            error(
                ErrorCode.VALIDATION_FAILED,
                str(message)[:MAX_MESSAGE_LENGTH],
                path=path or "body",
            )
        )
    if not failures:
        failures.append(
            error(
                ErrorCode.VALIDATION_FAILED,
                "the body failed validation",
                path="body",
            )
        )
    return None, failures


def routes_for(routes: Iterable[Route]) -> Router:
    """Build a router from routes, raising at build time on a bad table."""
    router = Router.empty()
    for route in routes:
        router.add(route)
    return router
