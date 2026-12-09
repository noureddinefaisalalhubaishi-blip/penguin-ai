"""Unit tests for paths, composition and the result object."""

import pytest

from penguin_validator import (
    all_of,
    any_of,
    codes,
    integer,
    list_of,
    mapping,
    optional,
    relative_path,
    string,
    validate,
)

# ----------------------------------------------------------- relative_path


def test_relative_path_accepts_a_simple_path():
    assert validate(relative_path(), "notes/today.txt").ok is True


def test_relative_path_refuses_absolute_paths():
    for value in ("/etc/passwd", "C:/Windows", "c:notes.txt", "//server/share"):
        assert validate(relative_path(), value).first_error.code in (
            codes.ABSOLUTE_PATH,
            codes.INVALID_SEGMENT,
        )


def test_relative_path_refuses_parent_references():
    for value in ("../secret", "a/../../b", "..", "a/.."):
        assert validate(relative_path(), value).first_error.code == codes.PARENT_REFERENCE


def test_relative_path_refuses_backslashes_and_nul():
    assert (
        validate(relative_path(), "a\\b.txt").first_error.code
        == codes.INVALID_CHARACTER
    )
    assert (
        validate(relative_path(), "a\x00b.txt").first_error.code
        == codes.INVALID_CHARACTER
    )


def test_relative_path_refuses_empty_and_dot_segments():
    assert validate(relative_path(), "").first_error.code == codes.EMPTY
    assert validate(relative_path(), "a//b").first_error.code == codes.INVALID_SEGMENT
    assert validate(relative_path(), "a/./b").first_error.code == codes.INVALID_SEGMENT
    assert validate(relative_path(), "a/").first_error.code == codes.INVALID_SEGMENT


def test_relative_path_extension_policy():
    rule = relative_path(allowed_extensions=["txt", ".md"])
    assert validate(rule, "notes/today.txt").ok is True
    assert validate(rule, "notes/TODAY.MD").ok is True
    assert (
        validate(rule, "notes/today.exe").first_error.code
        == codes.NOT_ALLOWED_EXTENSION
    )
    assert (
        validate(rule, "notes/today").first_error.code
        == codes.NOT_ALLOWED_EXTENSION
    )


def test_relative_path_length_limit():
    rule = relative_path(max_length=10)
    assert validate(rule, "a" * 11).first_error.code == codes.TOO_LONG


def test_relative_path_wrong_type_and_unicode():
    assert validate(relative_path(), 3).first_error.code == codes.WRONG_TYPE
    assert validate(relative_path(), "notes/今日.txt").ok is True


# ----------------------------------------------------------- composition


def test_all_of_requires_every_rule():
    rule = all_of(string(min_length=2), string(pattern=r"[a-z]+"))
    assert validate(rule, "abc").ok is True
    assert validate(rule, "a").first_error.code == codes.TOO_SHORT
    assert validate(rule, "ab1").first_error.code == codes.PATTERN_MISMATCH


def test_any_of_accepts_one_matching_rule():
    rule = any_of(integer(), string(pattern=r"[a-z]+"))
    assert validate(rule, 3).ok is True
    assert validate(rule, "abc").ok is True
    assert validate(rule, "ABC").ok is False


def test_any_of_of_one_rule():
    assert validate(any_of(integer()), 1).ok is True


def test_composition_constructor_requires_rules():
    with pytest.raises(ValueError):
        all_of()
    with pytest.raises(ValueError):
        any_of()
    with pytest.raises(ValueError):
        optional("string")


def test_optional_passes_present_values_through():
    rule = optional(integer(min_value=1), default=1)
    assert validate(rule, 5).value == 5
    assert validate(rule, 0).first_error.code == codes.TOO_SMALL


def test_optional_refuses_none_for_a_non_nullable_rule():
    assert validate(optional(integer()), None).first_error.code == codes.WRONG_TYPE


# --------------------------------------------------------------- results


def test_result_is_false_when_it_has_errors():
    result = validate(integer(), "x")
    assert result.ok is False
    assert not result
    assert result.value is None
    assert result.first_error is not None


def test_result_to_dict_has_the_documented_shape():
    payload = validate(integer(), "x").to_dict()
    assert payload["ok"] is False
    assert payload["errors"][0]["path"] == ""
    assert payload["errors"][0]["code"] == codes.WRONG_TYPE
    assert "x" not in payload["errors"][0]["message"]


def test_error_str_names_path_and_code():
    error = validate(mapping(fields={"age": integer()}), {"age": "x"}).first_error
    assert str(error) == "age: must be an integer [wrong_type]"


def test_error_paths_are_collected():
    result = validate(list_of(integer()), ["a", 1, "b"])
    assert result.error_paths == ("[0]", "[2]")
