"""Unit tests for the request model, at and around each limit."""

import pytest

from penguin_api import (
    APIError,
    ErrorCode,
    Method,
    Request,
    RequestLimits,
)


def built(method="GET", target="/", headers=(), body=b"", limits=None):
    result = Request.build(method, target, headers, body, limits)
    assert result.ok, result.errors
    assert result.request is not None
    return result.request


def test_a_minimal_request():
    request = built()
    assert request.method is Method.GET
    assert request.path == "/"
    assert request.query.get("x") is None
    assert request.body == b""
    assert len(request.headers) == 0
    assert request.content_type is None
    assert request.is_json is False


def test_method_accepts_case_insensitive_text():
    assert built(method="post").method is Method.POST
    assert built(method=Method.PATCH).method is Method.PATCH


def test_invalid_method_is_a_400_error():
    result = Request.build("TRACE", "/")
    assert result.ok is False
    assert result.first_error is not None
    assert result.first_error.code is ErrorCode.INVALID_METHOD
    assert result.first_error.status == 400


def test_target_must_start_with_a_slash():
    result = Request.build("GET", "items")
    assert result.first_error is not None
    assert result.first_error.code is ErrorCode.INVALID_TARGET


def test_path_and_query_are_split_at_the_first_question_mark():
    request = built(target="/items/3?tag=a&tag=b")
    assert request.path == "/items/3"
    assert request.raw_path == "/items/3"
    assert request.query.get_all("tag") == ("a", "b")


def test_percent_encoded_path_is_decoded_per_segment():
    request = built(target="/files/hello%20world")
    assert request.path == "/files/hello world"
    assert request.raw_path == "/files/hello%20world"


def test_unicode_path_is_decoded():
    assert built(target="/notes/%E4%BB%8A%E6%97%A5").path == "/notes/今日"


def test_encoded_slash_may_not_invent_a_segment():
    result = Request.build("GET", "/a%2Fb")
    assert result.first_error is not None
    assert result.first_error.code is ErrorCode.INVALID_PATH


@pytest.mark.parametrize(
    "target",
    ["/a/../b", "/a/./b", "/..", "/%2e%2e/b", "/a//b", "/a/", "/a\\b"],
)
def test_unsafe_paths_are_refused(target):
    result = Request.build("GET", target)
    assert result.ok is False
    assert result.first_error is not None
    assert result.first_error.code is ErrorCode.INVALID_PATH


def test_nul_in_the_path_is_refused():
    result = Request.build("GET", "/a%00b")
    assert result.first_error.code is ErrorCode.INVALID_PATH


def test_malformed_path_escape_is_refused():
    result = Request.build("GET", "/a%ZZ")
    assert result.first_error.code is ErrorCode.INVALID_PATH


def test_path_length_boundary():
    limit = RequestLimits(max_path_bytes=10)
    assert Request.build("GET", "/a" * 5, limits=limit).ok is True
    over = Request.build("GET", "/a" * 5 + "b", limits=limit)
    assert over.ok is False
    assert over.first_error.code is ErrorCode.INVALID_PATH


def test_body_size_boundary():
    limit = RequestLimits(max_body_bytes=4)
    assert Request.build("POST", "/", body=b"1234", limits=limit).ok is True
    over = Request.build("POST", "/", body=b"12345", limits=limit)
    assert over.ok is False
    assert over.first_error.code is ErrorCode.PAYLOAD_TOO_LARGE
    assert over.first_error.status == 413


def test_oversized_body_is_refused_before_the_target_is_read():
    limit = RequestLimits(max_body_bytes=2)
    result = Request.build("POST", "not/a/target", body=b"123", limits=limit)
    assert result.first_error.code is ErrorCode.PAYLOAD_TOO_LARGE


def test_body_must_be_bytes_like():
    with pytest.raises(TypeError):
        Request.build("POST", "/", body="text")  # type: ignore[arg-type]
    assert built(body=bytearray(b"ab")).body == b"ab"
    assert built(body=memoryview(b"cd")).body == b"cd"


def test_header_count_boundary():
    limit = RequestLimits(max_headers=2)
    pairs = [("A", "1"), ("B", "2")]
    assert Request.build("GET", "/", pairs, limits=limit).ok is True
    over = Request.build("GET", "/", pairs + [("C", "3")], limits=limit)
    assert over.first_error.code is ErrorCode.TOO_MANY_HEADERS


def test_header_size_boundary():
    limit = RequestLimits(max_header_bytes=8)
    # "A: 123" costs 8 bytes including the CRLF the wire would add.
    assert Request.build("GET", "/", [("A", "123")], limits=limit).ok is True
    over = Request.build("GET", "/", [("A", "1234")], limits=limit)
    assert over.first_error.code is ErrorCode.HEADERS_TOO_LARGE


def test_header_injection_is_refused():
    result = Request.build("GET", "/", [("X-Test", "a\r\nX-Evil: b")])
    assert result.first_error.code is ErrorCode.INVALID_HEADER


def test_header_lookup_is_case_insensitive():
    request = built(headers=[("Content-Type", "application/json; charset=utf-8")])
    assert request.header("content-TYPE") == "application/json; charset=utf-8"
    assert request.header("missing", "x") == "x"


def test_is_json_accepts_plain_and_suffixed_media_types():
    plain = built(headers=[("Content-Type", "application/json")])
    assert plain.is_json is True
    vendor = built(headers=[("Content-Type", "application/vnd.penguin+json")])
    assert vendor.is_json is True
    text = built(headers=[("Content-Type", "text/plain")])
    assert text.is_json is False


def test_content_type_keeps_the_raw_header_value():
    request = built(headers=[("Content-Type", "application/json; charset=utf-8")])
    assert request.content_type == "application/json; charset=utf-8"


def test_query_limits_apply_through_the_request():
    over = Request.build("GET", "/?a=1&b=2&c=3", limits=RequestLimits(max_query_params=2))
    assert over.first_error.code is ErrorCode.TOO_MANY_QUERY_PARAMS


def test_request_limits_refuse_impossible_values():
    with pytest.raises(ValueError):
        RequestLimits(max_body_bytes=-1)
    with pytest.raises(ValueError):
        RequestLimits(max_headers=True)


def test_request_result_helpers():
    result = Request.build("TRACE", "/")
    assert result.ok is False
    assert isinstance(result.first_error, APIError)
    assert result.request is None
    good = Request.build("GET", "/")
    assert good.ok is True
    assert good.first_error is None


def test_headers_object_can_be_passed_directly():
    from penguin_api import Headers

    headers = Headers.from_pairs((("A", "1"),)).headers
    assert headers is not None
    assert built(headers=headers).header("a") == "1"
