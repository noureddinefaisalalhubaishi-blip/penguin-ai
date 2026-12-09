"""Security tests: injection, traversal, caps and forbidden constructs."""

import re
from pathlib import Path

import pytest

from penguin_api import (
    ErrorCode,
    Headers,
    Method,
    Request,
    RequestLimits,
    Response,
    Route,
    Router,
    json_loads,
)

PACKAGE = Path(__file__).resolve().parents[1] / "src" / "penguin_api"


# ------------------------------------------------------------- injection


@pytest.mark.parametrize(
    "value",
    [
        "value\r\nX-Evil: injected",
        "value\nX-Evil: injected",
        "value\rX-Evil: injected",
        "value\x00",
    ],
)
def test_header_injection_is_refused(value):
    result = Headers.from_pairs((("X-Safe", value),))
    assert result.ok is False
    assert result.first_error.code is ErrorCode.INVALID_HEADER


def test_header_injection_in_the_name_is_refused():
    result = Headers.from_pairs((("X-Evil\r\nX-Two", "value"),))
    assert result.ok is False
    assert result.first_error.code is ErrorCode.INVALID_HEADER


# -------------------------------------------------------------- traversal


@pytest.mark.parametrize(
    "path",
    [
        "/../etc/passwd",
        "/a/../../b",
        "/%2e%2e/secret",
        "/a/%2E%2E/b",
        "/..",
        "/./x",
        "/a/%2Fb",
        "/a\\..\\b",
    ],
)
def test_traversal_does_not_build_a_request(path):
    result = Request.build("GET", path)
    assert result.ok is False
    assert result.first_error.code is ErrorCode.INVALID_PATH


@pytest.mark.parametrize("path", ["/../etc/passwd", "/a/../../b", "/..", "//etc"])
def test_traversal_does_not_match_a_route(path):
    router = Router.empty()
    router.add(Route(Method.GET, "/items/{id}", handler=lambda *_: Response.json({})))
    match = router.match("GET", path)
    assert not isinstance(match, tuple)
    assert match.code is ErrorCode.NOT_FOUND


def test_a_literal_dot_segment_cannot_reach_a_route():
    router = Router.empty()
    router.add(Route(Method.GET, "/a/b", handler=lambda *_: Response.json({})))
    assert router.match("GET", "/a/./b").code is ErrorCode.NOT_FOUND
    assert router.match("GET", "/a/b").route.pattern == "/a/b"


# ------------------------------------------------------------ size caps


def test_oversized_body_is_refused_before_parsing():
    limits = RequestLimits(max_body_bytes=8)
    result = Request.build(
        "POST", "not-a-target?&&&", body=b"x" * 9, limits=limits
    )
    assert result.first_error.code is ErrorCode.PAYLOAD_TOO_LARGE


def test_oversized_json_is_refused_before_the_parser():
    big = b'{"k": "' + b"a" * 100_000 + b'"}'
    result = json_loads(big, max_bytes=1024)
    assert result.ok is False
    assert result.error.code is ErrorCode.PAYLOAD_TOO_LARGE


def test_too_many_headers_are_refused():
    limits = RequestLimits(max_headers=4)
    pairs = [("H", str(index)) for index in range(5)]
    result = Request.build("GET", "/", pairs, limits=limits)
    assert result.first_error.code is ErrorCode.TOO_MANY_HEADERS


def test_too_much_header_data_is_refused():
    limits = RequestLimits(max_header_bytes=32)
    result = Request.build("GET", "/", [("X-Big", "a" * 64)], limits=limits)
    assert result.first_error.code is ErrorCode.HEADERS_TOO_LARGE


def test_too_many_query_parameters_are_refused():
    limits = RequestLimits(max_query_params=4)
    target = "/?" + "&".join(f"p{index}=1" for index in range(5))
    result = Request.build("GET", target, limits=limits)
    assert result.first_error.code is ErrorCode.TOO_MANY_QUERY_PARAMS


def test_nul_is_refused_everywhere_it_could_hide():
    assert Request.build("GET", "/a%00b").first_error.code is ErrorCode.INVALID_PATH
    assert (
        Request.build("GET", "/?a=%00").first_error.code is ErrorCode.INVALID_QUERY
    )
    assert Headers.from_pairs((("X", "a\x00b"),)).ok is False


# ------------------------------------------------------ forbidden shapes

FORBIDDEN_TOKENS = (
    re.compile(r"(?<![\w.])(eval|exec|compile|__import__)\s*\("),
    re.compile(r"\bsubprocess\b"),
)


def test_no_dynamic_execution_in_the_package_source():
    offenders = []
    for path in sorted(PACKAGE.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        for pattern in FORBIDDEN_TOKENS:
            match = pattern.search(text)
            if match:
                offenders.append(f"{path.name}: {match.group(0)}")
    assert offenders == []


def test_the_package_does_not_import_another_tool():
    forbidden = (
        "penguin_validator",
        "penguin_server",
        "penguin_network",
        "fastapi",
        "uvicorn",
        "pydantic",
        "httpx",
    )
    offenders = []
    for path in sorted(PACKAGE.glob("*.py")):
        for line in path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not (stripped.startswith("import ") or stripped.startswith("from ")):
                continue
            for name in forbidden:
                if name in stripped.lower():
                    offenders.append(f"{path.name}: {stripped}")
    assert offenders == []


def test_error_messages_do_not_echo_a_header_value():
    supplied = "sk-live-0123456789"
    result = Headers.from_pairs((("X-Secret", supplied + "\r\nX-Evil: 1"),))
    assert result.first_error is not None
    assert supplied not in result.first_error.message


def test_error_messages_do_not_echo_a_path():
    supplied = "/../secret-place"
    result = Request.build("GET", supplied)
    assert result.first_error is not None
    assert "secret-place" not in result.first_error.message
