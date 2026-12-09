"""Unit tests for the scalar rules, at and around each boundary."""

import math

import pytest

from penguin_validator import boolean, codes, integer, number, string, validate

# ---------------------------------------------------------------- string


def test_string_accepts_a_plain_value():
    result = validate(string(), "hello")
    assert result.ok
    assert result.value == "hello"


def test_string_min_length_boundary():
    rule = string(min_length=3)
    assert validate(rule, "ab").first_error.code == codes.TOO_SHORT
    assert validate(rule, "abc").ok is True


def test_string_max_length_boundary():
    rule = string(max_length=3)
    assert validate(rule, "abc").ok is True
    assert validate(rule, "abcd").first_error.code == codes.TOO_LONG


def test_string_empty_is_allowed_by_default():
    assert validate(string(), "").ok is True


def test_string_empty_can_be_refused():
    result = validate(string(allow_empty=False), "")
    assert result.first_error.code == codes.EMPTY


def test_string_wrong_type_is_refused():
    for value in (None, 1, 1.5, True, b"x", ["x"], {"x": "y"}):
        result = validate(string(), value)
        assert result.first_error.code == codes.WRONG_TYPE


def test_string_pattern_matches_fully():
    rule = string(pattern=r"[a-z]+")
    assert validate(rule, "abc").ok is True
    assert validate(rule, "abc1").first_error.code == codes.PATTERN_MISMATCH
    assert validate(rule, "1abc").first_error.code == codes.PATTERN_MISMATCH


def test_string_charset_accepts_and_refuses():
    rule = string(charset="abc")
    assert validate(rule, "cab").ok is True
    assert validate(rule, "cad").first_error.code == codes.CHARSET


def test_string_length_counts_characters_not_bytes():
    rule = string(min_length=2, max_length=2)
    assert validate(rule, "éé").ok is True
    assert validate(rule, "🐧🐧").ok is True
    assert validate(rule, "🐧🐧🐧").first_error.code == codes.TOO_LONG


def test_string_constructor_refuses_impossible_bounds():
    with pytest.raises(ValueError):
        string(min_length=5, max_length=2)
    with pytest.raises(ValueError):
        string(min_length=-1)
    with pytest.raises(ValueError):
        string(max_length=True)
    with pytest.raises(ValueError):
        string(charset="")


# --------------------------------------------------------------- integer


def test_integer_accepts_an_integer():
    assert validate(integer(), 42).value == 42


def test_integer_boundaries():
    rule = integer(min_value=0, max_value=10)
    assert validate(rule, -1).first_error.code == codes.TOO_SMALL
    assert validate(rule, 0).ok is True
    assert validate(rule, 10).ok is True
    assert validate(rule, 11).first_error.code == codes.TOO_LARGE


def test_integer_refuses_bool_and_float():
    assert validate(integer(), True).first_error.code == codes.WRONG_TYPE
    assert validate(integer(), 1.0).first_error.code == codes.WRONG_TYPE


def test_integer_refuses_text():
    assert validate(integer(), "42").first_error.code == codes.WRONG_TYPE


def test_integer_constructor_refuses_bad_bounds():
    with pytest.raises(ValueError):
        integer(min_value=5, max_value=1)
    with pytest.raises(ValueError):
        integer(min_value=1.5)


# ---------------------------------------------------------------- number


def test_number_accepts_int_and_float():
    assert validate(number(), 3).value == 3
    assert validate(number(), 3.5).value == 3.5


def test_number_boundaries():
    rule = number(min_value=1.5, max_value=2.5)
    assert validate(rule, 1.49).first_error.code == codes.TOO_SMALL
    assert validate(rule, 1.5).ok is True
    assert validate(rule, 2.5).ok is True
    assert validate(rule, 2.51).first_error.code == codes.TOO_LARGE


def test_number_refuses_nan_and_infinity():
    for value in (math.nan, math.inf, -math.inf):
        assert validate(number(), value).first_error.code == codes.NOT_FINITE


def test_number_can_allow_non_finite_values_when_asked():
    assert validate(number(finite=False), math.inf).ok is True
    assert validate(number(finite=False), math.nan).ok is True


def test_number_refuses_bool_and_text():
    assert validate(number(), True).first_error.code == codes.WRONG_TYPE
    assert validate(number(), "1.5").first_error.code == codes.WRONG_TYPE


# --------------------------------------------------------------- boolean


def test_boolean_accepts_only_true_and_false():
    assert validate(boolean(), True).ok is True
    assert validate(boolean(), False).ok is True
    for value in (0, 1, "true", None, [], {}):
        assert validate(boolean(), value).first_error.code == codes.WRONG_TYPE
