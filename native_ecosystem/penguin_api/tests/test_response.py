"""Unit tests for the response model and its wire serialisation."""

import pytest

from penguin_api import (
    APIError,
    ErrorCode,
    Headers,
    Response,
    Status,
    error,
    json_dumps,
    phrase,
)


def test_json_response_has_a_json_content_type_and_body():
    response = Response.json({"b": 1, "a": 2})
    assert response.status == int(Status.OK)
    assert response.content_type == "application/json; charset=utf-8"
    assert response.body == b'{"a":2,"b":1}'
    assert response.ok is True


def test_json_response_accepts_a_custom_status():
    response = Response.json({"ok": True}, status=int(Status.CREATED))
    assert response.status == 201


def test_json_response_merges_extra_headers():
    extra = Headers.from_pairs((("X-Request-Id", "abc"),)).headers
    response = Response.json({}, headers=extra)
    assert response.headers.get("X-Request-Id") == "abc"
    assert response.headers.get("Content-Type") is not None


def test_text_response_is_utf8():
    response = Response.text("ping")
    assert response.content_type == "text/plain; charset=utf-8"
    assert response.body == b"ping"


def test_text_response_keeps_unicode():
    response = Response.text("пингвин")
    assert response.body.decode("utf-8") == "пингвин"


def test_empty_response_has_no_body():
    response = Response.empty()
    assert response.status == 204
    assert response.body == b""
    assert response.headers.items() == ()


def test_error_response_has_one_stable_shape():
    failure = error(ErrorCode.NOT_FOUND, "no route matches this path", path="path")
    response = Response.error(failure)
    assert response.status == 404
    assert response.body == (
        b'{"error":{"code":"not_found","message":"no route matches this path",'
        b'"path":"path","status":404}}'
    )


def test_error_response_uses_the_error_status():
    failure = ErrorCode.PAYLOAD_TOO_LARGE
    response = Response.error(error(failure, "too big"))
    assert response.status == 413


def test_to_bytes_is_a_complete_http_message():
    response = Response.json({"x": 1}, status=201)
    wire = response.to_bytes()
    head, _, body = wire.partition(b"\r\n\r\n")
    lines = head.decode("latin-1").split("\r\n")
    assert lines[0] == f"HTTP/1.1 201 {phrase(201)}"
    assert "Content-Type: application/json; charset=utf-8" in lines
    assert f"Content-Length: {len(body)}" in lines
    assert body == b'{"x":1}'


def test_to_bytes_is_deterministic():
    one = Response.json({"b": 2, "a": 1}).to_bytes()
    two = Response.json({"a": 1, "b": 2}).to_bytes()
    assert one == two


def test_content_length_is_not_duplicated():
    headers = Headers.from_pairs((("Content-Length", "99"),)).headers
    assert headers is not None
    response = Response(status=200, headers=headers, body=b"abc")
    wire = response.to_bytes()
    assert wire.count(b"Content-Length:") == 1
    assert b"Content-Length: 99\r\n" in wire


def test_empty_body_still_gets_a_content_length():
    wire = Response(status=204).to_bytes()
    assert b"Content-Length: 0\r\n" in wire


@pytest.mark.parametrize("status", [99, 600, -1, 0, 1000])
def test_status_must_be_a_real_http_status(status):
    with pytest.raises(ValueError):
        Response(status=status)


def test_status_must_not_be_a_boolean():
    with pytest.raises(ValueError):
        Response(status=True)  # type: ignore[arg-type]


def test_body_must_be_bytes():
    with pytest.raises(ValueError):
        Response(body="text")  # type: ignore[arg-type]
    assert Response(body=bytearray(b"ab")).body == b"ab"


def test_body_size_is_bounded():
    from penguin_api import MAX_RESPONSE_BODY

    assert len(Response(body=b"a" * 100).body) == 100
    with pytest.raises(ValueError):
        Response(body=b"a" * (MAX_RESPONSE_BODY + 1))


def test_headers_must_be_a_headers_value():
    with pytest.raises(ValueError):
        Response(headers={"A": "1"})  # type: ignore[arg-type]


def test_error_response_is_json_and_never_200():
    failure: APIError = error(ErrorCode.NO_VALIDATOR, "no validator", path="body")
    response = Response.error(failure)
    assert response.ok is False
    assert response.status == 501
    assert json_dumps(failure.to_dict()) in response.body.decode()
