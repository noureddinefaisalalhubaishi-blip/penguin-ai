"""Response parsing: status, headers, body and the text accessor."""

import pytest

from penguin_network import (
    ErrorCode,
    Headers,
    NetworkError,
    Response,
    parse_status_line,
)


def make(status=200, body=b"", headers=(), reason="OK", url="https://example.com/"):
    return Response.from_parts(status, reason, list(headers), body, url)


def test_a_basic_response():
    response = make(body=b"hello", headers=[("Content-Type", "text/plain")])
    assert response.status == 200
    assert response.ok is True
    assert response.body == b"hello"
    assert response.content_type == "text/plain"
    assert response.url == "https://example.com/"


@pytest.mark.parametrize("status,ok", [(199, False), (200, True), (204, True), (299, True), (300, False), (404, False), (500, False)])
def test_ok_is_the_two_hundreds(status, ok):
    assert make(status=status).ok is ok


def test_headers_are_case_insensitive_and_keep_duplicates():
    response = make(headers=[("X-Tag", "one"), ("x-tag", "two")])
    assert response.header("X-TAG") == "one"
    assert response.headers.get_all("x-tag") == ("one", "two")
    assert response.header("missing", "fallback") == "fallback"


def test_text_decodes_utf8_by_default():
    assert make(body="пингвин".encode()).text == "пингвин"


def test_text_uses_the_declared_charset():
    response = make(
        body=b"caf\xe9", headers=[("Content-Type", "text/plain; charset=iso-8859-1")]
    )
    assert response.charset == "iso-8859-1"
    assert response.text == "café"


def test_text_replaces_bad_bytes_instead_of_raising():
    response = make(body=b"\xff\xfe\x00abc")
    assert "\ufffd" in response.text
    assert response.text.endswith("abc")


def test_text_falls_back_when_the_charset_is_unknown():
    response = make(
        body=b"abc", headers=[("Content-Type", "text/plain; charset=no-such-charset")]
    )
    assert response.text == "abc"


def test_charset_is_none_without_a_content_type():
    assert make().charset is None


@pytest.mark.parametrize("status", [99, 600, -1, True, "200"])
def test_a_bad_status_is_refused(status):
    with pytest.raises(ValueError):
        make(status=status)


@pytest.mark.parametrize("reason", ["a\r\nb", "a\nb", 3])
def test_a_bad_reason_is_refused(reason):
    with pytest.raises(ValueError):
        make(reason=reason)


def test_a_bad_body_is_refused():
    with pytest.raises(ValueError):
        make(body="text")


def test_a_bad_header_list_is_refused():
    with pytest.raises(NetworkError):
        make(headers=[("Bad Name", "x")])


def test_headers_may_be_a_headers_value():
    headers = Headers.from_pairs((("A", "1"),)).headers
    assert headers is not None
    response = Response.from_parts(200, "OK", headers, b"", "https://example.com/")
    assert response.header("a") == "1"


# --------------------------------------------------------------- status line


@pytest.mark.parametrize(
    "line,status,reason",
    [
        ("HTTP/1.1 200 OK", 200, "OK"),
        ("HTTP/1.0 404 Not Found", 404, "Not Found"),
        ("HTTP/1.1 204", 204, ""),
        ("HTTP/2 500 Server Error", 500, "Server Error"),
    ],
)
def test_a_good_status_line(line, status, reason):
    assert parse_status_line(line) == (status, reason)


@pytest.mark.parametrize(
    "line",
    ["", "BOGUS", "HTTP/1.1", "HTTP/1.1 abc OK", "HTTP/1.1 999 Nope", "HTTP/1.1 20 OK", None, 200],
)
def test_a_bad_status_line_is_refused(line):
    with pytest.raises(NetworkError) as failure:
        parse_status_line(line)
    assert failure.value.code is ErrorCode.MALFORMED_RESPONSE
