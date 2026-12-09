"""Security tests: traversal, hostile regex shapes, and size caps."""

import time

import pytest

from penguin_validator import (
    Validator,
    codes,
    integer,
    list_of,
    mapping,
    relative_path,
    string,
    validate,
)


# ------------------------------------------------------------ traversal


@pytest.mark.parametrize(
    "value",
    [
        "../etc/passwd",
        "..",
        "a/../../b",
        "a/..",
        "notes/../../../root/.ssh/id_rsa",
    ],
)
def test_parent_traversal_is_refused(value):
    result = validate(relative_path(), value)
    assert result.first_error.code == codes.PARENT_REFERENCE


@pytest.mark.parametrize(
    "value",
    ["/etc/passwd", "/", "C:/Windows/System32", "c:boot.ini", "//host/share"],
)
def test_absolute_paths_are_refused(value):
    result = validate(relative_path(), value)
    assert result.ok is False
    assert result.first_error.code in {
        codes.ABSOLUTE_PATH,
        codes.INVALID_SEGMENT,
    }


@pytest.mark.parametrize(
    "value",
    ["a\\..\\b", "a\\b", "a/b\\c", "a\\..\\b.txt"],
)
def test_separator_tricks_are_refused(value):
    result = validate(relative_path(), value)
    assert result.ok is False


def test_percent_encoded_dots_are_treated_as_a_literal_name():
    # The validator does not decode, so a name that merely looks encoded stays a
    # name. It must not be treated as a parent reference by accident.
    for value in ("%2e%2e/secret", "..%2fsecret"):
        result = validate(relative_path(), value)
        assert result.ok is True
        assert result.value == value


# --------------------------------------------------------------- patterns


@pytest.mark.parametrize(
    "pattern",
    [
        "(a+)+b",
        "(a*)*",
        "(a+){2,}",
        "(?:a+)+",
        "((a+))+",
        "(a{1,})+",
        "(\\w+)*x",
    ],
)
def test_exponential_patterns_are_refused_when_the_rule_is_built(pattern):
    with pytest.raises(ValueError):
        string(pattern=pattern)


@pytest.mark.parametrize(
    "pattern",
    [r"[a-z0-9-]+", r"(ab)+", r"a+b*c?", r"\d{3}-\d{4}", r"(foo|bar){1,3}"],
)
def test_linear_patterns_are_accepted(pattern):
    assert string(pattern=pattern) is not None


def test_backreferences_are_refused():
    with pytest.raises(ValueError):
        string(pattern=r"(a)\1")


def test_very_long_patterns_are_refused():
    with pytest.raises(ValueError):
        string(pattern="a" * 600)


def test_broken_patterns_are_refused():
    with pytest.raises(ValueError):
        string(pattern="(unclosed")


def test_long_subject_is_refused_before_the_pattern_runs():
    rule = string(pattern=r"[a-z]+")
    started = time.perf_counter()
    result = validate(rule, "a" * 100_000, max_bytes=1_000_000)
    elapsed = time.perf_counter() - started
    assert result.ok is False
    assert result.first_error.code == codes.TOO_LONG
    assert elapsed < 1.0


# ------------------------------------------------------------- size caps


def test_oversized_payload_is_refused_before_anything_else():
    validator = Validator(mapping(), max_bytes=64)
    result = validator.validate({"k": "v" * 1000})
    assert result.first_error.code == codes.PAYLOAD_TOO_LARGE


def test_oversized_json_text_is_capped_before_json_loads():
    validator = Validator(mapping(), max_bytes=16)
    result = validator.validate_json("x" * 10_000)
    assert result.first_error.code == codes.PAYLOAD_TOO_LARGE


def test_default_cap_refuses_a_large_payload():
    result = validate(string(), "a" * 100_000)
    assert result.first_error.code == codes.PAYLOAD_TOO_LARGE


def test_deep_nesting_is_bounded():
    rule = list_of(integer())
    for _ in range(50):
        rule = list_of(rule)
    value = [1]
    for _ in range(50):
        value = [value]
    result = validate(rule, value, max_bytes=10_000, max_depth=4)
    assert result.first_error.code == codes.TOO_DEEP


def test_a_cyclic_value_is_bounded_by_the_size_cap():
    value = []
    value.append(value)
    result = validate(list_of(list_of(integer())), value, max_bytes=100)
    assert result.ok is False


def test_no_rule_reads_the_environment_or_the_clock():
    rule = mapping(required=["n"], fields={"n": integer(min_value=0)})
    first = validate(rule, {"n": 1})
    second = validate(rule, {"n": 1})
    assert first == second
