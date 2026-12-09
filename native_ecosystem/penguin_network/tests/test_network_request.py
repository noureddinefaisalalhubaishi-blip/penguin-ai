"""URL parsing and request building, at and around every limit."""

import pytest

from penguin_network import (
    MAX_REQUEST_BODY_BYTES,
    MAX_URL_BYTES,
    ErrorCode,
    Headers,
    NetworkError,
    Request,
    parse_url,
)


def build(method="GET", url="https://example.com/", headers=None, body=b""):
    result = Request.build(method, url, headers, body)
    assert result.ok, result.error
    assert result.request is not None
    return result.request


# --------------------------------------------------------------------- URLs


def test_a_simple_url():
    parsed = parse_url("https://example.com/items?tag=a")
    assert parsed.scheme == "https"
    assert parsed.host == "example.com"
    assert parsed.port == 443
    assert parsed.path == "/items"
    assert parsed.query == "tag=a"
    assert parsed.target == "/items?tag=a"
    assert parsed.host_header == "example.com"


def test_a_url_with_a_port():
    parsed = parse_url("http://example.com:8080/x")
    assert parsed.port == 8080
    assert parsed.host_header == "example.com:8080"


def test_an_empty_path_becomes_a_slash():
    assert parse_url("https://example.com").path == "/"
    assert parse_url("https://example.com").target == "/"


def test_an_ipv6_literal():
    parsed = parse_url("http://[::1]:8080/x")
    assert parsed.host == "::1"
    assert parsed.port == 8080
    assert parsed.is_ip_literal is True
    assert parsed.host_header == "[::1]:8080"


def test_a_fragment_is_dropped():
    assert parse_url("https://example.com/a#part").url == "https://example.com/a"


@pytest.mark.parametrize(
    "url,code",
    [
        ("ftp://example.com/", ErrorCode.INVALID_SCHEME),
        ("file:///etc/passwd", ErrorCode.INVALID_SCHEME),
        ("example.com/path", ErrorCode.INVALID_SCHEME),
        ("", ErrorCode.INVALID_URL),
        ("https://", ErrorCode.INVALID_HOST),
        ("https://user:pw@example.com/", ErrorCode.INVALID_URL),
        ("https://example.com/a b", ErrorCode.INVALID_URL),
        ("https://example.com/\x00", ErrorCode.INVALID_URL),
        ("https://example.com:0/", ErrorCode.INVALID_PORT),
        ("https://example.com:70000/", ErrorCode.INVALID_PORT),
        ("https://example.com:abc/", ErrorCode.INVALID_PORT),
        (None, ErrorCode.INVALID_URL),
        (42, ErrorCode.INVALID_URL),
    ],
)
def test_a_bad_url_is_refused(url, code):
    with pytest.raises(NetworkError) as failure:
        parse_url(url)
    assert failure.value.code is code


def test_the_url_length_boundary():
    base = "https://example.com/"
    fits = base + "a" * (MAX_URL_BYTES - len(base))
    assert len(fits) == MAX_URL_BYTES
    assert parse_url(fits).host == "example.com"
    with pytest.raises(NetworkError) as failure:
        parse_url(fits + "a")
    assert failure.value.code is ErrorCode.INVALID_URL


# ------------------------------------------------------------------ methods


@pytest.mark.parametrize("method", ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"])
def test_known_methods_are_kept(method):
    assert build(method=method).method == method


def test_a_lower_case_method_is_upper_cased():
    assert build(method="post").method == "POST"
    assert build(method=" get ").method == "GET"


@pytest.mark.parametrize("method", ["", "G ET", "GE\nT", "GET2", None, 3, "A" * 17])
def test_a_bad_method_is_refused(method):
    result = Request.build(method, "https://example.com/")
    assert result.ok is False
    assert result.error.code is ErrorCode.INVALID_METHOD


# ------------------------------------------------------------------ headers


def test_headers_are_case_insensitive_and_keep_duplicates():
    request = build(headers=[("X-Tag", "a"), ("x-tag", "b")])
    assert request.header("X-TAG") == "a"
    assert request.headers.get_all("x-tag") == ("a", "b")
    assert len(request.headers) == 2


def test_a_header_object_can_be_passed():
    headers = Headers.from_pairs((("Accept", "text/plain"),)).headers
    assert headers is not None
    assert build(headers=headers).header("accept") == "text/plain"


@pytest.mark.parametrize(
    "pair",
    [
        (("Bad Name", "x"),),
        (("X-Test", "a\r\nX-Evil: b"),),
        (("X-Test", "a\nb"),),
        (("X-Test", "a\x00b"),),
        (("X-Test", "🐧"),),
    ],
)
def test_header_injection_is_refused(pair):
    result = Request.build("GET", "https://example.com/", pair)
    assert result.ok is False
    assert result.error.code is ErrorCode.INVALID_HEADER


# --------------------------------------------------------------------- body


def test_a_body_is_kept_as_bytes():
    assert build(method="POST", body=b"abc").body == b"abc"
    assert build(method="POST", body=bytearray(b"abc")).body == b"abc"
    assert build(method="POST", body=memoryview(b"abc")).body == b"abc"


def test_a_text_body_is_refused():
    result = Request.build("POST", "https://example.com/", None, "text")
    assert result.error.code is ErrorCode.INVALID_BODY


def test_the_body_size_boundary():
    assert len(build(method="POST", body=b"a" * MAX_REQUEST_BODY_BYTES).body) == (
        MAX_REQUEST_BODY_BYTES
    )
    result = Request.build(
        "POST", "https://example.com/", None, b"a" * (MAX_REQUEST_BODY_BYTES + 1)
    )
    assert result.ok is False
    assert result.error.code is ErrorCode.REQUEST_TOO_LARGE


# ---------------------------------------------------------------- properties


def test_request_properties():
    request = build("POST", "http://example.com:8080/a?b=1", body=b"x")
    assert request.scheme == "http"
    assert request.host == "example.com"
    assert request.port == 8080
    assert request.parsed.target == "/a?b=1"
    assert request.header("missing", "fallback") == "fallback"


def test_a_result_reports_ok_and_the_error():
    good = Request.build("GET", "https://example.com/")
    assert good.ok is True
    assert good.error is None
    bad = Request.build("GET", "ftp://example.com/")
    assert bad.ok is False
    assert bad.request is None
    assert bad.error is not None
