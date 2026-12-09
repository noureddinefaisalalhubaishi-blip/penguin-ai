"""Hard caps: size, nesting depth, and the JSON size check before parsing."""

from penguin_validator import (
    Validator,
    codes,
    integer,
    list_of,
    mapping,
    string,
    validate,
)


def test_oversized_string_is_refused_with_the_size_cap():
    result = validate(string(), "a" * 5000, max_bytes=1000)
    assert result.first_error.code == codes.PAYLOAD_TOO_LARGE


def test_oversized_list_is_refused():
    result = validate(list_of(integer()), list(range(1000)), max_bytes=100)
    assert result.first_error.code == codes.PAYLOAD_TOO_LARGE


def test_too_deep_nesting_is_refused_not_raised():
    inner = list_of(integer())
    for _ in range(40):
        inner = list_of(inner)
    value = [1]
    for _ in range(40):
        value = [value]
    result = validate(inner, value, max_bytes=10_000, max_depth=8)
    assert result.ok is False
    assert result.first_error.code == codes.TOO_DEEP


def test_very_deep_hostile_value_does_not_hit_the_python_stack():
    value = 1
    for _ in range(2000):
        value = [value]
    result = validate(list_of(list_of(integer())), value, max_bytes=10_000, max_depth=4)
    assert result.ok is False
    assert result.first_error.code in {codes.TOO_DEEP, codes.PAYLOAD_TOO_LARGE}


def test_oversized_json_is_refused_before_parsing():
    validator = Validator(mapping(), max_bytes=32)
    result = validator.validate_json("[" * 1000)
    assert result.first_error.code == codes.PAYLOAD_TOO_LARGE


def test_oversized_payload_is_refused_before_anything_else():
    validator = Validator(mapping(), max_bytes=64)
    result = validator.validate({"k": "v" * 1000})
    assert result.first_error.code == codes.PAYLOAD_TOO_LARGE


def test_default_cap_refuses_a_large_payload():
    result = validate(string(), "a" * 100_000)
    assert result.first_error.code == codes.PAYLOAD_TOO_LARGE


def test_a_cyclic_value_is_bounded_by_the_size_cap():
    value = []
    value.append(value)
    result = validate(list_of(list_of(integer())), value, max_bytes=100)
    assert result.ok is False
