"""Unit tests for the container rules and the enum rule."""

import pytest

from penguin_validator import codes, enum, integer, list_of, mapping, optional, string, validate

# ------------------------------------------------------------------ list


def test_list_boundaries():
    rule = list_of(integer(), min_items=1, max_items=3)
    assert validate(rule, []).first_error.code == codes.TOO_FEW_ITEMS
    assert validate(rule, [1]).ok is True
    assert validate(rule, [1, 2, 3]).ok is True
    assert validate(rule, [1, 2, 3, 4]).first_error.code == codes.TOO_MANY_ITEMS


def test_list_item_errors_carry_an_index_path():
    result = validate(list_of(integer()), [1, 2, "three"])
    assert result.first_error.path == "[2]"
    assert result.first_error.code == codes.WRONG_TYPE


def test_list_refuses_other_containers():
    for value in ("abc", (1, 2), {1, 2}, {"a": 1}, None):
        assert validate(list_of(integer()), value).first_error.code == codes.WRONG_TYPE


def test_list_constructor_requires_a_rule():
    with pytest.raises(ValueError):
        list_of("integer")
    with pytest.raises(ValueError):
        list_of(integer(), min_items=3, max_items=1)


# --------------------------------------------------------------- mapping


def test_mapping_validates_known_keys():
    rule = mapping(required=["name"], fields={"name": string(min_length=1)})
    assert validate(rule, {"name": "Ada"}).value == {"name": "Ada"}


def test_mapping_missing_key():
    rule = mapping(required=["name"], fields={"name": string()})
    result = validate(rule, {})
    assert result.first_error.code == codes.MISSING
    assert result.first_error.path == "name"


def test_mapping_unknown_key_is_refused():
    rule = mapping(fields={"name": string()})
    result = validate(rule, {"name": "Ada", "role": "admin"})
    assert result.first_error.code == codes.UNKNOWN_KEY
    assert result.first_error.path == "role"


def test_mapping_unknown_key_can_be_allowed():
    rule = mapping(fields={"name": string()}, allow_unknown=True)
    assert validate(rule, {"name": "Ada", "role": "admin"}).ok is True


def test_mapping_per_key_error_path():
    rule = mapping(fields={"user": mapping(fields={"age": integer(min_value=0)})})
    result = validate(rule, {"user": {"age": -1}})
    assert result.first_error.path == "user.age"
    assert result.first_error.code == codes.TOO_SMALL


def test_mapping_refuses_non_string_keys():
    result = validate(mapping(allow_unknown=True), {1: "one"})
    assert result.first_error.code == codes.INVALID_KEY


def test_mapping_wrong_type():
    assert validate(mapping(), []).first_error.code == codes.WRONG_TYPE


def test_mapping_omits_an_absent_optional_key():
    rule = mapping(
        required=["name"],
        fields={"name": string(), "nickname": optional(string())},
    )
    assert validate(rule, {"name": "Ada"}).value == {"name": "Ada"}


def test_mapping_fills_an_absent_default():
    rule = mapping(
        required=["name"],
        fields={"name": string(), "page": optional(integer(), default=1)},
    )
    assert validate(rule, {"name": "Ada"}).value == {"name": "Ada", "page": 1}


def test_mapping_constructor_refuses_bad_fields():
    with pytest.raises(ValueError):
        mapping(fields={"a": "string"})
    with pytest.raises(ValueError):
        mapping(fields={1: string()})


# ------------------------------------------------------------------ enum


def test_enum_accepts_listed_values():
    rule = enum(["small", "large"])
    assert validate(rule, "small").ok is True
    assert validate(rule, "medium").first_error.code == codes.NOT_ALLOWED_VALUE


def test_enum_accepts_variadic_values():
    rule = enum("a", "b")
    assert validate(rule, "b").ok is True
    assert validate(rule, "c").ok is False


def test_enum_keeps_types_apart():
    rule = enum([1])
    assert validate(rule, 1).ok is True
    assert validate(rule, True).ok is False


def test_enum_refuses_an_empty_option_list():
    with pytest.raises(ValueError):
        enum([])
