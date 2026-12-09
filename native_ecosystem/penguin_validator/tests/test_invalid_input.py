"""Invalid input: wrong types, missing and unknown keys, and bad paths."""

import pytest

from penguin_validator import (
    Validator,
    boolean,
    codes,
    integer,
    list_of,
    mapping,
    number,
    relative_path,
    string,
    validate,
)


def test_every_scalar_rule_refuses_none():
    for rule in (string(), integer(), number(), boolean(), relative_path()):
        assert validate(rule, None).first_error.code == codes.WRONG_TYPE


def test_missing_required_key_is_reported_once():
    rule = mapping(required=["id"], fields={"id": string()})
    result = validate(rule, {})
    assert len(result.errors) == 1
    assert result.first_error.to_dict() == {
        "path": "id",
        "code": "missing",
        "message": "is required",
    }


def test_missing_key_without_a_field_rule_is_reported():
    rule = mapping(required=["token"])
    result = validate(rule, {})
    assert result.first_error.path == "token"
    assert result.first_error.code == codes.MISSING


def test_unknown_key_is_refused_before_values_are_read():
    rule = mapping(fields={"name": string()})
    result = validate(rule, {"name": "ok", "extra": object()})
    assert result.first_error.code == codes.UNKNOWN_KEY


def test_bad_path_values_are_refused():
    rule = relative_path(allowed_extensions=["txt"])
    for value in ("/abs.txt", "../up.txt", "a\\b.txt", "a//b.txt", "a/\x00.txt"):
        result = validate(rule, value)
        assert result.ok is False
        assert result.first_error.code in {
            codes.ABSOLUTE_PATH,
            codes.PARENT_REFERENCE,
            codes.INVALID_CHARACTER,
            codes.INVALID_SEGMENT,
        }


def test_empty_string_at_a_required_key():
    rule = mapping(required=["name"], fields={"name": string(allow_empty=False)})
    result = validate(rule, {"name": ""})
    assert result.first_error.code == codes.EMPTY


def test_empty_collection_at_a_required_key():
    rule = mapping(
        required=["items"], fields={"items": list_of(integer(), min_items=1)}
    )
    assert validate(rule, {"items": []}).first_error.code == codes.TOO_FEW_ITEMS


def test_invalid_json_text_is_refused_as_data():
    validator = Validator(mapping(), max_bytes=100)
    result = validator.validate_json("{not json")
    assert result.first_error.code == codes.INVALID_JSON


def test_validate_json_refuses_non_text():
    validator = Validator(mapping())
    assert validator.validate_json({"a": 1}).first_error.code == codes.WRONG_TYPE


def test_validator_refuses_bad_limits():
    with pytest.raises(ValueError):
        Validator(integer(), max_bytes=0)
    with pytest.raises(ValueError):
        Validator(integer(), max_depth=-1)
    with pytest.raises(ValueError):
        Validator("integer")


def test_missing_root_value_is_a_type_error_not_a_crash():
    result = validate(integer())
    assert result.first_error.code == codes.WRONG_TYPE


def test_unicode_text_and_keys_are_accepted():
    rule = mapping(fields={"имя": string(min_length=1)})
    result = validate(rule, {"имя": "Пингвин 🐧"})
    assert result.ok
    assert result.value == {"имя": "Пингвин 🐧"}


def test_unicode_is_measured_by_characters():
    assert validate(string(max_length=3), "日本語").ok
    assert (
        validate(string(max_length=2), "日本語").first_error.code == codes.TOO_LONG
    )


def test_error_messages_do_not_echo_the_value():
    supplied_value = "sk-live-0123456789"
    result = validate(
        mapping(fields={"key": string(max_length=5)}), {"key": supplied_value}
    )
    for error in result.errors:
        assert supplied_value not in error.message
        assert supplied_value not in str(error)
