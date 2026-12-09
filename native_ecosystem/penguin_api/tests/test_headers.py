"""Unit tests for headers: casing, duplicates, injection and caps."""

import pytest

from penguin_api import (
    APIError,
    ErrorCode,
    Headers,
    is_valid_name,
    is_valid_value,
)


def build(*pairs, **kwargs):
    result = Headers.from_pairs(pairs, **kwargs)
    assert result.ok, result.errors
    assert result.headers is not None
    return result.headers


def test_case_insensitive_lookup():
    headers = build(("Content-Type", "text/plain"))
    assert headers.get("content-type") == "text/plain"
    assert headers.get("CONTENT-TYPE") == "text/plain"
    assert "Content-Type" in headers
    assert "missing" not in headers


def test_duplicate_headers_are_kept_in_order():
    headers = build(("X-Tag", "a"), ("x-tag", "b"), ("X-Other", "c"))
    assert headers.get("x-tag") == "a"
    assert headers.get_all("X-TAG") == ("a", "b")
    assert len(headers) == 3
    assert headers.names() == ("X-Tag", "x-tag", "X-Other")


def test_get_default_and_missing_key():
    headers = build(("A", "1"))
    assert headers.get("missing") is None
    assert headers.get("missing", "fallback") == "fallback"
    assert headers["a"] == "1"
    with pytest.raises(KeyError):
        headers["missing"]


def test_empty_headers_have_no_entries():
    headers = Headers.empty()
    assert len(headers) == 0
    assert headers.items() == ()
    assert list(headers) == []


def test_merge_appends_without_losing_duplicates():
    one = build(("A", "1"))
    two = build(("a", "2"), ("B", "3"))
    merged = one.merged(two)
    assert merged.get_all("a") == ("1", "2")
    assert merged.get("b") == "3"


def test_to_bytes_uses_crlf_lines():
    headers = build(("A", "1"), ("B", "two"))
    assert headers.to_bytes() == b"A: 1\r\nB: two\r\n"


@pytest.mark.parametrize("name", ["", "Bad Name", "a:b", "a\nb", "a\x00b", 3, None])
def test_invalid_header_name_is_refused(name):
    result = Headers.from_pairs(((name, "x"),))
    assert result.ok is False
    assert result.errors[0].code is ErrorCode.INVALID_HEADER
    assert result.errors[0].status == 400


@pytest.mark.parametrize(
    "value", ["bad\rvalue", "bad\nvalue", "bad\x00value", "bad\x07value", 3, None]
)
def test_invalid_header_value_is_refused(value):
    result = Headers.from_pairs((("X-Test", value),))
    assert result.first_error is not None
    assert result.first_error.code is ErrorCode.INVALID_HEADER


def test_unicode_outside_latin_1_is_refused_before_the_wire():
    result = Headers.from_pairs((("X-Name", "🐧"),))
    assert result.first_error is not None
    assert result.first_error.code is ErrorCode.INVALID_HEADER


def test_header_name_and_value_predicates():
    assert is_valid_name("X-Test_1")
    assert not is_valid_name("X Test")
    assert is_valid_value("printable text")
    assert is_valid_value("tab\there")
    assert not is_valid_value("line\r\nbreak")


def test_header_count_boundary():
    exactly = Headers.from_pairs(
        [("H", str(index)) for index in range(3)], max_count=3
    )
    assert exactly.ok is True
    over = Headers.from_pairs(
        [("H", str(index)) for index in range(4)], max_count=3
    )
    assert over.first_error is not None
    assert over.first_error.code is ErrorCode.TOO_MANY_HEADERS
    assert over.first_error.status == 431


def test_header_size_boundary():
    # Each line costs len(name) + len(value) + 4 bytes: "A: 1234" -> 9.
    fits = Headers.from_pairs((("A", "1234"),), max_bytes=9)
    assert fits.ok is True
    over = Headers.from_pairs((("A", "1234"),), max_bytes=8)
    assert over.first_error is not None
    assert over.first_error.code is ErrorCode.HEADERS_TOO_LARGE


def test_malformed_pair_entries_are_refused():
    result = Headers.from_pairs((("A",),))  # type: ignore[arg-type]
    assert result.ok is False
    assert result.errors[0].code is ErrorCode.INVALID_HEADER


def test_headers_result_exposes_the_error():
    result = Headers.from_pairs((("Bad Name", "x"),))
    assert isinstance(result.first_error, APIError)
    payload = result.first_error.to_dict()
    assert payload["code"] == "invalid_header"
    assert payload["path"] == "headers"
