"""Unit tests for the JSON helpers and their bounds."""

import pytest

from penguin_api import (
    ErrorCode,
    MAX_JSON_BYTES,
    json_bytes,
    json_dumps,
    json_loads,
)


def test_dumps_is_deterministic_and_compact():
    assert json_dumps({"b": 2, "a": 1}) == '{"a":1,"b":2}'
    assert json_dumps([1, 2, 3]) == "[1,2,3]"


def test_dumps_keeps_unicode_readable():
    assert json_dumps({"name": "🐧"}) == '{"name":"🐧"}'


def test_dumps_refuses_non_finite_numbers():
    for value in (float("nan"), float("inf"), float("-inf")):
        with pytest.raises(ValueError):
            json_dumps({"n": value})


def test_dumps_refuses_unserialisable_values():
    with pytest.raises(TypeError):
        json_dumps({"s": {1, 2}})


def test_json_bytes_is_utf8():
    assert json_bytes({"a": "é"}) == b'{"a":"\xc3\xa9"}'


def test_loads_accepts_text_and_bytes():
    assert json_loads('{"a":1}').value == {"a": 1}
    assert json_loads(b'{"a":1}').value == {"a": 1}
    assert json_loads(b'{"a":1}').ok is True


def test_loads_reports_bad_json_as_data():
    result = json_loads("{not json")
    assert result.ok is False
    assert result.error is not None
    assert result.error.code is ErrorCode.INVALID_JSON
    assert result.error.status == 400


def test_loads_accepts_null_but_refuses_an_empty_document():
    assert json_loads("null").value is None
    assert json_loads("").ok is False


def test_loads_size_boundary():
    document = '{"a":1}'
    assert json_loads(document, max_bytes=len(document)).ok is True
    over = json_loads(document, max_bytes=len(document) - 1)
    assert over.error.code is ErrorCode.PAYLOAD_TOO_LARGE
    assert over.error.status == 413


def test_loads_refuses_nan_and_infinity_literals():
    assert json_loads('{"n": NaN}').ok is False
    assert json_loads('{"n": Infinity}').ok is False


def test_loads_refuses_non_text():
    assert json_loads(42).ok is False  # type: ignore[arg-type]
    assert json_loads(42).error.code is ErrorCode.INVALID_JSON


def test_loads_refuses_invalid_utf8_bytes():
    result = json_loads(b'{"a": "\xff"}')
    assert result.ok is False
    assert result.error.code is ErrorCode.INVALID_JSON


def test_loads_is_bounded_in_depth():
    document = "[" * 100 + "]" * 100
    result = json_loads(document, max_depth=10)
    assert result.ok is False
    assert "nested" in result.error.message


def test_loads_accepts_depth_exactly_at_the_limit():
    assert json_loads("[[1]]", max_depth=3).ok is True
    assert json_loads("[[1]]", max_depth=2).ok is False


def test_default_json_size_constant_is_used():
    assert MAX_JSON_BYTES > 0
    assert json_loads("1" * MAX_JSON_BYTES).ok is False


def test_result_helpers():
    good = json_loads("1")
    assert good.error is None
    assert good.value == 1
