"""Unit tests for query parameters and percent decoding."""

import pytest

from penguin_api import (
    ErrorCode,
    Query,
    escapes_are_well_formed,
    percent_decode,
)


def parsed(text, **kwargs):
    result = Query.from_string(text, **kwargs)
    assert result.ok, result.errors
    assert result.query is not None
    return result.query


def test_simple_query():
    query = parsed("a=1&b=2")
    assert query.get("a") == "1"
    assert query.get("b") == "2"
    assert query.names() == ("a", "b")
    assert len(query) == 2


def test_multi_value_query():
    query = parsed("tag=a&tag=b&tag=c")
    assert query.get_all("tag") == ("a", "b", "c")
    assert query.get("tag") == "a"
    assert query.to_dict() == {"tag": ["a", "b", "c"]}


def test_plus_is_a_space_and_percent_is_decoded():
    query = parsed("name=Ada+Lovelace&city=S%C3%A3o%20Paulo")
    assert query.get("name") == "Ada Lovelace"
    assert query.get("city") == "São Paulo"


def test_unicode_names_and_values_are_kept():
    query = parsed("%D0%B8%D0%BC%D1%8F=%F0%9F%90%A7")
    assert query.get("имя") == "🐧"


def test_a_name_without_a_value_is_allowed():
    query = parsed("flag&x=1")
    assert query.get("flag") == ""
    assert query.get("x") == "1"


def test_empty_query_string_is_empty():
    query = parsed("")
    assert len(query) == 0
    assert query.get("a") is None


@pytest.mark.parametrize("text", ["a=%", "a=%2", "a=%ZZ", "a=%G1", "%="])
def test_malformed_percent_escape_is_refused(text):
    result = Query.from_string(text)
    assert result.ok is False
    assert result.first_error is not None
    assert result.first_error.code is ErrorCode.INVALID_QUERY
    assert result.first_error.status == 400


def test_nul_in_a_name_or_value_is_refused():
    assert Query.from_string("a=%00").first_error.code is ErrorCode.INVALID_QUERY
    assert Query.from_pairs((("a\x00", "1"),)).ok is False


def test_query_parameter_count_boundary():
    exactly = Query.from_string("a=1&b=2", max_params=2)
    assert exactly.ok is True
    over = Query.from_string("a=1&b=2&c=3", max_params=2)
    assert over.first_error.code is ErrorCode.TOO_MANY_QUERY_PARAMS


def test_query_size_boundary():
    # One name, one value, one '=' and one '&' slot: 1 + 4 + 2 = 7 bytes.
    assert Query.from_string("a=1234", max_bytes=7).ok is True
    over = Query.from_string("a=1234", max_bytes=6)
    assert over.first_error.code is ErrorCode.QUERY_TOO_LARGE


def test_query_lookup_default_and_keyerror():
    query = parsed("a=1")
    assert query.get("missing") is None
    assert query.get("missing", "x") == "x"
    assert "a" in query
    assert "b" not in query
    assert query["a"] == "1"
    with pytest.raises(KeyError):
        query["missing"]


def test_percent_decode_reports_well_formedness():
    assert percent_decode("hello%20world") == ("hello world", True)
    assert percent_decode("bad%2") == ("bad%2", False)
    assert percent_decode("a+b", plus_as_space=True) == ("a b", True)
    assert percent_decode("a+b") == ("a+b", True)


def test_percent_decode_replaces_invalid_utf8_without_raising():
    decoded, ok = percent_decode("%FF")
    assert ok is True
    assert decoded == "\ufffd"


@pytest.mark.parametrize(
    "text,expected",
    [
        ("", True),
        ("abc", True),
        ("%20", True),
        ("%2f", True),
        ("%", False),
        ("%2", False),
        ("%zz", False),
        ("100%", False),
    ],
)
def test_escape_shape_check(text, expected):
    assert escapes_are_well_formed(text) is expected


def test_non_text_query_is_refused():
    result = Query.from_string(None)  # type: ignore[arg-type]
    assert result.ok is False
    assert result.first_error.code is ErrorCode.INVALID_QUERY


def test_empty_query_result_helpers():
    result = Query.empty().from_pairs((("a", "1"),))
    assert result.ok
    assert result.first_error is None
